import argparse
import json
import logging
import socket
import subprocess
import sys
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import uvicorn

from rankup.app import create_app
from rankup.network import local_urls
from rankup.storage import StorageError, Store
from rankup.tunnel import TunnelScope


class RankUpServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started and self.open_browser:
            webbrowser.open(self.local_admin)


def rankup_running(port):
    # Probe loopback without consulting system proxy settings.
    try:
        with build_opener(ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/session", timeout=2) as response:
            return response.headers.get("X-RankUp") == "1" and json.load(response).get("local") is True
    except (OSError, ValueError, AttributeError):
        return False


def main():
    frozen = bool(getattr(sys, "frozen", False))
    folder = Path(sys.executable if frozen else __file__).resolve().parent
    parser = argparse.ArgumentParser(description="RankUp · 실시간 축제 랭킹")
    parser.add_argument("--data-dir", type=Path, default=folder / "RankUpData")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--recover", type=Path, metavar="BACKUP_ZIP")
    tunnel_options = parser.add_mutually_exclusive_group()
    tunnel_options.add_argument("--tunnel", action="store_true", help="외부 접속용 Cloudflare Tunnel 시작 (기본값)")
    tunnel_options.add_argument("--no-tunnel", dest="tunnel", action="store_false", help="현장 LAN에서만 실행")
    parser.set_defaults(tunnel=True)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("포트는 0~65535 범위에서 입력하세요.")
    args.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(), RotatingFileHandler(
            args.data_dir / "rankup.log", maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )],
    )
    if args.recover:
        try:
            Store(args.data_dir).recover_offline(args.recover)
        except StorageError as exc:
            logging.getLogger("rankup").error("%s", exc)
            return 1
        print("복구 완료. 서버를 다시 실행하세요.", flush=True)
        return 0

    open_browser = not args.no_browser and args.host in {"0.0.0.0", "127.0.0.1"}
    try:
        family = socket.AF_INET6 if ":" in args.host else socket.AF_INET
        main_socket = socket.create_server((args.host, args.port), family=family)
    except OSError as exc:
        if args.host in {"0.0.0.0", "127.0.0.1"} and rankup_running(args.port):
            print("RankUp이 이미 실행 중입니다. 기존 관리자 화면을 사용하세요.", flush=True)
            if open_browser:
                webbrowser.open(f"http://127.0.0.1:{args.port}/admin")
            return 0
        logging.getLogger("rankup").error("%s:%s에서 서버를 열지 못했습니다. 포트 점유나 주소를 확인하세요. %s",
                                         args.host, args.port, exc)
        if open_browser and sys.stdin.isatty():
            try:
                input("종료하려면 Enter를 누르세요.")
            except EOFError:
                pass
        return 1

    port = main_socket.getsockname()[1]
    print("\nRankUp · 실시간 축제 랭킹", flush=True)
    print(f"운영 데이터  {args.data_dir}", flush=True)
    if args.host == "0.0.0.0":
        addresses = local_urls(port)
    else:
        host = f"[{args.host}]" if ":" in args.host else args.host
        addresses = [f"http://{host}:{port}"]
    print(f"관리자  {addresses[0]}/admin", flush=True)
    for address in addresses:
        print(f"랭킹  {address}/leaderboard", flush=True)
    print("정상 종료  관리자 대시보드의 서버 종료 버튼 또는 이 창에서 Ctrl+C\n", flush=True)
    server = RankUpServer(uvicorn.Config(app=None, host=args.host, port=port, access_log=False,
                                        proxy_headers=False, ws="websockets-sansio", timeout_graceful_shutdown=10))
    server.open_browser = open_browser
    server.local_admin = f"http://127.0.0.1:{port}/admin"
    server.config.app = create_app(args.data_dir, port=port, shutdown=lambda: setattr(server, "should_exit", True))
    sockets = [main_socket]
    tunnel = None
    binary = folder / "cloudflared-windows-amd64.exe"
    try:
        if args.tunnel:
            if binary.is_file():
                tunnel_socket = None
                try:
                    tunnel_socket = socket.create_server(("127.0.0.1", 0))
                    tunnel_port = tunnel_socket.getsockname()[1]
                    tunnel = subprocess.Popen(
                        [str(binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{tunnel_port}"]
                    )
                    sockets.append(tunnel_socket)
                    server.config.app = TunnelScope(server.config.app, tunnel_port)
                    print("Cloudflare Tunnel 시작 중: 아래 https 주소를 사용하세요.", flush=True)
                except OSError as exc:
                    if tunnel_socket is not None:
                        tunnel_socket.close()
                    print(f"Cloudflare Tunnel 실행 실패: {exc}", flush=True)
            else:
                print("cloudflared 파일이 없어 외부 접속을 시작하지 못했습니다.", flush=True)
        server.run(sockets=sockets)
    except KeyboardInterrupt:
        pass
    finally:
        for listener in sockets:
            listener.close()
        if tunnel is not None and tunnel.poll() is None:
            tunnel.terminate()
            try:
                tunnel.wait(timeout=5)
            except subprocess.TimeoutExpired:
                tunnel.kill()
                tunnel.wait()

    return 0 if server.started else 1


if __name__ == "__main__":
    sys.exit(main())

