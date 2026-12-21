import ipaddress
import socket
from urllib.parse import urlsplit


def lan_addresses():
    candidates = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            candidates.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        candidates.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return list(dict.fromkeys(addr for addr in candidates if not ipaddress.ip_address(addr).is_loopback))


def local_urls(port):
    return [f"http://{host}:{port}" for host in ["127.0.0.1", *lan_addresses()]]


def public_url(request, custom):
    if custom:
        return custom.rstrip("/") + "/leaderboard"
    address = urlsplit(str(request.base_url))
    hostname = address.hostname
    ips = lan_addresses()
    if hostname in {"127.0.0.1", "localhost", "::1"} and ips:
        return f"{address.scheme}://{ips[0]}:{address.port or 80}/leaderboard"
    return str(request.base_url).rstrip("/") + "/leaderboard"

