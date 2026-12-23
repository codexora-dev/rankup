from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
import time
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from rankup import storage
from rankup.app import create_app
from rankup.models import Event, Participant, Record, State, User, now
from rankup.ranking import public_board, standings
from rankup.storage import StorageError, Store, read_backup

KEY = {"X-RankUp-Request": "1"}
ADMIN = {"username": "test-admin", "password": "temporary-test-password"}


def authorized(response):
    assert response.status_code == 200, response.text
    return {**KEY, "X-RankUp-CSRF": response.json()["csrf"]}


@pytest.fixture
def server(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app, client=("127.0.0.1", 1234)) as client:
        yield app, client


def setup(client):
    return authorized(client.post("/api/setup", json=ADMIN, headers=KEY))


def event(client, headers, **fields):
    response = client.post("/api/events", json={"name": "정밀 도전", **fields}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def entry(event_id, name, score, **extra):
    return {"event_id": event_id, "participant": {"name": name}, "score": score,
            "request_id": str(uuid4()), **extra}


@pytest.mark.parametrize("aggregation,direction,expected", [
    ("best", "high", ["10.25", "9.5"]), ("best", "low", ["2", "7.5"]),
    ("latest", "high", ["9.5", "2"]), ("latest", "low", ["2", "9.5"]),
    ("sum", "high", ["17", "12.25"]), ("mean", "low", ["6.125", "8.5"]),
])
def test_decimal_aggregations(aggregation, direction, expected):
    user = User(username="example", password_hash="test", role="admin")
    people = [Participant(name=name) for name in ("A", "B")]
    discipline = Event(name="테스트", decimals=True, aggregation=aggregation, direction=direction)
    attempts = []
    for i, (p, points) in enumerate(zip(people, [("10.25", "2"), ("7.5", "9.5")])):
        for j, score in enumerate(points):
            attempts.append(Record(id=uuid4().hex, event_id=discipline.id, participant_id=p.id,
                                   score=Decimal(score), actor=user.id, created_at=now() + timedelta(seconds=i + j)))
    state = State(users=[user], events=[discipline], participants=people, records=attempts)
    assert [row["score"] for row in standings(state, discipline)] == expected


def test_ties_order_and_overall(server):
    _, client = server
    headers = setup(client)
    shared = event(client, headers, points=[10, 6, 4])
    first = event(client, headers, name="시간", direction="low", ties="first", points=[5, 3])
    for label, score in [("A", 11), ("B", 11), ("C", 6)]:
        response = client.post("/api/records", json=entry(shared, label, score), headers=headers)
        pid = response.json()["participant_id"]
        payload = entry(first, label, 5, participant=None, participant_id=pid)
        assert client.post("/api/records", json=payload, headers=headers).status_code == 200
    assert client.put("/api/settings", json={"overall": True}, headers=headers).status_code == 200
    boards = {e["id"]: e for e in client.get("/api/board").json()["events"]}
    assert [r["rank"] for r in boards[shared]["rows"]] == [1, 1, 3]
    assert [r["name"] for r in boards[first]["rows"]] == ["A", "B", "C"]
    assert [r["score"] for r in boards["overall"]["rows"]] == ["15", "13", "4"]


def test_concurrent_consistency_and_validation(server):
    _, client = server
    headers = setup(client)
    event_id = event(client, headers, maximum=10, attempts=2)
    same = entry(event_id, "같은 요청", "8")
    unique = [entry(event_id, "참가 " + chr(65 + i), i % 10) for i in range(12)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda p: client.post("/api/records", json=p, headers=headers), unique + [same] * 4))
    assert all(r.status_code == 200 for r in responses)
    assert len({r.json()["id"] for r in responses[-4:]}) == 1
    view = client.get("/api/work").json()
    assert len(view["records"]) == len(view["participants"]) == 13
    for invalid in ("-1", "11", "1.5", "NaN"):
        assert client.post("/api/records", json=entry(event_id, "등록되면 안 됨", invalid), headers=headers).status_code == 422
    for invalid in ("1", "2"):
        status = client.post("/api/records", json=entry(event_id, "같은 요청", invalid), headers=headers).status_code
        assert status == 409
    pid = responses[-1].json()["participant_id"]
    attempts = [entry(event_id, None, 7, participant=None, participant_id=pid) for _ in range(3)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda p: client.post("/api/records", json=p, headers=headers).status_code, attempts))
    assert sorted(results) == [200, 409, 409]
    assert len(client.get("/api/work").json()["participants"]) == 13


def test_permissions_and_record_lifecycle(server):
    app, client = server
    remote = TestClient(app, client=("192.168.1.15", 2000))
    assert remote.post("/api/setup", json=ADMIN, headers=KEY).status_code == 403
    assert remote.get("/api/work").status_code == 401
    headers = setup(client)
    assert client.post("/api/events", json={"name": "실패"}, headers=KEY).status_code == 403
    assert client.post("/api/events", json={"name": "실패"}, headers={**headers, "Origin": "http://elsewhere"}).status_code == 403
    event_id = event(client, headers)
    secret = event(client, headers, name="내부 전용", public=False)
    assert secret not in [item["id"] for item in remote.get("/api/board").json()["events"]]
    user = {"username": "operator-test", "password": "temporary-operator-password"}
    assert client.post("/api/accounts", json=user, headers=headers).status_code == 200
    operator_headers = authorized(remote.post("/api/login", json=user, headers=KEY))
    assert remote.post("/api/backups", headers=operator_headers).status_code == 403
    admin_record = client.post("/api/records", json=entry(event_id, "관리자 입력", 1), headers=headers).json()
    assert remote.put(f"/api/records/{admin_record['id']}", json={"score": 0, "version": 1},
                      headers=operator_headers).status_code == 403
    record = remote.post("/api/records", json=entry(event_id, "운영자 입력", 5), headers=operator_headers).json()
    path = "/api/records/" + record["id"]
    assert remote.post(path + "/undo", headers=operator_headers).status_code == 200
    assert len(remote.get("/api/board").json()["events"][0]["rows"]) == 1
    record = remote.post("/api/records", json=entry(event_id, None, 8, participant=None,
                         participant_id=record["participant_id"]), headers=operator_headers).json()
    path = "/api/records/" + record["id"]
    assert remote.put(path, json={"score": 7, "version": 1}, headers=operator_headers).status_code == 200
    assert remote.put(path, json={"score": 6, "version": 1}, headers=operator_headers).status_code == 409
    assert remote.delete(path + "?version=2", headers=operator_headers).status_code == 403
    player_path = "/api/participants/" + record["participant_id"]
    assert client.delete(player_path, headers=headers).status_code == 200
    assert client.post(player_path + "/restore", headers=headers).status_code == 200
    assert remote.get("/api/board").json()["events"][0]["rows"][0]["score"] == "7"
    assert remote.post("/api/logout", headers=operator_headers).status_code == 200


def test_websocket_notifications_and_reconnect(server):
    _, client = server
    headers = setup(client)
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json() == {"changed": True}
        event_id = event(client, headers)
        assert ws.receive_json()["changed"]
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["changed"]
        client.post("/api/records", json=entry(event_id, "연결 확인", 20), headers=headers)
        assert ws.receive_json()["changed"]
    assert client.get("/api/board").json()["events"][0]["rows"][0]["score"] == "20"


def test_restart_backup_restore_and_corruption(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app, client=("127.0.0.1", 1234)) as client:
        headers = setup(client)
        event_id = event(client, headers)
        client.post("/api/records", json=entry(event_id, "복구 확인", 12), headers=headers)
        saved = (tmp_path / "state.json").read_text(encoding="utf-8")
        assert '\n  "records": [' in saved and saved.endswith("\n")
        assert "복구 확인" in saved
        label = client.post("/api/backups", headers=headers).json()["name"]
        backup_path = tmp_path / "backups" / label
        assert read_backup(backup_path).records[0].score == 12
        external = tmp_path / "USB"
        external.mkdir()
        assert client.put("/api/settings", json={"external_path": str(external)}, headers=headers).status_code == 200
        assert client.post("/api/backups", headers=headers).status_code == 200
        assert len(list(external.glob("*.zip"))) == 1
        client.post("/api/records", json=entry(event_id, "복원 이후 제외", 22), headers=headers)
        invalid_backup = tmp_path / "backups" / "rankup-invalid.zip"
        invalid_backup.write_bytes(b"invalid")
        assert client.post("/api/backups/rankup-invalid.zip/restore", headers=headers).status_code == 503
        assert len(client.get("/api/work").json()["records"]) == 2
        assert client.post(f"/api/backups/{label}/restore", headers=headers).status_code == 200
        assert client.get("/api/work").status_code == 401
    assert list((tmp_path / "backups").glob("*-stop-*.zip"))
    assert list((tmp_path / "backups").glob("*-before-restore-*.zip"))
    with TestClient(create_app(tmp_path)) as client:
        assert len(client.get("/api/board").json()["events"][0]["rows"]) == 1
        state = tmp_path / "state.json"
        state.write_bytes(b"incomplete")
        assert client.get("/api/board").status_code == 503
        assert state.read_bytes() == b"incomplete"
    Store(tmp_path).recover_offline(backup_path)
    assert list(tmp_path.glob("preserved-*.json"))[0].read_bytes() == b"incomplete"
    assert Store(tmp_path).snapshot().records[0].score == 12


def test_design_upload_and_automatic_backup(server):
    app, client = server
    headers = setup(client)
    custom_url = "http://192.168.30.12:8000"
    assert client.put("/api/settings", json={"public_url": "javascript:alert(1)"}, headers=headers).status_code == 422
    assert client.put("/api/settings", json={"public_url": custom_url, "interval": 1}, headers=headers).status_code == 200
    qr_result = client.get("/api/qr")
    assert qr_result.headers["content-type"] == "image/png"
    assert "x-rankup-address" not in qr_result.headers
    assert custom_url not in client.get("/api/board").text
    picture = BytesIO()
    Image.new("RGB", (30, 20), "#123456").save(picture, "PNG")
    assert client.put("/api/art/background", content=picture.getvalue(), headers=headers).status_code == 200
    assert client.get("/api/art/background").headers["content-type"] == "image/webp"
    assert "background" in client.get("/api/board").json()["image_versions"]
    assert client.put("/api/art/logo", content=b"<svg></svg>", headers=headers).status_code == 422
    app.state.store.last_backup = now() - timedelta(minutes=2)
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline and not list(app.state.store.backups.glob("*-auto-*.zip")):
        time.sleep(.1)
    automatic = list(app.state.store.backups.glob("*-auto-*.zip"))
    assert automatic
    assert read_backup(automatic[0]).images["background"]


def test_atomic_write_failure(tmp_path, monkeypatch):
    store = Store(tmp_path)
    store.initialize()
    original = store.path.read_bytes()

    def fail(*_):
        raise PermissionError("simulated disk failure")

    monkeypatch.setattr(storage.os, "replace", fail)
    with pytest.raises(StorageError):
        store.change(lambda state: setattr(state.design, "booth", "저장 실패"))
    assert store.path.read_bytes() == original
    assert store.snapshot().design.booth == "뭉탱이 월드"
    assert not list(tmp_path.glob(".rankup-*"))


def test_anonymous_registration_and_private_fields(server):
    app, admin = server
    admin_headers = setup(admin)
    event_id = event(admin, admin_headers, decimals=True)
    venue = TestClient(app, base_url="http://192.168.1.10:8000", client=("192.168.1.30", 1234))
    operator = TestClient(app)
    operator_account = {"username": "privacy-operator", "password": "test-operator-password"}
    assert admin.post("/api/accounts", json=operator_account, headers=admin_headers).status_code == 200
    operator_headers = authorized(operator.post("/api/login", json=operator_account, headers=KEY))

    for score in ("1e1", "6점", "0x10", "2.12345", True):
        assert venue.post("/api/score/records", json=entry(event_id, "등록", score), headers=KEY).status_code == 422
    for fields in ({"name": "참가1"}, {"number": "a001"}, {"student_id": "01 02"}, {"real_name": "홍길동1"}):
        invalid = entry(event_id, "등록", "3.25", participant={"name": "등록", **fields})
        assert venue.post("/api/score/records", json=invalid, headers=KEY).status_code == 422
    assert venue.get("/api/score").json()["participants"] == []

    payload = entry(event_id, None, "32.5", participant={
        "anonymous": True, "number": "007", "student_id": "01023", "real_name": "검증 학생"
    })
    first = venue.post("/api/score/records", json=payload, headers=KEY)
    assert first.status_code == 200
    assert venue.post("/api/score/records", json=payload, headers=KEY).json()["id"] == first.json()["id"]
    person_id = first.json()["participant_id"]
    second = operator.post("/api/participants", json={"anonymous": True}, headers=operator_headers)
    assert second.status_code == 200
    assert second.json()["name"].startswith("익명 ")
    assert operator.put("/api/participants/" + person_id, json={"anonymous": True}, headers=operator_headers).status_code == 403

    admin_data = admin.get("/api/work").json()
    person = next(p for p in admin_data["participants"] if p["id"] == person_id)
    assert person["name"].startswith("익명 ") and person["name"] != second.json()["name"]
    assert (person["number"], person["student_id"], person["real_name"]) == ("007", "01023", "검증 학생")
    for response in (first, second, venue.get("/api/board"), venue.get("/api/score"), operator.get("/api/work")):
        for private in ("student_id", "real_name", "01023", "검증 학생"):
            assert private not in response.text
    assert "검증 학생" not in str(admin_data["audit"])


def test_venue_score_is_local_and_reset_requires_role_and_confirmation(server):
    app, admin_client = server
    admin = setup(admin_client)
    event_id = event(admin_client, admin, name="제자리멀리뛰기", decimals=True)
    private_id = event(admin_client, admin, name="비공개 도전", public=False)
    archived_id = event(admin_client, admin, name="농구", sport="basketball")
    assert archived_id not in {item["id"] for item in admin_client.get("/api/board").json()["events"]}
    venue = TestClient(app, base_url="http://192.168.1.10:8000", client=("192.168.1.30", 1234))
    assert [item["id"] for item in venue.get("/api/score").json()["events"]] == [event_id]
    payload = entry(event_id, "현장검증", "32.5")
    assert venue.post("/api/score/records", json=payload).status_code == 403
    assert venue.post("/api/score/records", json=entry(private_id, "개인", 1), headers=KEY).status_code == 409
    assert venue.post("/api/score/records", json=payload, headers=KEY).status_code == 200
    assert venue.get("/api/session").json().get("role") is None
    assert venue.post("/api/reset-results", json={"confirm": "초기화", "revision": 0}, headers=KEY).status_code == 401
    outside = TestClient(app, base_url="http://192.168.1.10:8000", client=("8.8.8.8", 1234))
    assert outside.get("/api/score", headers={"X-Forwarded-For": "192.168.1.30"}).status_code == 403
    assert outside.post("/api/score/records", json=payload, headers=KEY).status_code == 403
    other_origin = TestClient(app, base_url="http://example.test", client=("192.168.1.30", 1234))
    assert other_origin.get("/api/score").status_code == 403

    operator_password = {"username": "result-operator", "password": "operator-test-password"}
    assert admin_client.post("/api/accounts", json=operator_password, headers=admin).status_code == 200
    operator = TestClient(app)
    headers = authorized(operator.post("/api/login", json=operator_password, headers=KEY))
    revision = operator.get("/api/work").json()["revision"]
    assert operator.post("/api/reset-results", json={"confirm": "확인", "revision": revision}, headers=headers).status_code == 422
    assert operator.post("/api/reset-results", json={"confirm": "초기화", "revision": revision - 1}, headers=headers).status_code == 409
    result = operator.post("/api/reset-results", json={"confirm": "초기화", "revision": revision}, headers=headers)
    assert result.json() == {"participants": 1, "records": 1}
    assert operator.get("/api/work").json()["records"] == []
    assert len(admin_client.get("/api/work").json()["events"]) == 3
    backup = next(app.state.store.backups.glob("*-before-reset-results-*.zip"))
    assert read_backup(backup).records[0].score == Decimal("32.5")

