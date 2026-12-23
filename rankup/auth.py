import base64
import hashlib
import hmac
import secrets
import threading
import time
from ipaddress import ip_address, ip_network
from dataclasses import dataclass

from fastapi import HTTPException, Request

COOKIE = "rankup_session"
DURATION = 12 * 3600
ITERATIONS = 600_000


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return base64.b64encode(salt + digest).decode("ascii")


def verify_password(password, encoded):
    try:
        stored = base64.b64decode(encoded, validate=True)
    except ValueError:
        return False
    salt, expected = stored[:16], stored[16:]
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return hmac.compare_digest(actual, expected)


@dataclass
class Session:
    user_id: str
    password_hash: str
    csrf: str
    expiry: float


class Auth:
    def __init__(self):
        self.lock = threading.Lock()
        self.sessions = {}
        self.failures = {}

    def session(self, request):
        token = request.cookies.get(COOKIE, "")
        with self.lock:
            entry = self.sessions.get(token)
            if entry and entry.expiry > time.monotonic():
                return entry
        return None

    def issue(self, request, response, user):
        token = secrets.token_urlsafe(32)
        entry = Session(user.id, user.password_hash, secrets.token_urlsafe(24), time.monotonic() + DURATION)
        with self.lock:
            self.sessions = {k: v for k, v in self.sessions.items() if v.expiry > time.monotonic()}
            self.sessions.pop(request.cookies.get(COOKIE, ""), None)
            self.sessions[token] = entry
        response.set_cookie(COOKIE, token, httponly=True, secure=request.url.scheme == "https",
                            samesite="strict", max_age=DURATION)
        return {"role": user.role, "username": user.username, "csrf": entry.csrf}

    def clear(self, request=None):
        with self.lock:
            if request is None:
                self.sessions.clear()
            else:
                self.sessions.pop(request.cookies.get(COOKIE, ""), None)

    def guard(self, request, state, admin=False, write=False):
        entry = self.session(request)
        user = next((u for u in state.users if entry and u.id == entry.user_id and u.active
                     and u.password_hash == entry.password_hash), None)
        if not user:
            raise HTTPException(401, "로그인이 필요합니다.")
        if admin and user.role != "admin":
            raise HTTPException(403, "관리자 계정이 필요합니다.")
        if write and not hmac.compare_digest(entry.csrf, request.headers.get("x-rankup-csrf", "")):
            raise HTTPException(403, "보안 토큰이 만료됐습니다. 페이지를 새로고침하세요.")
        return user

    def login(self, state, request, data):
        address = request.client.host
        current = time.monotonic()
        with self.lock:
            self.failures = {k: v for k, v in self.failures.items() if v[0] > current - 120}
            expiry, tries = self.failures.get(address, (current, 0))
            if tries >= 12:
                raise HTTPException(429, "로그인 시도가 많습니다. 2분 후 다시 시도하세요.")
            self.failures[address] = (expiry, tries + 1)
        user = next((u for u in state.users if u.active and u.username.casefold() == data.username.casefold()), None)
        if user:
            valid = verify_password(data.password, user.password_hash)
        else:
            hash_password(data.password)
            valid = False
        if not valid:
            raise HTTPException(401, "계정 이름 또는 비밀번호를 확인하세요.")
        with self.lock:
            self.failures.pop(address, None)
        return user


def is_local(request: Request):
    return request.client is not None and request.client.host in {"127.0.0.1", "::1", "::ffff:127.0.0.1"}


LAN_RANGES = tuple(ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"))


def local_address(host):
    if not host:
        return False
    try:
        address = ip_address(host)
    except ValueError:
        return False
    address = getattr(address, "ipv4_mapped", None) or address
    return address.is_loopback or any(address in network for network in LAN_RANGES)


def score_access(request: Request):
    if request.scope.get("rankup.tunnel") or not request.client or not local_address(request.client.host):
        return False
    host = request.url.hostname
    return host == "localhost" or local_address(host)


def require_score_access(request: Request):
    if not score_access(request):
        raise HTTPException(403, "현장 Wi-Fi에서 점수 입력 페이지를 열어 주세요.")


def verify_origin(request: Request):
    origin = request.headers.get("origin")
    if request.headers.get("x-rankup-request") != "1" or (
        origin and origin != f"{request.url.scheme}://{request.headers.get('host')}"
    ):
        raise HTTPException(403, "같은 RankUp 주소에서 요청을 다시 시도하세요.")

