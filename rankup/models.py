import base64
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from unicodedata import normalize
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator, model_validator


def now():
    return datetime.now(timezone.utc)


def new_id():
    return uuid4().hex


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Name = Annotated[str, StringConstraints(min_length=1, max_length=60)]
UserName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{3,32}$")]
Password = Annotated[str, StringConstraints(strip_whitespace=False, min_length=10, max_length=128)]
Color = Annotated[str, StringConstraints(pattern=r"^#[A-Fa-f0-9]{6}$")]
Score = Annotated[Decimal, Field(max_digits=12, decimal_places=4)]
Icon = Literal["trophy", "target", "timer", "basketball", "medal", "zap", "flag", "activity", "baseball", "jump"]
Sport = Literal["custom", "baseball", "basketball", "standing_jump"]
HitValue = Annotated[int, Field(ge=0, le=10000)]
Role = Literal["admin", "operator"]
MUSIC_LIMIT = 10 * 1024 * 1024


class Design(Model):
    festival: Name = "학교 축제"
    booth: Name = "뭉탱이 월드"
    date: Annotated[str, StringConstraints(max_length=32)] = "12월 24일"
    accent: Color = "#94a5ff"
    theme: Literal["arena", "midnight", "contrast"] = "arena"
    animation: bool = True
    sound: bool = False
    music_enabled: bool = True
    music_loop: bool = True
    artwork: bool = True


class Settings(Model):
    rotation: Annotated[int, Field(ge=5, le=300)] = 15
    auto_rotate: bool = True
    overall: bool = False
    interval: Annotated[int, Field(ge=1, le=1440)] = 5
    retention: Annotated[int, Field(ge=1, le=365)] = 14
    backup_limit: Annotated[int, Field(ge=3, le=1000)] = 200
    external_path: Annotated[str, StringConstraints(max_length=800)] = ""
    public_url: Annotated[str, StringConstraints(max_length=300)] = ""

    @field_validator("external_path")
    @classmethod
    def absolute_external_path(cls, value):
        if value and not Path(value).is_absolute():
            raise ValueError("외부 백업에는 서버 노트북의 절대 경로를 입력하세요.")
        return value

    @field_validator("public_url")
    @classmethod
    def address(cls, value):
        if not value:
            return value
        parts = urlsplit(value)
        if (not value.isascii() or parts.scheme not in {"http", "https"} or not parts.hostname
                or parts.username or parts.password or parts.path not in {"", "/"}
                or parts.query or parts.fragment or any(c.isspace() or ord(c) < 33 or c == "\\" for c in value)
                or parts.port == 0):
            raise ValueError("공개 주소에는 http(s)://로 시작하는 서버 주소만 입력하세요.")
        return value.rstrip("/")


class EventInput(Model):
    name: Name
    description: Annotated[str, StringConstraints(max_length=500)] = ""
    icon: Icon = "trophy"
    sport: Sport | None = None
    hit_values: tuple[HitValue, HitValue, HitValue, HitValue] = (1, 2, 3, 4)
    color: Color = "#94a5ff"
    unit: Annotated[str, StringConstraints(max_length=16)] = "점"
    minimum: Score = Decimal("0")
    maximum: Score = Decimal("100")
    decimals: bool = False
    attempts: Annotated[int, Field(ge=1, le=10000)] = 3
    direction: Literal["high", "low"] = "high"
    aggregation: Literal["best", "latest", "sum", "mean"] = "best"
    ties: Literal["shared", "first"] = "shared"
    order: Annotated[int, Field(ge=0, le=99999)] = 0
    public: bool = True
    status: Literal["active", "paused", "closed"] = "active"
    points: Annotated[list[Annotated[int, Field(ge=0, le=100000)]], Field(max_length=100)] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_range(self):
        if self.minimum > self.maximum:
            raise ValueError("최솟값은 최댓값 이하여야 합니다.")
        if not self.decimals and any(x != x.to_integral_value() for x in (self.minimum, self.maximum)):
            raise ValueError("정수 종목의 점수 범위는 정수여야 합니다.")
        return self


class Event(EventInput):
    id: str = Field(default_factory=new_id)
    deleted: bool = False

    @property
    def archived(self):
        name = "".join(normalize("NFKC", self.name).split())
        return self.sport in {"baseball", "basketball"} or any(word in name for word in ("야구", "농구"))


class ParticipantInput(Model):
    model_config = ConfigDict(str_strip_whitespace=False)

    name: Annotated[str, StringConstraints(max_length=40, pattern=r"^[\p{L}\p{M} ]*$")] = ""
    number: Annotated[str, StringConstraints(max_length=20, pattern=r"^[0-9]*$")] = ""
    anonymous: bool = False
    student_id: Annotated[str, StringConstraints(max_length=20, pattern=r"^[0-9]*$")] = ""
    real_name: Annotated[str, StringConstraints(max_length=60, pattern=r"^[\p{L}\p{M} ]*$")] = ""

    @field_validator("name", "real_name")
    @classmethod
    def trim_spaces(cls, value):
        return value.strip(" ")

    @model_validator(mode="after")
    def require_nickname(self):
        if not self.anonymous and not self.name:
            raise ValueError("닉네임을 입력하거나 익명 등록을 선택하세요.")
        return self


class Participant(Model):
    # Historical nicknames and numbers remain readable.
    name: Name = Field(max_length=40)
    number: Annotated[str, StringConstraints(max_length=20)] = ""
    anonymous: bool = False
    student_id: str = ""
    real_name: str = ""
    id: str = Field(default_factory=new_id)
    deleted: bool = False

    def public_data(self):
        return self.model_dump(include={"id", "name", "number", "anonymous", "deleted"})


def plain_score(value):
    if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,4})?", str(value)):
        raise ValueError("점수는 숫자로 입력하세요. 소수점은 최대 4자리입니다.")
    return value


EnteredScore = Annotated[Score, BeforeValidator(plain_score)]


class RecordInput(Model):
    event_id: str
    participant_id: str | None = None
    participant: ParticipantInput | None = None
    score: EnteredScore
    request_id: UUID


class ResetInput(Model):
    confirm: Literal["초기화"]
    revision: Annotated[int, Field(ge=0)]


class RecordEdit(Model):
    score: EnteredScore
    version: Annotated[int, Field(ge=1)]


class Record(Model):
    id: str
    event_id: str
    participant_id: str
    score: Score
    actor: str
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)
    version: int = 1
    deleted: bool = False
    request_input: str = ""


class Login(Model):
    username: UserName
    password: Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]


class Credentials(Model):
    username: UserName
    password: Password


class UserEdit(Model):
    password: Password | None = None
    active: bool = True


class User(Model):
    id: str = Field(default_factory=new_id)
    username: UserName
    password_hash: str
    role: Role
    active: bool = True


class Audit(Model):
    at: datetime = Field(default_factory=now)
    actor: str
    action: str
    subject: str = ""
    before: dict | None = None
    after: dict | None = None


class MusicTrack(Model):
    id: str = Field(default_factory=new_id)
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    media_type: Literal["audio/mpeg", "audio/wav"]
    encoded: Annotated[str, StringConstraints(min_length=4, max_length=((MUSIC_LIMIT + 2) // 3) * 4)]

    @field_validator("encoded")
    @classmethod
    def check_encoding(cls, encoded):
        if len(base64.b64decode(encoded, validate=True)) > MUSIC_LIMIT:
            raise ValueError("음악 파일 크기 초과")
        return encoded


class State(Model):
    schema_version: Literal[1] = 1
    revision: Annotated[int, Field(ge=0)] = 0
    design: Design = Field(default_factory=Design)
    settings: Settings = Field(default_factory=Settings)
    events: list[Event] = Field(default_factory=list)
    participants: list[Participant] = Field(default_factory=list)
    records: list[Record] = Field(default_factory=list)
    users: list[User] = Field(default_factory=list)
    audit: list[Audit] = Field(default_factory=list)
    images: dict[Literal["logo", "background"], str] = Field(default_factory=dict)
    music: MusicTrack | None = None

    @field_validator("images")
    @classmethod
    def valid_images(cls, images):
        for encoded in images.values():
            if len(encoded) > 8 * 1024 * 1024:
                raise ValueError("이미지 크기 초과")
            data = base64.b64decode(encoded, validate=True)
            if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
                raise ValueError("잘못된 이미지 형식")
        return images

    @model_validator(mode="after")
    def check_references(self):
        def ids(items):
            result = {item.id for item in items}
            if len(result) != len(items):
                raise ValueError("중복된 데이터 ID")
            return result

        events = ids(self.events)
        participants = ids(self.participants)
        users = ids(self.users)
        ids(self.records)
        if any(r.event_id not in events or r.participant_id not in participants or r.actor not in users
               for r in self.records):
            raise ValueError("존재하지 않는 종목·참가자·계정을 참조하는 기록")
        if len({u.username.casefold() for u in self.users}) != len(self.users):
            raise ValueError("중복된 계정 이름")
        if self.users and not any(u.role == "admin" and u.active for u in self.users):
            raise ValueError("활성 관리자 계정이 필요합니다.")
        return self

