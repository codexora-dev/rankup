import logging
import os
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from filelock import FileLock, Timeout
from pydantic import ValidationError

from .models import Audit, State, now

log = logging.getLogger("rankup")
MAX_STATE = 128 * 1024 * 1024
BACKUP_PATTERN = re.compile(r"^rankup-[\w-]+\.zip$")


class StorageError(Exception):
    pass


def atomic_file(path, write):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".rankup-", delete=False) as stream:
            temporary = Path(stream.name)
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_backup(path):
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) != 1 or entries[0].filename != "state.json" or entries[0].file_size > MAX_STATE:
                raise ValueError("잘못된 백업 구성")
            return State.model_validate_json(archive.read(entries[0]))
    except Exception as exc:
        raise StorageError("백업 파일이 손상됐거나 지원하는 데이터 형식이 아닙니다.") from exc


class Store:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "state.json"
        self.backups = self.directory / "backups"
        self.backups.mkdir(exist_ok=True)
        self.lock = FileLock(str(self.directory / ".state.lock"), timeout=12)
        self.process_lock = FileLock(str(self.directory / ".server.lock"), timeout=0)
        self.state = None
        self.signature = None
        self.on_change = lambda: None
        self.last_backup = None
        self.next_backup = None
        self.backup_error = None
        self.storage_error = None

    def initialize(self):
        with self.lock:
            if not self.path.exists() and not any(self.backups.glob("rankup-*.zip")):
                self._write(State())
            else:
                self._load()

    def _signature(self):
        stat = self.path.stat()
        return stat.st_mtime_ns, stat.st_size, stat.st_ino

    def _load(self):
        try:
            signature = self._signature()
            if self.state is None or signature != self.signature:
                if signature[1] > MAX_STATE:
                    raise ValueError("파일 크기 초과")
                self.state = State.model_validate_json(self.path.read_bytes())
                self.signature = signature
            self.storage_error = None
            return self.state
        except (OSError, ValueError, ValidationError) as exc:
            self.storage_error = "운영 데이터 파일에 접근할 수 없거나 파일이 손상됐습니다. README의 복구 절차를 확인하세요."
            raise StorageError(self.storage_error) from exc

    def snapshot(self):
        with self.lock:
            return self._load()

    def _write(self, state):
        payload = (state.model_dump_json(indent=2) + "\n").encode("utf-8")
        if len(payload) > MAX_STATE:
            raise StorageError("운영 파일 크기 한도에 도달했습니다.")
        try:
            atomic_file(self.path, lambda stream: stream.write(payload))
        except OSError as exc:
            raise StorageError("운영 데이터를 저장하지 못했습니다. 디스크 여유 공간과 파일 권한을 확인하세요.") from exc
        self.state = state
        self.signature = self._signature()

    def change(self, action, wait_backup=None):
        with self.lock:
            original = self._load()
            updated = original.model_copy(deep=True)
            result = action(updated)
            if updated == original:
                return result
            if wait_backup:
                self._backup(original, wait_backup)
            updated.revision = original.revision + 1
            self._write(updated)
        self.on_change()
        return result

    def _backup(self, state, reason):
        label = f"rankup-{now():%Y%m%d-%H%M%S-%f}-{reason}-{uuid4().hex[:8]}.zip"
        destination = self.backups / label
        payload = state.model_dump_json().encode("utf-8")

        def compress(stream):
            with ZipFile(stream, "w", ZIP_DEFLATED, compresslevel=3) as archive:
                archive.writestr("state.json", payload)

        try:
            atomic_file(destination, compress)
            read_backup(destination)
            self.last_backup = now()
        except (OSError, StorageError) as exc:
            self.backup_error = "로컬 ZIP 백업을 만들거나 검증하지 못했습니다."
            log.exception(self.backup_error)
            raise StorageError(self.backup_error) from exc
        failures = []
        if state.settings.external_path:
            try:
                external = Path(state.settings.external_path)
                if not external.is_dir():
                    raise OSError("외부 백업 폴더 없음")
                if external.resolve() != self.backups.resolve():
                    atomic_file(external / label, lambda stream: stream.write(destination.read_bytes()))
                    read_backup(external / label)
            except (OSError, StorageError):
                failures.append("외부 백업에 실패했습니다. USB 연결과 저장 경로를 확인하세요.")
                log.exception(failures[-1])
        try:
            self._prune(state.settings)
        except OSError:
            failures.append("만료된 로컬 백업 파일을 정리하지 못했습니다.")
            log.exception(failures[-1])
        self.backup_error = " ".join(failures) or None
        return label

    def _prune(self, settings):
        cutoff = (now() - timedelta(days=settings.retention)).timestamp()
        files = self.list_backups()
        for index, item in enumerate(files):
            if index >= settings.backup_limit or (index > 0 and item["time"] < cutoff):
                (self.backups / item["name"]).unlink(missing_ok=True)

    def backup(self, reason):
        with self.lock:
            return self._backup(self._load(), reason)

    def list_backups(self):
        results = []
        for path in sorted(self.backups.glob("rankup-*.zip"), reverse=True):
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            results.append({"name": path.name, "time": stat.st_mtime, "size": stat.st_size})
        return results

    def restore(self, name, actor, authorize):
        if not BACKUP_PATTERN.fullmatch(name):
            raise StorageError("백업 이름이 올바르지 않습니다.")
        with self.lock:
            current = self._load()
            authorize(current)
            recovered = read_backup(self.backups / name)
            if not recovered.users:
                raise StorageError("관리자 설정 전 백업입니다. 초기 상태로 복원하려면 서버를 종료하고 README의 복구 절차를 사용하세요.")
            self._backup(current, "before-restore")
            recovered.revision = current.revision + 1
            recovered.audit = current.audit + [Audit(actor=actor, action="backup.restore", subject=name)]
            self._write(recovered)
        self.on_change()

    def recover_offline(self, file):
        try:
            with self.process_lock, self.lock:
                recovered = read_backup(file)
                if self.path.exists():
                    preserved = self.directory / f"preserved-{uuid4().hex}.json"
                    atomic_file(preserved, lambda stream: stream.write(self.path.read_bytes()))
                self._write(recovered)
                self._backup(recovered, "recovered")
        except Timeout as exc:
            raise StorageError("서버를 정상 종료한 후 복구하세요.") from exc

