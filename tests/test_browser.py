import locale
import os
import socket
import subprocess
import sys
import time
import wave
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CHROME_PATHS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
)


@pytest.fixture
def running_server(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    exe = os.environ.get("RANKUP_TEST_EXE")
    command = [exe] if exe else [sys.executable, str(ROOT / "run.py")]
    directory = tmp_path / "operating-data"
    with (tmp_path / "output.log").open("wb") as output:
        process = subprocess.Popen(
            [*command, "--data-dir", str(directory), "--host", "127.0.0.1", "--port", str(port), "--no-browser", "--no-tunnel"],
            stdout=output, stderr=subprocess.STDOUT, cwd=ROOT,
        )
        try:
            for _ in range(120):
                try:
                    if httpx.get(base + "/api/board", timeout=.5).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if process.poll() is not None:
                    pytest.fail((tmp_path / "output.log").read_text(encoding="utf-8", errors="replace"))
                time.sleep(.2)
            else:
                pytest.fail("RankUp did not start")
            yield base, directory, process
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=20)


def test_festival_on_desktop_tv_and_phone(running_server):
    base, directory, process = running_server
    exe = os.environ.get("RANKUP_TEST_EXE")
    command = [exe] if exe else [sys.executable, str(ROOT / "run.py")]
    second = subprocess.run(
        [*command, "--data-dir", str(directory), "--host", "127.0.0.1", "--port", base.rsplit(":", 1)[1],
         "--no-browser", "--no-tunnel"],
        capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=20,
    )
    assert second.returncode == 0, second.stderr
    assert any("이미 실행 중" in second.stdout.decode(encoding, errors="replace")
               for encoding in ("utf-8", locale.getencoding()))
    assert process.poll() is None
    chrome_path = next((str(item) for item in CHROME_PATHS if item.is_file()), None)
    screenshots = os.environ.get("RANKUP_SCREENSHOTS")
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=chrome_path, headless=True)
        except Exception as exc:
            pytest.fail(f"Chromium launch failed: {exc}")
        host = browser.new_context(viewport={"width": 1440, "height": 980})
        tv = host.new_page()
        errors = []
        ws_attempts = []

        def route_socket(socket):
            ws_attempts.append(1)
            if len(ws_attempts) == 1:
                socket.close(code=1012, reason="temporary network interruption")
            else:
                socket.connect_to_server()

        tv.route_web_socket("**/ws", route_socket)
        tv.on("pageerror", lambda error: errors.append(str(error)))
        tv.goto(base + "/display")
        expect(tv.get_by_role("heading", name="뭉탱이 월드")).to_be_visible()
        expect(tv.get_by_text("공개된 종목이 없습니다")).to_be_visible()
        expect(tv.locator("#live")).to_have_attribute("data-state", "online", timeout=12000)
        assert len(ws_attempts) >= 2
        expect(tv.get_by_role("heading", name="내 폰에서 순위 보기")).to_have_count(0)
        expect(tv.locator("#qr-image")).to_have_count(0)
        assert tv.request.get(base + "/static/PretendardVariable.woff2").ok
        assert tv.request.get(base + "/static/booth-hero.webp").ok

        admin = host.new_page()
        admin.on("pageerror", lambda error: errors.append(str(error)))
        admin.goto(base + "/admin")
        admin.get_by_label("계정 이름").fill("browser-admin")
        admin.get_by_label("비밀번호").fill("browser-only-password")
        admin.get_by_role("button", name="관리자 계정 만들기").click()
        expect(admin).to_have_url(base + "/admin/events")
        for name in ("기록 도전", "멀리뛰기 테스트", "비공개 테스트"):
            admin.get_by_role("button", name="종목 추가").click()
            modal = admin.get_by_role("dialog")
            modal.get_by_label("종목 이름").fill(name)
            if name == "비공개 테스트":
                modal.get_by_label("공개", exact=False).uncheck()
            modal.get_by_role("button", name="저장").click()
            expect(admin.get_by_role("dialog")).not_to_be_visible()
        challenge = tv.locator(".event-board").filter(has=tv.get_by_role("heading", name="기록 도전"))
        jump = tv.locator(".event-board").filter(has=tv.get_by_role("heading", name="멀리뛰기 테스트"))
        expect(challenge).to_be_visible()
        expect(jump).to_be_visible()
        expect(tv.get_by_role("heading", name="비공개 테스트")).to_have_count(0)
        expect(tv.get_by_role("button", name="기록 도전")).to_have_count(0)
        left, right = challenge.bounding_box(), jump.bounding_box()
        assert left["x"] < right["x"] and left["y"] == right["y"]

        admin.get_by_role("link", name="디자인", exact=True).click()
        tone = BytesIO()
        with wave.open(tone, "wb") as audio:
            audio.setparams((1, 2, 8000, 16000, "NONE", "not compressed"))
            audio.writeframes(b"\x00\x00" * 16000)
        admin.get_by_label("음악 파일 (10MB 이하)").set_input_files({
            "name": "silent-test.wav", "mimeType": "audio/wav", "buffer": tone.getvalue(),
        })
        admin.get_by_role("button", name="음악 업로드").click()
        expect(admin.get_by_text("배경 음악을 저장했습니다.")).to_be_visible()
        sound_range = tv.request.get(base + "/api/music", headers={"Range": "bytes=0-43"})
        assert sound_range.status == 206 and len(sound_range.body()) == 44
        expect(tv.get_by_role("button", name="반복 켜짐")).to_be_visible()
        tv.get_by_role("button", name="음악 재생").click()
        expect(tv.get_by_role("button", name="음악 일시정지")).to_be_visible()
        tv.get_by_role("button", name="반복 켜짐").click()
        expect(tv.get_by_role("button", name="반복 꺼짐")).to_have_attribute("aria-pressed", "false")
        tv.get_by_role("button", name="음악 일시정지").click()
        expect(tv.get_by_role("button", name="음악 재생")).to_be_visible()
        admin.get_by_label("배경 음악 기본 반복").uncheck()
        admin.get_by_role("button", name="디자인 저장").click()
        expect(admin.get_by_text("저장했습니다.")).to_be_visible()
        tv.reload()
        expect(tv.get_by_role("button", name="반복 꺼짐")).to_be_visible()

        admin.get_by_role("link", name="설정", exact=True).click()
        admin.get_by_role("button", name="운영자 계정 추가").click()
        modal = admin.get_by_role("dialog")
        modal.get_by_label("계정 이름").fill("browser-operator")
        modal.get_by_label("비밀번호").fill("browser-operator-password")
        modal.get_by_role("button", name="저장").click()
        expect(admin.get_by_role("dialog")).not_to_be_visible()
        phone_context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                            has_touch=True, device_scale_factor=2)
        phone = phone_context.new_page()
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.goto(base + "/operator")
        phone.get_by_label("계정 이름").fill("browser-operator")
        phone.get_by_label("비밀번호").fill("browser-operator-password")
        phone.get_by_role("button", name="로그인", exact=True).click()
        expect(phone.get_by_role("heading", name="점수 입력")).to_be_visible()
        assert phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        phone.get_by_role("button", name="새 참가자").click()
        phone.get_by_label("닉네임", exact=True).fill("사전 등록")
        phone.get_by_role("button", name="참가자만 등록").click()
        expect(phone.get_by_text("참가자를 등록했습니다.")).to_be_visible()
        expect(phone.get_by_label("참가자", exact=True).locator("option:checked")).to_have_text("사전 등록")
        phone.get_by_label("종목", exact=True).select_option(label="기록 도전")
        phone.get_by_role("button", name="새 참가자").click()
        phone.get_by_label("닉네임", exact=True).fill("브라우저 검증")
        phone.get_by_label("참가 번호 (선택)").fill("024")
        phone.get_by_label("점수", exact=True).fill("17")
        phone.get_by_role("button", name="기록 저장").click()
        expect(phone.get_by_text("기록을 저장했습니다.")).to_be_visible()
        assert not errors, errors
        expect(challenge.get_by_role("table")).to_contain_text("브라우저 검증")
        expect(challenge.get_by_role("table")).to_contain_text("17")
        expect(jump.get_by_text("아직 기록이 없습니다")).to_be_visible()
        phone.get_by_label("종목", exact=True).select_option(label="멀리뛰기 테스트")
        phone.get_by_label("참가자", exact=True).select_option(label="사전 등록")
        phone.get_by_label("점수", exact=True).fill("22")
        phone.get_by_role("button", name="기록 저장").click()
        expect(jump.get_by_role("table")).to_contain_text("사전 등록")
        expect(jump.get_by_role("table")).to_contain_text("22")
        expect(challenge.get_by_role("table")).to_contain_text("17")

        public_phone = phone_context.new_page()
        public_phone.on("pageerror", lambda error: errors.append(str(error)))
        public_phone.goto(base + "/leaderboard")
        expect(public_phone.get_by_role("heading", name="내 폰에서 순위 보기")).to_have_count(0)
        expect(public_phone.locator("#qr-image")).to_have_count(0)
        mobile_challenge = public_phone.locator(".event-board").filter(
            has=public_phone.get_by_role("heading", name="기록 도전"))
        mobile_jump = public_phone.locator(".event-board").filter(
            has=public_phone.get_by_role("heading", name="멀리뛰기 테스트"))
        expect(mobile_challenge.get_by_role("table")).to_contain_text("17")
        expect(mobile_jump.get_by_role("table")).to_contain_text("22")
        top, bottom = mobile_challenge.bounding_box(), mobile_jump.bounding_box()
        assert top["x"] == bottom["x"] and top["y"] < bottom["y"]
        assert public_phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        query = public_phone.get_by_role("searchbox", name="전체 종목 랭킹 검색")
        query.fill("024")
        expect(mobile_challenge.get_by_role("table")).to_contain_text("브라우저 검증")
        expect(mobile_jump).to_be_hidden()
        query.fill("사전 등록")
        expect(mobile_jump.get_by_role("table")).to_contain_text("사전 등록")
        expect(mobile_challenge).to_be_hidden()
        query.fill("결과 없음")
        expect(public_phone.get_by_text("검색 결과가 없습니다")).to_be_visible()
        query.clear()
        expect(mobile_challenge).to_be_visible()
        expect(mobile_jump).to_be_visible()
        assert not errors, errors
        if screenshots:
            folder = Path(screenshots)
            folder.mkdir(parents=True, exist_ok=True)
            tv.screenshot(path=folder / "rankup-all-events-tv.png", full_page=True)
            public_phone.screenshot(path=folder / "rankup-all-events-mobile.png", full_page=True)
        phone.get_by_role("button", name="직전 입력 취소").click()
        phone.get_by_role("dialog").get_by_role("button", name="입력 취소", exact=True).click()
        expect(jump.get_by_text("아직 기록이 없습니다")).to_be_visible()
        expect(challenge.get_by_role("table")).to_contain_text("17")

        admin.get_by_role("link", name="백업", exact=True).click()
        admin.get_by_role("button", name="지금 백업").click()
        expect(admin.get_by_text("ZIP 백업을 만들었습니다.")).to_be_visible()
        expect(admin.locator("tbody tr").first).to_contain_text("manual")
        phone.get_by_role("button", name="참가자·점수 초기화").click()
        reset = phone.get_by_role("dialog")
        reset.get_by_label("확인 문구").fill("초기화")
        reset.get_by_role("button", name="참가자·점수 초기화").click()
        expect(phone.get_by_text("참가자와 점수를 초기화했습니다.")).to_be_visible()
        expect(challenge.get_by_text("아직 기록이 없습니다")).to_be_visible()
        admin.reload()
        expect(admin.locator("tbody tr").first).to_contain_text("before-reset-results")
        admin.get_by_role("link", name="운영 현황").click()
        admin.get_by_role("button", name="서버 종료").click()
        admin.get_by_role("dialog").get_by_role("button", name="종료", exact=True).click()
        expect(admin.get_by_text("종료 요청을 보냈습니다")).to_be_visible()
        process.wait(timeout=20)
        assert process.returncode == 0
        assert list((directory / "backups").glob("*-stop-*.zip"))




def test_local_score_page_and_offline_board(running_server):
    base, _, _ = running_server
    chrome = next((str(item) for item in CHROME_PATHS if item.is_file()), None)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, headless=True)
        admin = browser.new_page()
        admin.goto(base + "/admin")
        admin.get_by_label("계정 이름").fill("sport-admin")
        admin.get_by_label("비밀번호").fill("local-test-password-only")
        admin.get_by_role("button", name="관리자 계정 만들기").click()
        expect(admin).to_have_url(base + "/admin/events")
        expect(admin.get_by_role("button", name="야구", exact=False)).to_have_count(0)
        expect(admin.get_by_role("button", name="농구", exact=False)).to_have_count(0)
        admin.get_by_role("button", name="제자리멀리뛰기", exact=False).click()
        editor = admin.get_by_role("dialog")
        expect(editor.get_by_label("점수 단위")).to_have_value("cm")
        expect(editor.get_by_label("소수점 허용")).to_be_checked()
        editor.get_by_role("button", name="저장", exact=True).click()
        expect(editor).not_to_be_visible()

        phone = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        phone.goto(base + "/score")
        expect(phone.get_by_role("heading", name="점수 입력")).to_be_visible()
        expect(phone.get_by_role("button", name="로그인")).to_have_count(0)
        expect(phone.get_by_role("button", name="참가자·점수 초기화")).to_have_count(0)
        assert phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        phone.get_by_role("button", name="새 참가자").click()
        name = phone.get_by_label("닉네임", exact=True)
        name.press_sequentially("Test123")
        expect(name).to_have_value("Test")
        phone.get_by_label("참가 번호 (선택)").press_sequentially("a07")
        expect(phone.get_by_label("참가 번호 (선택)")).to_have_value("07")
        phone.get_by_label("학번 (선택 · 비공개)").fill("01023")
        phone.get_by_label("실제 이름 (선택 · 비공개)").fill("검증 학생")
        phone.get_by_label("익명 등록 (닉네임 자동 생성)").check()
        expect(name).to_be_disabled()
        assert phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        phone.get_by_text("m로 측정한 거리 변환", exact=True).click()
        phone.get_by_label("측정 거리 (m)").fill("1.855")
        phone.get_by_role("button", name="cm로 입력").click()
        expect(phone.get_by_label("측정 거리", exact=True)).to_have_value("185.5")
        phone.get_by_role("button", name="기록 저장").click()
        expect(phone.get_by_label("측정 거리", exact=True)).to_have_value("")
        expect(phone.get_by_text("기록을 저장했습니다.")).to_be_visible()

        spectator = browser.new_page()
        sockets = []

        def connect_socket(route):
            sockets.append(route)
            route.connect_to_server()

        spectator.route_web_socket("**/ws", connect_socket)
        spectator.goto(base + "/leaderboard")
        expect(spectator.get_by_role("table", name="제자리멀리뛰기 전체 순위")).to_contain_text("185.5")
        expect(spectator.get_by_role("table", name="제자리멀리뛰기 전체 순위")).to_contain_text("익명 ")
        expect(spectator.get_by_text("01023", exact=False)).to_have_count(0)
        expect(spectator.get_by_text("검증 학생", exact=False)).to_have_count(0)
        admin.goto(base + "/admin/participants")
        admin.get_by_role("button", name="1개 보기").click()
        expect(admin.get_by_role("dialog")).to_contain_text("01023")
        expect(admin.get_by_role("dialog")).to_contain_text("검증 학생")
        expect(spectator.get_by_text("127.0.0.1", exact=False)).to_have_count(0)
        expect(spectator.locator("#live")).to_have_attribute("data-state", "online")
        spectator.route("**/api/board", lambda route: route.abort())
        sockets[-1].close(code=1012)
        expect(spectator.get_by_text("현장 서버에 연결할 수 없습니다")).to_be_visible()
        expect(spectator.get_by_role("table")).to_have_count(0)
        expect(spectator.get_by_role("heading", name="뭉탱이 월드")).to_be_visible()
        spectator.unroute("**/api/board")
        expect(spectator.get_by_role("table", name="제자리멀리뛰기 전체 순위")).to_contain_text("185.5")
        admin.goto(base + "/admin")
        admin.get_by_role("button", name="서버 종료").click()
        admin.get_by_role("dialog").get_by_role("button", name="종료", exact=True).click()
        expect(admin.get_by_text("종료 요청을 보냈습니다")).to_be_visible()


def test_public_pages_works_without_rankup_server(tmp_path):
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from scripts.export_pages import export_pages

    export_pages(tmp_path / "rankup")
    handler = partial(SimpleHTTPRequestHandler, directory=tmp_path)
    chrome = next((str(item) for item in CHROME_PATHS if item.is_file()), None)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=chrome, headless=True)
                page = browser.new_page(viewport={"width": 1366, "height": 900})
                requests = []
                page.on("request", lambda request: requests.append(request.url))
                base = f"http://127.0.0.1:{server.server_port}"
                page.goto(base + "/rankup/#server=http%3A%2F%2F192.168.0.10%3A8000")
                expect(page.get_by_role("heading", name="스포츠 랭킹 예시")).to_be_visible()
                expect(page.get_by_role("heading", name="제자리멀리뛰기")).to_be_visible()
                expect(page.get_by_role("table")).to_have_count(1)
                expect(page.get_by_role("textbox")).to_have_count(0)
                expect(page.get_by_text("192.168.0.10", exact=False)).to_have_count(0)
                expect(page.get_by_role("link", name="실시간 랭킹 열기")).to_have_count(0)
                expect(page.get_by_role("link", name="현장 접속")).to_have_count(0)
                expect(page.get_by_role("heading", name="현장 서버 접속")).to_have_count(0)
                expect(page.get_by_role("link", name="운영자")).to_have_count(0)
                expect(page.get_by_role("button", name="기록 저장")).to_have_count(0)
                assert all(url.startswith(base + "/rankup/") for url in requests)
        finally:
            server.shutdown()
            thread.join(timeout=5)

