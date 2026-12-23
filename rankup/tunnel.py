import logging
import re
import subprocess
from ipaddress import ip_address
from queue import Empty, SimpleQueue
from threading import Event, Thread
from time import monotonic
from urllib.request import ProxyHandler, build_opener


class QuickTunnel:
    address_pattern = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com\b")
    address_timeout = 75
    delay_notice = 75
    probe_interval = 5
    attempts = 2

    def __init__(self, binary, port):
        self.command = [str(binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
        self.stopping = Event()
        self.worker = Thread(target=self.run, name="rankup-tunnel", daemon=True)

    def start(self):
        print("Cloudflare 외부 주소 확인 중. 현장 서버는 바로 사용할 수 있습니다.", flush=True)
        self.worker.start()

    def close(self):
        self.stopping.set()
        self.worker.join(timeout=12)

    def read_address(self, stream, addresses):
        with stream:
            for line in stream:
                match = self.address_pattern.search(line)
                if match:
                    addresses.put(match.group())
                elif " ERR " in line:
                    logging.getLogger("rankup.tunnel").warning("%s", line.strip())

    def wait_for_address(self, process, addresses):
        opener = build_opener(ProxyHandler({}))
        deadline = monotonic() + self.address_timeout
        address = None
        notice_at = None
        while not self.stopping.is_set() and process.poll() is None:
            if address is None:
                if monotonic() >= deadline:
                    break
                try:
                    address = addresses.get(timeout=1)
                except Empty:
                    continue
                print(f"Cloudflare 링크 발급 (접속 확인 중)  {address}/leaderboard", flush=True)
                notice_at = monotonic() + self.delay_notice
            if notice_at is not None and monotonic() >= notice_at:
                print("Cloudflare 주소가 DNS에 등록되기를 기다리는 중입니다. 현장 서버는 계속 이용할 수 있습니다.", flush=True)
                notice_at = None
            try:
                with opener.open(address + "/api/session", timeout=4) as response:
                    if response.url == address + "/api/session" and response.headers.get("X-RankUp") == "1":
                        return address
            except (OSError, ValueError):
                pass
            self.stopping.wait(self.probe_interval)
        return None

    def run(self):
        for attempt in range(self.attempts):
            if self.stopping.is_set():
                return
            try:
                process = subprocess.Popen(
                    self.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                )
            except OSError as exc:
                logging.getLogger("rankup.tunnel").error("Cloudflare Tunnel 실행 실패: %s", exc)
                break
            try:
                addresses = SimpleQueue()
                Thread(target=self.read_address, args=(process.stdout, addresses), daemon=True).start()
                address = self.wait_for_address(process, addresses)
                if address and not self.stopping.is_set():
                    print(f"Cloudflare 접속 준비 완료  {address}/leaderboard", flush=True)
                    while not self.stopping.wait(1) and process.poll() is None:
                        pass
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            if not self.stopping.is_set() and attempt + 1 < self.attempts:
                print("Cloudflare 연결 프로그램을 다시 시작합니다.", flush=True)
        if not self.stopping.is_set():
            print("Cloudflare 외부 연결을 확인하지 못했습니다. 현장 서버는 계속 이용할 수 있습니다.", flush=True)


class TunnelScope:
    def __init__(self, app, port):
        self.app = app
        self.port = port

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and (scope.get("server") or (None, None))[1] == self.port:
            scope = dict(scope)
            scope["rankup.tunnel"] = True
            scope["scheme"] = "https" if scope["type"] == "http" else "wss"
            try:
                address = ip_address(dict(scope.get("headers", [])).get(b"cf-connecting-ip", b"").decode("ascii"))
                if not address.is_global:
                    raise ValueError("non-public address")
                client = str(address)
            except (ValueError, UnicodeDecodeError):
                client = "tunnel"
            scope["client"] = (client, 0)
        await self.app(scope, receive, send)
