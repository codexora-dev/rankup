from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from .models import now


def decimal_text(value):
    raw = format(value, "f")
    return raw.rstrip("0").rstrip(".") if "." in raw else raw


def standings(state, event):
    records = defaultdict(list)
    for record in state.records:
        if not record.deleted and record.event_id == event.id:
            records[record.participant_id].append(record)

    entries = []
    for player in state.participants:
        attempts = records.get(player.id)
        if player.deleted or not attempts:
            continue
        attempts.sort(key=lambda r: (r.created_at, r.id))
        best = (max if event.direction == "high" else min)(r.score for r in attempts)
        achieved = attempts[-1].created_at
        score = attempts[-1].score
        if event.aggregation == "best":
            score = best
            achieved = next(r.created_at for r in attempts if r.score == best)
        elif event.aggregation in {"sum", "mean"}:
            score = sum((r.score for r in attempts), Decimal(0))
            if event.aggregation == "mean":
                score /= len(attempts)
        entries.append((score, achieved, player, best, attempts))

    entries.sort(key=lambda item: (
        -item[0] if event.direction == "high" else item[0], item[1], item[2].id,
    ))
    rows = []
    recent_after = now() - timedelta(seconds=60)
    for i, (value, achieved, player, best, attempts) in enumerate(entries):
        rank = i + 1
        if i and event.ties == "shared" and entries[i - 1][0] == value:
            rank = rows[-1]["rank"]
        rows.append({
            "id": player.id, "name": player.name, "number": player.number,
            "score": decimal_text(value.quantize(Decimal("0.0001"))),
            "best": decimal_text(best), "rank": rank, "attempts": len(attempts),
            "recent": any(r.updated_at > recent_after for r in attempts),
        })
    return rows


def public_board(state):
    events = sorted(
        (e for e in state.events if not e.deleted and e.public and not e.archived), key=lambda e: (e.order, e.name),
    )
    boards = []
    totals = defaultdict(int)
    people = {}
    all_players = set()
    for event in events:
        rows = standings(state, event)
        best = (max if event.direction == "high" else min)(
            (Decimal(row["best"]) for row in rows), default=None,
        )
        boards.append({
            **event.model_dump(mode="json"), "rows": rows,
            "best": None if best is None else decimal_text(best),
        })
        for row in rows:
            all_players.add(row["id"])
            if row["rank"] <= len(event.points):
                people[row["id"]] = row
                totals[row["id"]] += event.points[row["rank"] - 1]
    if state.settings.overall and any(event.points for event in events):
        rows = []
        previous = None
        for i, (player, score) in enumerate(sorted(totals.items(), key=lambda x: (-x[1], people[x[0]]["name"], x[0]))):
            rank = rows[-1]["rank"] if i and previous == score else i + 1
            rows.append({
                **{key: people[player][key] for key in ("id", "name", "number")},
                "rank": rank, "score": str(score), "best": None, "recent": False,
            })
            previous = score
        boards.append({
            "id": "overall", "name": "종합 랭킹", "description": "종목별 순위 배점 합계", "icon": "medal",
            "unit": "점", "status": "active", "rows": rows, "best": None, "color": state.design.accent,
        })
    return {
        "design": state.design.model_dump(), "images": list(state.images), "revision": state.revision,
        "settings": {"rotation": state.settings.rotation, "auto_rotate": state.settings.auto_rotate},
        "events": boards, "participants": len(all_players),
    }

