import asyncio
import base64
import logging
import warnings
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from zlib import crc32

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from filelock import Timeout
from PIL import Image, ImageOps
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.templating import Jinja2Templates

from .auth import Auth, COOKIE, hash_password, is_local, require_score_access, score_access, verify_origin
from .models import (Credentials, Design, EventInput, Login, MUSIC_LIMIT, ParticipantInput,
                     RecordEdit, RecordInput, ResetInput, Settings, State, User, UserEdit, new_id, now)
from .music import check_music, music_response
from .network import local_urls, public_url
from .operations import (add_participant, anonymous_name, check_participant, find, new_record, note,
                         save_event, update_record)
from .ranking import public_board
from .storage import StorageError, Store

log = logging.getLogger("rankup")
ASSETS = Path(__file__).resolve().parent
MAX_IMAGE = 5 * 1024 * 1024
DEFAULT_MUSIC = ASSETS / "static" / "festival-bgm.wav"
VENUE_SCORER = "rankup-venue-score"


def transcode_image(data, kind):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as source:
                if source.width * source.height > 24_000_000:
                    raise ValueError("too large")
                image = ImageOps.exif_transpose(source).convert("RGBA" if kind == "logo" else "RGB")
                image.thumbnail((512, 512) if kind == "logo" else (1920, 1080))
                result = BytesIO()
                image.save(result, "WEBP", quality=88)
    except (OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "24메가픽셀 이하의 PNG, JPG 또는 WebP 이미지를 선택하세요.") from exc
    return base64.b64encode(result.getvalue()).decode("ascii")


def create_app(directory, port=8000, shutdown=None):
    store = Store(directory)
    auth = Auth()
    started = now()
    listeners = set()
    templates = Jinja2Templates(directory=ASSETS / "templates")

    async def periodic():
        while True:
            try:
                minutes = (await run_in_threadpool(store.snapshot)).settings.interval
                store.next_backup = store.last_backup + timedelta(minutes=minutes) if store.last_backup else now()
                if now() >= store.next_backup:
                    await run_in_threadpool(store.backup, "auto")
                    store.next_backup = store.last_backup + timedelta(minutes=minutes)
            except (StorageError, Timeout):
                log.exception("자동 백업 실패")
                await asyncio.sleep(30)
            await asyncio.sleep(5)

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = store
        try:
            store.process_lock.acquire()
        except Timeout as exc:
            raise RuntimeError("이 데이터 폴더에서 RankUp이 이미 실행 중입니다.") from exc
        try:
            loop = asyncio.get_running_loop()

            def changed():
                def notify():
                    for signal in listeners:
                        signal.set()
                loop.call_soon_threadsafe(notify)

            store.on_change = changed
            try:
                await run_in_threadpool(store.initialize)
                await run_in_threadpool(store.backup, "start")
            except (StorageError, Timeout):
                log.exception("서버 시작 시 운영 파일 확인 또는 백업 실패")
            task = asyncio.create_task(periodic())
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                try:
                    await run_in_threadpool(store.backup, "stop")
                except (StorageError, Timeout):
                    log.exception("종료 백업 실패")
        finally:
            store.process_lock.release()

    app = FastAPI(title="RankUp", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=ASSETS / "static"), name="static")
    writes = Depends(verify_origin)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; img-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        })
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(StorageError)
    @app.exception_handler(Timeout)
    async def storage_failure(request, exc):
        log.error("저장 요청 오류", exc_info=exc)
        return JSONResponse({"detail": str(exc) if isinstance(exc, StorageError) else
                             "다른 작업이 데이터를 사용하는 중입니다. 잠시 후 다시 시도하세요."}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def validation_failure(request, exc):
        error = exc.errors()[0]
        field = str(error["loc"][-1])
        labels = {"score": "점수", "minimum": "최솟값", "maximum": "최댓값", "name": "이름",
                  "number": "참가 번호 (숫자만)", "student_id": "학번 (숫자만)", "real_name": "실제 이름 (글자만)",
                  "password": "비밀번호 (10~128자)", "username": "계정 이름 (영문·숫자·._- 3~32자)"}
        message = error["msg"].removeprefix("Value error, ") if error["type"] == "value_error" else (
            f"{labels[field]} 입력값을 확인하세요." if field in labels else "입력값의 형식 또는 범위를 확인하세요."
        )
        return JSONResponse({"detail": message}, status_code=422)

    @app.get("/")
    @app.get("/leaderboard")
    @app.get("/display")
    @app.get("/operator")
    @app.get("/score")
    @app.get("/admin")
    @app.get("/admin/{section}")
    def page(request: Request, section: str = ""):
        if section and section not in {"events", "participants", "records", "design", "backups", "settings"}:
            raise HTTPException(404)
        path = request.url.path
        mode = "admin" if path.startswith("/admin") else {
            "/operator": "operator", "/display": "display", "/score": "score",
        }.get(path, "public")
        try:
            design = store.snapshot().design
        except (StorageError, Timeout):
            design = Design()
        return templates.TemplateResponse(request, "index.html", {"mode": mode, "section": section, "design": design,
                                                                       "venue_access": score_access(request)})

    @app.get("/api/board")
    def board():
        state = store.snapshot()
        result = public_board(state)
        result["music_version"] = state.music.id if state.music else "default" if DEFAULT_MUSIC.is_file() else None
        result["image_versions"] = {key: crc32(value.encode("ascii")) for key, value in state.images.items()}
        return result

    @app.get("/api/qr")
    def qr(request: Request):
        url = public_url(request, store.snapshot().settings.public_url)
        result = BytesIO()
        qrcode.make(url, box_size=6, border=4).save(result, "PNG")
        return Response(result.getvalue(), media_type="image/png")

    @app.get("/api/music")
    def background_music(request: Request):
        state = store.snapshot()
        if not state.design.music_enabled:
            raise HTTPException(404)
        if state.music:
            return music_response(state.music, request.headers.get("range"))
        if DEFAULT_MUSIC.is_file():
            return FileResponse(DEFAULT_MUSIC, media_type="audio/wav")
        raise HTTPException(404)

    @app.get("/api/art/{kind}")
    def art(kind: str):
        image = store.snapshot().images.get(kind)
        if not image:
            raise HTTPException(404)
        return Response(base64.b64decode(image), media_type="image/webp")

    @app.websocket("/ws")
    async def websocket(ws: WebSocket):
        origin = ws.headers.get("origin")
        scheme = "https" if ws.url.scheme == "wss" else "http"
        if origin and origin != f"{scheme}://{ws.headers.get('host')}":
            await ws.close(code=1008)
            return
        await ws.accept()
        signal = asyncio.Event()
        listeners.add(signal)
        receive = asyncio.create_task(ws.receive())
        try:
            while True:
                await ws.send_json({"changed": True})
                wake = asyncio.create_task(signal.wait())
                try:
                    await asyncio.wait({wake, receive}, timeout=20, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    wake.cancel()
                if receive.done():
                    packet = receive.result()
                    if packet["type"] == "websocket.disconnect":
                        break
                    receive = asyncio.create_task(ws.receive())
                signal.clear()
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass
        finally:
            receive.cancel()
            listeners.discard(signal)

    @app.get("/api/session")
    def session(request: Request, response: Response):
        state = store.snapshot()
        response.headers["X-RankUp"] = "1"
        result = {"setup": not state.users, "local": is_local(request)}
        if auth.session(request):
            try:
                user = auth.guard(request, state)
                result.update(role=user.role, username=user.username, csrf=auth.session(request).csrf)
            except HTTPException:
                pass
        return result

    @app.post("/api/setup", dependencies=[writes])
    def setup(request: Request, response: Response, data: Credentials):
        if not is_local(request):
            raise HTTPException(403, "서버 노트북에서 http://127.0.0.1 주소로 설정하세요.")
        if store.snapshot().users:
            raise HTTPException(409, "관리자가 이미 설정됐습니다.")
        user = User(username=data.username, role="admin", password_hash=hash_password(data.password))

        def create(state):
            if state.users:
                raise HTTPException(409, "관리자가 이미 설정됐습니다.")
            state.users.append(user)
            note(state, user, "account.setup", user.username)
        store.change(create)
        return auth.issue(request, response, user)

    @app.post("/api/login", dependencies=[writes])
    def login(request: Request, response: Response, data: Login):
        return auth.issue(request, response, auth.login(store.snapshot(), request, data))

    @app.post("/api/logout", dependencies=[writes])
    def logout(request: Request, response: Response):
        auth.guard(request, store.snapshot(), write=True)
        auth.clear(request)
        response.delete_cookie(COOKIE)
        return {"ok": True}

    def mutate(request, operation, *, admin=False, backup=None):
        auth.guard(request, store.snapshot(), admin=admin, write=True)
        return store.change(lambda state: operation(state, auth.guard(request, state, admin=admin, write=True)),
                            wait_backup=backup)

    @app.get("/api/work")
    def work(request: Request):
        state = store.snapshot()
        user = auth.guard(request, state)
        events = state.events if user.role == "admin" else [e for e in state.events if not e.deleted and not e.archived]
        participants = state.participants if user.role == "admin" else [p for p in state.participants if not p.deleted]
        allowed_events, allowed_people = {e.id for e in events}, {p.id for p in participants}
        records = [
            {**r.model_dump(mode="json", exclude={"request_input", "actor"}), "own": r.actor == user.id}
            for r in reversed(state.records)
            if user.role == "admin" or (
                not r.deleted and r.event_id in allowed_events and r.participant_id in allowed_people
            )
        ]
        last = next((r for r in reversed(state.records) if r.actor == user.id and not r.deleted), None)
        data = {"events": [e.model_dump(mode="json") | {"archived": e.archived} for e in events],
                "participants": participants if user.role == "admin" else [p.public_data() for p in participants],
                "records": records, "revision": state.revision,
                "reset_counts": {"participants": len(state.participants), "records": len(state.records)},
                "last": last.id if last and last.version == 1 else None}
        if user.role == "admin":
            data.update(
                design=state.design, images=list(state.images), settings=state.settings,
                music_name=state.music.name if state.music else None,
                default_music=DEFAULT_MUSIC.is_file(),
                audit=list(reversed(state.audit[-100:])), backups=store.list_backups(),
                users=[u.model_dump(exclude={"password_hash"}) for u in state.users if u.id != VENUE_SCORER],
                health={"started": started, "last_backup": store.last_backup, "next_backup": store.next_backup,
                        "backup_error": store.backup_error, "storage_error": store.storage_error,
                        "addresses": local_urls(port), "public_url": public_url(request, state.settings.public_url),
                        "can_shutdown": shutdown is not None and is_local(request)},
            )
        return data

    def venue_event(event):
        return event.public and event.status == "active" and not event.deleted and not event.archived

    @app.get("/api/score", dependencies=[Depends(require_score_access)])
    def score_options():
        state = store.snapshot()
        events = [event for event in state.events if venue_event(event)]
        participants = [person for person in state.participants if not person.deleted]
        active_events = {event.id for event in events}
        active_people = {person.id for person in participants}
        attempts = [{"event_id": record.event_id, "participant_id": record.participant_id}
                    for record in state.records if not record.deleted
                    and record.event_id in active_events and record.participant_id in active_people]
        return {"events": events, "participants": [person.public_data() for person in participants],
                "records": attempts, "last": None}

    @app.post("/api/score/records", dependencies=[Depends(require_score_access), writes])
    def venue_record(data: RecordInput):
        def add(state):
            if not state.users or not venue_event(find(state.events, data.event_id)):
                raise HTTPException(409, "공개된 진행 중 종목만 점수를 입력할 수 있습니다.")
            user = next((item for item in state.users if item.id == VENUE_SCORER), None)
            if user is None:
                user = User(id=VENUE_SCORER, username="venue-" + new_id()[:16],
                            role="operator", password_hash="", active=False)
                state.users.append(user)
            return new_record(state, user, data)

        return store.change(add).model_dump(exclude={"request_input", "actor"})

    @app.post("/api/reset-results", dependencies=[writes])
    def reset_results(request: Request, data: ResetInput):
        def reset(state, user):
            if data.revision != state.revision:
                raise HTTPException(409, "확인 후 데이터가 변경됐습니다. 화면을 새로고침하고 다시 확인하세요.")
            counts = {"participants": len(state.participants), "records": len(state.records)}
            if any(counts.values()):
                state.records.clear()
                state.participants.clear()
                state.audit = [item for item in state.audit
                               if not item.action.startswith(("participant.", "record."))]
                note(state, user, "results.reset")
            return counts

        return mutate(request, reset, backup="before-reset-results")

    @app.post("/api/events", dependencies=[writes])
    def event_add(request: Request, data: EventInput):
        return mutate(request, lambda state, user: save_event(state, user, data), admin=True)

    @app.put("/api/events/{identifier}", dependencies=[writes])
    def event_edit(request: Request, identifier: str, data: EventInput):
        return mutate(request, lambda state, user: save_event(state, user, data, identifier),
                      admin=True, backup="before-event-edit")

    @app.delete("/api/events/{identifier}", dependencies=[writes])
    def event_delete(request: Request, identifier: str):
        def remove(state, user):
            event = find(state.events, identifier)
            before = event.model_copy()
            event.deleted = True
            note(state, user, "event.delete", event.id, before, event)
            return event
        return mutate(request, remove, admin=True, backup="before-event-delete")

    @app.post("/api/participants", dependencies=[writes])
    def participant_add(request: Request, data: ParticipantInput):
        return mutate(request, lambda state, user: add_participant(state, user, data).public_data())

    @app.put("/api/participants/{identifier}", dependencies=[writes])
    def participant_edit(request: Request, identifier: str, data: ParticipantInput):
        def update(state, user):
            participant = find(state.participants, identifier)
            before = participant.model_copy()
            updates = data.model_dump()
            if data.anonymous:
                updates["name"] = participant.name if participant.anonymous else anonymous_name(state)
            updated = participant.model_copy(update=updates)
            check_participant(state, updated, identifier)
            state.participants[state.participants.index(participant)] = updated
            participant = updated
            note(state, user, "participant.edit", participant.id, before, participant)
            return participant
        return mutate(request, update, admin=True)

    @app.delete("/api/participants/{identifier}", dependencies=[writes])
    @app.post("/api/participants/{identifier}/restore", dependencies=[writes])
    def participant_toggle(request: Request, identifier: str):
        def update(state, user):
            participant = find(state.participants, identifier, include_deleted=True)
            deleted = request.method == "DELETE"
            if deleted == participant.deleted:
                return participant
            if not deleted:
                check_participant(state, participant, identifier)
            before = participant.model_copy()
            participant.deleted = deleted
            note(state, user, "participant.delete" if deleted else "participant.restore",
                 participant.id, before, participant)
            return participant
        return mutate(request, update, admin=True,
                      backup="before-participant-delete" if request.method == "DELETE" else None)

    @app.post("/api/records", dependencies=[writes])
    def record_add(request: Request, data: RecordInput):
        record = mutate(request, lambda state, user: new_record(state, user, data))
        return record.model_dump(exclude={"request_input", "actor"})

    @app.put("/api/records/{identifier}", dependencies=[writes])
    @app.delete("/api/records/{identifier}", dependencies=[writes])
    @app.post("/api/records/{identifier}/undo", dependencies=[writes])
    def record_edit(request: Request, identifier: str, data: RecordEdit | None = None, version: int | None = None):
        if request.method == "PUT" and data is None:
            raise HTTPException(422, "새 점수를 입력하세요.")
        edit = data if request.method == "PUT" else None
        undo = request.method == "POST"
        record = mutate(request, lambda state, user: update_record(state, user, identifier, edit,
                                                                   undo=undo, version=version),
                        admin=request.method == "DELETE", backup="before-record-delete" if request.method == "DELETE" else None)
        return record.model_dump(exclude={"request_input", "actor"})

    @app.put("/api/design", dependencies=[writes])
    @app.put("/api/settings", dependencies=[writes])
    def configuration(request: Request, data: dict):
        name = request.url.path.rsplit("/", 1)[-1]
        try:
            value = (Design if name == "design" else Settings).model_validate(data)
        except ValidationError as exc:
            issue = exc.errors()[0]
            message = issue["msg"].removeprefix("Value error, ") if issue["type"] == "value_error" else "설정값의 형식과 범위를 확인하세요."
            raise HTTPException(422, message) from exc

        def update(state, user):
            before = getattr(state, name)
            setattr(state, name, value)
            note(state, user, f"{name}.update", before=before, after=value)
            return value
        return mutate(request, update, admin=True, backup="before-settings" if name == "settings" else None)

    @app.put("/api/art/{kind}", dependencies=[writes])
    @app.delete("/api/art/{kind}", dependencies=[writes])
    async def change_art(request: Request, kind: str):
        if kind not in {"logo", "background"}:
            raise HTTPException(404)
        await run_in_threadpool(lambda: auth.guard(request, store.snapshot(), admin=True, write=True))
        encoded = None
        if request.method == "PUT":
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_IMAGE:
                    raise HTTPException(413, "5MB 이하의 이미지를 선택하세요.")
                body.extend(chunk)
            encoded = await run_in_threadpool(transcode_image, body, kind)

        def update(state, user):
            if encoded:
                state.images[kind] = encoded
            else:
                state.images.pop(kind, None)
            note(state, user, "design.image", kind)
            return {"ok": True}
        return await run_in_threadpool(lambda: mutate(request, update, admin=True, backup="before-image"))

    @app.put("/api/music", dependencies=[writes])
    @app.delete("/api/music", dependencies=[writes])
    async def change_music(request: Request, name: str = ""):
        await run_in_threadpool(lambda: auth.guard(request, store.snapshot(), admin=True, write=True))
        track = None
        if request.method == "PUT":
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MUSIC_LIMIT:
                    raise HTTPException(413, "10MB 이하의 음악 파일을 선택하세요.")
                body.extend(chunk)
            track = await run_in_threadpool(check_music, body, name)

        def update(state, user):
            state.music = track
            note(state, user, "design.music", track.name if track else "")
            return {"ok": True}

        return await run_in_threadpool(lambda: mutate(request, update, admin=True, backup="before-music"))

    @app.post("/api/accounts", dependencies=[writes])
    def account_add(request: Request, data: Credentials):
        auth.guard(request, store.snapshot(), admin=True, write=True)
        hashed = hash_password(data.password)

        def add(state, actor):
            if any(u.username.casefold() == data.username.casefold() for u in state.users):
                raise HTTPException(409, "이미 등록된 계정 이름입니다.")
            user = User(username=data.username, password_hash=hashed, role="operator")
            state.users.append(user)
            note(state, actor, "account.add", user.username)
            return {"id": user.id}
        return mutate(request, add, admin=True, backup="before-account")

    @app.put("/api/accounts/{identifier}", dependencies=[writes])
    def account_edit(request: Request, identifier: str, data: UserEdit):
        auth.guard(request, store.snapshot(), admin=True, write=True)
        hashed = hash_password(data.password) if data.password else None

        def edit(state, actor):
            if identifier == VENUE_SCORER:
                raise HTTPException(404, "계정을 찾을 수 없습니다.")
            account = find(state.users, identifier)
            if account.role == "admin" and not data.active:
                raise HTTPException(409, "최고 관리자는 비활성화할 수 없습니다.")
            account.active = data.active
            if hashed:
                account.password_hash = hashed
            note(state, actor, "account.edit", account.username)
            return {"ok": True}
        return mutate(request, edit, admin=True, backup="before-account")

    @app.post("/api/backups", dependencies=[writes])
    def backup(request: Request):
        auth.guard(request, store.snapshot(), admin=True, write=True)
        store.change(lambda state: note(state, auth.guard(request, state, admin=True, write=True), "backup.create"))
        name = store.backup("manual")
        return {"name": name, "warning": store.backup_error}

    @app.post("/api/backups/{name}/restore", dependencies=[writes])
    def restore(request: Request, name: str):
        user = auth.guard(request, store.snapshot(), admin=True, write=True)
        store.restore(name, user.username, lambda state: auth.guard(request, state, admin=True, write=True))
        auth.clear()
        return {"ok": True}

    @app.post("/api/shutdown", dependencies=[writes])
    async def stop(request: Request):
        if shutdown is None or not is_local(request):
            raise HTTPException(403, "서버 노트북에서만 종료할 수 있습니다.")
        await run_in_threadpool(lambda: auth.guard(request, store.snapshot(), admin=True, write=True))
        await run_in_threadpool(lambda: store.change(lambda state: note(
            state, auth.guard(request, state, admin=True, write=True), "server.stop")))
        asyncio.get_running_loop().call_later(0.4, shutdown)
        return {"ok": True}

    return app

