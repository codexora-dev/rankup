import os
import socket
import subprocess
import sys
import time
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
        assert tv.request.get(base + "/api/qr").headers["content-type"] == "image/png"
        assert tv.request.get(base + "/static/PretendardVariable.woff2").ok
        assert tv.request.get(base + "/static/booth-hero.webp").ok

        admin = host.new_page()
        admin.on("pageerror", lambda error: errors.append(str(error)))
        admin.goto(base + "/admin")
        admin.get_by_label("계정 이름").fill("browser-admin")
        admin.get_by_label("비밀번호").fill("browser-only-password")
        admin.get_by_role("button", name="관리자 계정 만들기").click()
        expect(admin).to_have_url(base + "/admin/events")
        for name in ("농구 테스트", "멀리뛰기 테스트", "비공개 테스트"):
            admin.get_by_role("button", name="종목 추가").click()
            modal = admin.get_by_role("dialog")
            modal.get_by_label("종목 이름").fill(name)
            if name == "비공개 테스트":
                modal.get_by_label("공개", exact=False).uncheck()
            modal.get_by_role("button", name="저장").click()
            expect(admin.get_by_role("dialog")).not_to_be_visible()
        basketball = tv.locator(".event-board").filter(has=tv.get_by_role("heading", name="농구 테스트"))
        jump = tv.locator(".event-board").filter(has=tv.get_by_role("heading", name="멀리뛰기 테스트"))
        expect(basketball).to_be_visible()
        expect(jump).to_be_visible()
        expect(tv.get_by_role("heading", name="비공개 테스트")).to_have_count(0)
        expect(tv.get_by_role("button", name="농구 테스트")).to_have_count(0)
        left, right = basketball.bounding_box(), jump.bounding_box()
        assert left["x"] < right["x"] and left["y"] == right["y"]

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
        phone.get_by_label("종목", exact=True).select_option(label="농구 테스트")
        phone.get_by_role("button", name="새 참가자").click()
        phone.get_by_label("닉네임", exact=True).fill("브라우저 검증")
        phone.get_by_label("참가 번호 (선택)").fill("024")
        phone.get_by_label("점수", exact=True).fill("17")
        phone.get_by_role("button", name="기록 저장").click()
        expect(phone.get_by_text("기록을 저장했습니다.")).to_be_visible()
        assert not errors, errors
        expect(basketball.get_by_role("table")).to_contain_text("브라우저 검증")
        expect(basketball.get_by_role("table")).to_contain_text("17")
        expect(jump.get_by_text("아직 기록이 없습니다")).to_be_visible()
        phone.get_by_label("종목", exact=True).select_option(label="멀리뛰기 테스트")
        phone.get_by_label("참가자", exact=True).select_option(label="사전 등록")
        phone.get_by_label("점수", exact=True).fill("22")
        phone.get_by_role("button", name="기록 저장").click()
        expect(jump.get_by_role("table")).to_contain_text("사전 등록")
        expect(jump.get_by_role("table")).to_contain_text("22")
        expect(basketball.get_by_role("table")).to_contain_text("17")

        public_phone = phone_context.new_page()
        public_phone.on("pageerror", lambda error: errors.append(str(error)))
        public_phone.goto(base + "/leaderboard")
        mobile_basketball = public_phone.locator(".event-board").filter(
            has=public_phone.get_by_role("heading", name="농구 테스트"))
        mobile_jump = public_phone.locator(".event-board").filter(
            has=public_phone.get_by_role("heading", name="멀리뛰기 테스트"))
        expect(mobile_basketball.get_by_role("table")).to_contain_text("17")
        expect(mobile_jump.get_by_role("table")).to_contain_text("22")
        top, bottom = mobile_basketball.bounding_box(), mobile_jump.bounding_box()
        assert top["x"] == bottom["x"] and top["y"] < bottom["y"]
        assert public_phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        query = public_phone.get_by_role("searchbox", name="전체 종목 랭킹 검색")
        query.fill("024")
        expect(mobile_basketball.get_by_role("table")).to_contain_text("브라우저 검증")
        expect(mobile_jump).to_be_hidden()
        query.fill("사전 등록")
        expect(mobile_jump.get_by_role("table")).to_contain_text("사전 등록")
        expect(mobile_basketball).to_be_hidden()
        query.fill("결과 없음")
        expect(public_phone.get_by_text("검색 결과가 없습니다")).to_be_visible()
        query.clear()
        expect(mobile_basketball).to_be_visible()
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
        expect(basketball.get_by_role("table")).to_contain_text("17")

        admin.get_by_role("link", name="백업", exact=True).click()
        admin.get_by_role("button", name="지금 백업").click()
        expect(admin.get_by_text("ZIP 백업을 만들었습니다.")).to_be_visible()
        expect(admin.locator("tbody tr").first).to_contain_text("manual")
        admin.get_by_role("link", name="운영 현황").click()
        admin.get_by_role("button", name="서버 종료").click()
        admin.get_by_role("dialog").get_by_role("button", name="종료", exact=True).click()
        expect(admin.get_by_text("종료 요청을 보냈습니다")).to_be_visible()
        process.wait(timeout=20)
        assert process.returncode == 0
        assert list((directory / "backups").glob("*-stop-*.zip"))




def test_sport_presets_and_offline_board(running_server):
    base, _, _ = running_server
    chrome = next((str(item) for item in CHROME_PATHS if item.is_file()), None)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, headless=True)
        phone = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        phone.goto(base + "/admin")
        phone.get_by_label("계정 이름").fill("sport-admin")
        phone.get_by_label("비밀번호").fill("local-test-password-only")
        phone.get_by_role("button", name="관리자 계정 만들기").click()
        expect(phone).to_have_url(base + "/admin/events")
        for name in ("야구", "농구", "제자리멀리뛰기"):
            phone.get_by_role("button", name=name, exact=False).click()
            editor = phone.get_by_role("dialog")
            expect(editor.get_by_label("종목 이름")).to_have_value(name)
            if name == "야구":
                editor.get_by_label("홈런", exact=True).fill("5")
            elif name == "제자리멀리뛰기":
                expect(editor.get_by_label("점수 단위")).to_have_value("cm")
                expect(editor.get_by_label("소수점 허용")).to_be_checked()
            editor.get_by_role("button", name="저장", exact=True).click()
            expect(editor).not_to_be_visible()

        phone.goto(base + "/operator")
        events = phone.get_by_label("종목", exact=True)
        events.select_option(label="야구")
        phone.get_by_role("button", name="새 참가자").click()
        phone.get_by_label("닉네임", exact=True).fill("스포츠 검증")
        phone.get_by_role("button", name="홈런 +5", exact=True).click()
        phone.get_by_role("button", name="2루타 +2", exact=True).click()
        expect(phone.get_by_label("야구 점수", exact=True)).to_have_value("7")
        phone.get_by_role("button", name="기록 저장").click()
        expect(phone.get_by_text("기록을 저장했습니다.")).to_be_visible()
        expect(phone.get_by_label("참가자", exact=True).locator("option:checked")).to_have_text("스포츠 검증")

        events.select_option(label="농구")
        expect(phone.get_by_label("성공 횟수", exact=True)).to_have_value("")
        phone.get_by_role("button", name="성공 +1", exact=True).click()
        phone.get_by_role("button", name="+5", exact=True).click()
        expect(phone.get_by_label("성공 횟수", exact=True)).to_have_value("6")
        phone.get_by_role("button", name="기록 저장").click()
        expect(phone.get_by_label("성공 횟수", exact=True)).to_have_value("")
        expect(phone.get_by_label("참가자", exact=True).locator("option:checked")).to_have_text("스포츠 검증")

        events.select_option(label="제자리멀리뛰기")
        phone.get_by_text("m로 측정한 거리 변환", exact=True).click()
        phone.get_by_label("측정 거리 (m)").fill("1.855")
        phone.get_by_role("button", name="cm로 입력").click()
        expect(phone.get_by_label("측정 거리", exact=True)).to_have_value("185.5")
        phone.get_by_role("button", name="기록 저장").click()
        expect(phone.get_by_label("측정 거리", exact=True)).to_have_value("")

        spectator = browser.new_page()
        sockets = []

        def connect_socket(route):
            sockets.append(route)
            route.connect_to_server()

        spectator.route_web_socket("**/ws", connect_socket)
        spectator.goto(base + "/leaderboard")
        expect(spectator.get_by_role("table", name="야구 전체 순위")).to_contain_text("7")
        expect(spectator.get_by_role("table", name="농구 전체 순위")).to_contain_text("6")
        expect(spectator.get_by_role("table", name="제자리멀리뛰기 전체 순위")).to_contain_text("185.5")
        expect(spectator.locator("#live")).to_have_attribute("data-state", "online")
        spectator.route("**/api/board", lambda route: route.abort())
        sockets[-1].close(code=1012)
        expect(spectator.get_by_text("현장 서버에 연결할 수 없습니다")).to_be_visible()
        expect(spectator.get_by_role("table")).to_have_count(0)
        expect(spectator.get_by_role("heading", name="뭉탱이 월드")).to_be_visible()
        spectator.unroute("**/api/board")
        expect(spectator.get_by_role("table", name="제자리멀리뛰기 전체 순위")).to_contain_text("185.5")
        phone.goto(base + "/admin")
        phone.get_by_role("button", name="서버 종료").click()
        phone.get_by_role("dialog").get_by_role("button", name="종료", exact=True).click()
        expect(phone.get_by_text("종료 요청을 보냈습니다")).to_be_visible()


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
                expect(page.get_by_role("table")).to_have_count(3)
                expect(page.get_by_label("현장 서버 주소")).to_have_value("http://192.168.0.10:8000")
                expect(page.get_by_role("link", name="운영자")).to_have_count(0)
                expect(page.get_by_role("button", name="기록 저장")).to_have_count(0)
                assert all(url.startswith(base + "/rankup/") for url in requests)
                page.get_by_label("현장 서버 주소").fill("javascript://invalid")
                page.get_by_role("button", name="실시간 랭킹 열기").click()
                expect(page.locator("#connect-error")).to_be_visible()
        finally:
            server.shutdown()
            thread.join(timeout=5)

