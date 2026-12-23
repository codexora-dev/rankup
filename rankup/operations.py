from fastapi import HTTPException

from .models import Audit, Event, Participant, Record, now


def json_data(model):
    return model.model_dump(mode="json") if model is not None else None


def note(state, user, action, subject="", before=None, after=None):
    state.audit.append(Audit(
        actor=user.username, action=action, subject=subject,
        before=json_data(before), after=json_data(after),
    ))


def find(items, identifier, include_deleted=False):
    result = next((item for item in items if item.id == identifier and
                   (include_deleted or not getattr(item, "deleted", False))), None)
    if result is None:
        raise HTTPException(404, "항목을 찾을 수 없습니다.")
    return result


def check_participant(state, data, excluding=None):
    for item in state.participants:
        if item.deleted or item.id == excluding:
            continue
        if item.name.casefold() == data.name.casefold() or (
            data.number and item.number.casefold() == data.number.casefold()
        ):
            raise HTTPException(409, "이미 등록된 닉네임 또는 참가 번호입니다.")


def add_participant(state, user, data):
    check_participant(state, data)
    player = Participant(**data.model_dump())
    state.participants.append(player)
    note(state, user, "participant.add", player.id, after=player)
    return player


def save_event(state, user, data, identifier=None):
    if any(e.name.casefold() == data.name.casefold() and e.id != identifier and not e.deleted for e in state.events):
        raise HTTPException(409, "같은 이름의 종목이 있습니다.")
    if identifier:
        old = find(state.events, identifier)
        event = Event(**data.model_dump(), id=identifier)
        state.events[state.events.index(old)] = event
        note(state, user, "event.edit", identifier, old, event)
    else:
        event = Event(**data.model_dump())
        state.events.append(event)
        note(state, user, "event.add", event.id, after=event)
    return event


def validate_score(event, score):
    if not event.minimum <= score <= event.maximum:
        raise HTTPException(422, f"{event.minimum}~{event.maximum} 범위의 점수를 입력하세요.")
    if not event.decimals and score != score.to_integral_value():
        raise HTTPException(422, "이 종목은 정수만 입력할 수 있습니다.")


def new_record(state, user, data):
    identifier = data.request_id.hex
    original = next((r for r in state.records if r.id == identifier), None)
    raw = data.model_dump_json(exclude={"request_id"})
    if original:
        if original.actor != user.id or original.request_input != raw:
            raise HTTPException(409, "이미 사용된 저장 요청입니다.")
        return original
    event = find(state.events, data.event_id)
    if event.status != "active" or event.archived:
        raise HTTPException(409, "진행 중인 종목만 새 기록을 입력할 수 있습니다.")
    validate_score(event, data.score)
    if bool(data.participant_id) == bool(data.participant):
        raise HTTPException(422, "참가자를 선택하거나 새로 등록하세요.")
    player = (find(state.participants, data.participant_id) if data.participant_id
              else add_participant(state, user, data.participant))
    attempts = sum(not r.deleted and r.event_id == event.id and r.participant_id == player.id for r in state.records)
    if attempts >= event.attempts:
        raise HTTPException(409, "최대 도전 횟수에 도달했습니다.")
    record = Record(id=identifier, event_id=event.id, participant_id=player.id,
                    score=data.score, actor=user.id, request_input=raw)
    state.records.append(record)
    note(state, user, "record.add", record.id, after=record)
    return record


def update_record(state, user, identifier, data=None, *, undo=False, version=None):
    record = find(state.records, identifier)
    if user.role != "admin" and record.actor != user.id:
        raise HTTPException(403, "본인이 입력한 기록만 변경할 수 있습니다.")
    if undo:
        last = next((r for r in reversed(state.records) if r.actor == user.id and not r.deleted), None)
        if not last or record.id != last.id or record.version != 1:
            raise HTTPException(409, "수정 이력이 없는 본인의 가장 최근 입력만 취소할 수 있습니다.")
    elif (data.version if data else version) != record.version:
        raise HTTPException(409, "기록이 변경됐습니다. 새로고침하고 다시 시도하세요.")
    elif user.role != "admin" and not data:
        raise HTTPException(403, "기록 삭제는 관리자에게 요청하세요.")
    before = record.model_copy()
    if data:
        event = find(state.events, record.event_id)
        if user.role != "admin" and (event.status != "active" or event.archived or
                                     find(state.participants, record.participant_id, True).deleted):
            raise HTTPException(409, "진행 중인 종목의 활성 참가 기록만 수정할 수 있습니다.")
        validate_score(event, data.score)
        record.score = data.score
    else:
        record.deleted = True
    record.version += 1
    record.updated_at = now()
    note(state, user, "record.edit" if data else "record.undo" if undo else "record.delete",
         record.id, before, record)
    return record

