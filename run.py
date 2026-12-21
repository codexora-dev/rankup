import socket
import subprocess
from rankup.tunnel import TunnelScope
import argparse
import logging
import sys
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from rankup.app import create_app
from rankup.network import local_urls
from rankup.storage import StorageError, Store


class RankUpServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started and self.open_browser:
            webbrowser.open(self.local_admin)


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
    tunnel_options.add_argument("--tunnel", action="store_true", help="외부 접속용 Cloudflare Tunnel 시작")
    tunnel_options.add_argument("--no-tunnel", dest="tunnel", action="store_false", help="현장 LAN에서만 실행 (기본값)")
    parser.set_defaults(tunnel=False)
    args = parser.parse_args()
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
    print("\nRankUp · 실시간 축제 랭킹", flush=True)
    print(f"운영 데이터  {args.data_dir}", flush=True)
    if args.host == "0.0.0.0":
        addresses = local_urls(args.port)
    else:
        host = f"[{args.host}]" if ":" in args.host else args.host
        addresses = [f"http://{host}:{args.port}"]
    print(f"관리자  {addresses[0]}/admin", flush=True)
    for address in addresses:
        print(f"랭킹  {address}/leaderboard", flush=True)
    print("정상 종료  관리자 대시보드의 서버 종료 버튼 또는 이 창에서 Ctrl+C\n", flush=True)
    server = RankUpServer(uvicorn.Config(app=None, host=args.host, port=args.port, access_log=False,
                                        proxy_headers=False, ws="websockets-sansio", timeout_graceful_shutdown=10))
    server.open_browser = not args.no_browser and args.host in {"0.0.0.0", "127.0.0.1"}
    server.local_admin = f"http://127.0.0.1:{args.port}/admin"
    server.config.app = create_app(args.data_dir, port=args.port, shutdown=lambda: setattr(server, "should_exit", True))
    sockets = None
    tunnel = None
    binary = folder / "cloudflared-windows-amd64.exe"
    if args.tunnel:
        if binary.is_file():
            main_socket = server.config.bind_socket()
            tunnel_socket = socket.create_server(("127.0.0.1", 0))
            tunnel_port = tunnel_socket.getsockname()[1]
            server.config.app = TunnelScope(server.config.app, tunnel_port)
            try:
                tunnel = subprocess.Popen([str(binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{tunnel_port}"])
                sockets = [main_socket, tunnel_socket]
                print("Cloudflare Tunnel 시작 중: 아래 https 주소를 사용하세요.", flush=True)
            except OSError as exc:
                main_socket.close()
                tunnel_socket.close()
                print(f"Cloudflare Tunnel 실행 실패: {exc}", flush=True)
        else:
            print("cloudflared 파일이 없어 외부 접속을 시작하지 못했습니다.", flush=True)

    try:
        server.run(sockets=sockets)
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel is not None:
            tunnel.terminate()
            try:
                tunnel.wait(timeout=5)
            except subprocess.TimeoutExpired:
                tunnel.kill()
                tunnel.wait()
                
    return 0 if server.started else 1


if __name__ == "__main__":
    sys.exit(main())

