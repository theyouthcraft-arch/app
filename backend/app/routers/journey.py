"""Quick Screen (Phase 0), Missions, Check-ins, Done & Dusted, and Life-days Scorecard API."""

from __future__ import annotations

import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import MissionCheckin, MissionState, QuickScreenAnswer, User
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/journey", tags=["journey"])

CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"
ADHERENCE_FACTOR = 0.50
MAX_RECLAIMABLE_DAYS = 9125
RATING_NAME = {"E": "Excellent", "G": "Good", "N": "Needs action", "L": "Logged"}
RATING_IDX = {"Excellent": 0, "Good": 1, "Needs action": 2, "Logged": 3}


def _is_positive(period: str, rating: str) -> bool:
    """Matches original yc Mission_ph0.html: Good counts for D/W/M only."""
    return rating == "Excellent" or (rating == "Good" and period in ("D", "W", "M"))


@lru_cache(maxsize=1)
def _load_quick_screen() -> dict[str, Any]:
    return json.loads((CATALOG_DIR / "quick_screen.json").read_text())


@lru_cache(maxsize=1)
def _load_missions() -> dict[str, Any]:
    return json.loads((CATALOG_DIR / "missions.json").read_text())


def _period_key(period: str, d: date) -> str:
    if period == "D":
        return d.isoformat()
    if period == "W":
        iso = d.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if period == "M":
        return f"{d.year}-{d.month:02d}"
    if period == "Q":
        return f"{d.year}-Q{(d.month - 1) // 3 + 1}"
    return "E"


def _week_sum(checkins_for_action: dict[str, Any], today: date) -> float:
    monday = today - timedelta(days=today.weekday())
    total = 0.0
    for i in range(7):
        v = checkins_for_action.get(_period_key("D", monday + timedelta(days=i)))
        if isinstance(v, (int, float)):
            total += float(v)
    return total


def _rate_action(row: dict[str, Any], value: Any, checkins_for_action: dict[str, Any], today: date) -> str:
    if value is None:
        return "Logged"
    if row.get("o") and row.get("rt"):
        idx = int(value)
        if 0 <= idx < len(row["rt"]):
            return RATING_NAME.get(row["rt"][idx], "Logged")
        return "Logged"
    n = row.get("n")
    if not n:
        return "Logged"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "Logged"
    op, target = n[0], float(n[1])
    if op == "ws":
        return "Excellent" if _week_sum(checkins_for_action, today) >= target else "Logged"
    if op == "<":
        return "Excellent" if num < target else ("Good" if num <= target * 1.1 else "Needs action")
    return "Excellent" if num >= target else ("Good" if num >= target * 0.9 else "Needs action")


def _positive_progress(row: dict[str, Any], checkins_ratings: dict[str, str], today: date) -> tuple[int, int]:
    """Return (positive_count_in_window, required_count)."""
    rq = row.get("rq")
    wn = row.get("wn")
    if not rq or not wn:
        return 0, 0
    period = row["P"]
    pos = 0
    for i in range(int(wn)):
        if period == "D":
            d = today - timedelta(days=i)
        elif period == "W":
            d = today - timedelta(weeks=i)
        elif period == "M":
            y, m = today.year, today.month - i
            while m <= 0:
                m += 12
                y -= 1
            d = date(y, m, 1)
        elif period == "Q":
            q = (today.month - 1) // 3 - i
            y = today.year
            while q < 0:
                q += 4
                y -= 1
            d = date(y, q * 3 + 1, 1)
        else:
            d = today
        r = checkins_ratings.get(_period_key(period, d))
        if r and _is_positive(period, r):
            pos += 1
    return pos, int(rq)


def _claim_days(row: dict[str, Any], qs_map: dict[str, Any]) -> float:
    q = qs_map.get(row["q"])
    if not q:
        return 0.0
    return round(float(q["d"]) * ADHERENCE_FACTOR * float(row.get("w", 0)) / 100.0, 1)


def _build_scorecard(db: Session, user_id: str) -> dict[str, Any]:
    qs_data = _load_quick_screen()
    ms_data = _load_missions()
    qs_by_id = {q["id"]: q for q in qs_data["qs"]}
    answers = {
        a.question_id: a
        for a in db.scalars(select(QuickScreenAnswer).where(QuickScreenAnswer.user_id == user_id)).all()
    }
    potential_loss = 0.0
    reclaimable_total = 0.0
    committed_reclaimable = 0.0
    answered_count = 0
    committed_count = 0
    for q in qs_data["qs"]:
        ans = answers.get(q["id"])
        if ans and ans.option_index is not None and 0 <= ans.option_index < len(q["l"]):
            answered_count += 1
            potential_loss += float(q["l"][ans.option_index])
            rc = float(q["r"][ans.option_index]) * ADHERENCE_FACTOR
            reclaimable_total += rc
            if ans.committed and rc > 0:
                committed_count += 1
                committed_reclaimable += rc
        elif ans and ans.committed:
            committed_count += 1

    reclaimable_total = min(reclaimable_total, MAX_RECLAIMABLE_DAYS)
    committed_reclaimable = min(committed_reclaimable, MAX_RECLAIMABLE_DAYS)

    states = {
        s.action_id: s
        for s in db.scalars(select(MissionState).where(MissionState.user_id == user_id)).all()
    }
    claimed_rows = [s for s in states.values() if s.state == "claimed"]
    claimed_days = min(sum(float(s.claimed_days) for s in claimed_rows), MAX_RECLAIMABLE_DAYS)
    done_count = len(claimed_rows)
    skipped_count = sum(1 for s in states.values() if s.state == "skipped")
    last_claimed_date = max((s.updated_at.date().isoformat() for s in claimed_rows), default=None)

    checkins = db.scalars(select(MissionCheckin).where(MissionCheckin.user_id == user_id)).all()
    total_checkins = len(checkins)
    positive_checkins = sum(1 for c in checkins if c.rating in ("Excellent", "Good"))

    committed_qids = {qid for qid, a in answers.items() if a.committed}
    scope_rows = [r for r in ms_data["rows"] if (not committed_qids or r["q"] in committed_qids)]
    pend = 0.0
    for r in scope_rows:
        st = states.get(r["i"])
        if st and st.state in ("claimed", "skipped"):
            continue
        if r.get("w", 0):
            pend += _claim_days(r, ms_data["qs"])
    still_to_claim = max(0.0, min(pend, MAX_RECLAIMABLE_DAYS - claimed_days))
    life_years_gained = claimed_days / 365.25

    if done_count == 0:
        msg = "Your Life-years start here. Finish your first action in Done & Dusted to see this number grow."
    elif claimed_days < 100:
        msg = "A great start. Every claimed action is a habit that has stuck."
    elif life_years_gained < 1:
        msg = "Building momentum. Keep going, one habit at a time."
    else:
        msg = "You have gained more than a Life-year in this model. That is a lot of habits that stuck."

    active_count = sum(1 for r in scope_rows if r["i"] not in states)
    return {
        "answered_questions": answered_count,
        "total_questions": len(qs_data["qs"]),
        "committed_questions": committed_count,
        "potential_loss_days": round(potential_loss, 1),
        "reclaimable_days": round(reclaimable_total, 1),
        "reclaimable_years": round(reclaimable_total / 365.25, 2),
        "committed_reclaimable_days": round(committed_reclaimable, 1),
        "still_to_claim_days": round(still_to_claim, 1),
        "claimed_days": round(claimed_days, 1),
        "cap_days": MAX_RECLAIMABLE_DAYS,
        "progress_pct": round(min(100.0, (claimed_days / MAX_RECLAIMABLE_DAYS) * 100.0), 2),
        "life_years_gained": round(life_years_gained, 2),
        "last_claimed_date": last_claimed_date,
        "scorecard_message": msg,
        "active_missions": active_count,
        "done_count": done_count,
        "skipped_count": skipped_count,
        "total_checkins": total_checkins,
        "positive_checkins": positive_checkins,
        "qs_answered_ids": [qid for qid, a in answers.items() if a.option_index is not None and qid in qs_by_id],
    }


class QuickScreenAnswerIn(BaseModel):
    question_id: str
    option_index: int | None = Field(default=None, ge=0, le=3)
    committed: bool | None = None


class CheckinIn(BaseModel):
    action_id: str
    value: int | float | str


class MissionStateIn(BaseModel):
    state: str = Field(pattern="^(active|claimed|skipped)$")


@router.get("/quick-screen")
def get_quick_screen(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    data = _load_quick_screen()
    answers = {
        a.question_id: {"option_index": a.option_index, "committed": a.committed}
        for a in db.scalars(select(QuickScreenAnswer).where(QuickScreenAnswer.user_id == user.id)).all()
    }
    return {
        "categories": data["cats"],
        "questions": data["qs"],
        "answers": answers,
        "scorecard": _build_scorecard(db, user.id),
    }


@router.post("/quick-screen/answer")
def save_quick_screen_answer(
    body: QuickScreenAnswerIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    data = _load_quick_screen()
    if body.question_id not in {q["id"] for q in data["qs"]}:
        raise HTTPException(status_code=404, detail="Unknown question_id")
    rec = db.scalar(
        select(QuickScreenAnswer).where(
            QuickScreenAnswer.user_id == user.id,
            QuickScreenAnswer.question_id == body.question_id,
        )
    )
    if not rec:
        rec = QuickScreenAnswer(user_id=user.id, question_id=body.question_id)
        db.add(rec)
    if body.option_index is not None:
        rec.option_index = body.option_index
    if body.committed is not None:
        rec.committed = body.committed
    db.commit()
    return {"ok": True, "scorecard": _build_scorecard(db, user.id)}


@router.get("/missions")
def get_missions(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ms = _load_missions()
    today = date.today()
    answers = {
        a.question_id: a
        for a in db.scalars(select(QuickScreenAnswer).where(QuickScreenAnswer.user_id == user.id)).all()
    }
    committed_qids = {qid for qid, a in answers.items() if a.committed}
    states = {
        s.action_id: s
        for s in db.scalars(select(MissionState).where(MissionState.user_id == user.id)).all()
    }
    checkins = db.scalars(select(MissionCheckin).where(MissionCheckin.user_id == user.id)).all()
    values_map: dict[str, dict[str, Any]] = {}
    ratings_map: dict[str, dict[str, str]] = {}
    for c in checkins:
        values_map.setdefault(c.action_id, {})[c.period_key] = c.value_json
        ratings_map.setdefault(c.action_id, {})[c.period_key] = c.rating

    msgs: list[str] = ms["msgs"]
    items = []
    for r in ms["rows"]:
        aid = r["i"]
        pk = _period_key(r["P"], today)
        cur_val = values_map.get(aid, {}).get(pk)
        cur_rating = ratings_map.get(aid, {}).get(pk)
        fb = None
        if cur_rating is not None:
            mi = RATING_IDX.get(cur_rating, 3)
            msg_idx = r["m"][mi] if mi < len(r["m"]) else None
            if msg_idx is not None and 0 <= msg_idx < len(msgs):
                fb = msgs[msg_idx]
        pos, req = _positive_progress(r, ratings_map.get(aid, {}), today)
        st = states.get(aid)
        cd = _claim_days(r, ms["qs"])
        qinfo = ms["qs"].get(r["q"], {})
        items.append(
            {
                "id": aid,
                "question_id": r["q"],
                "question_text": qinfo.get("q", ""),
                "category": r["c"],
                "subcategory": r["s"],
                "action": r["a"],
                "prompt": r["t"],
                "period": r["P"],
                "input_type": r["ty"],
                "options": r.get("o"),
                "unit": r.get("u"),
                "weight_pct": r["w"],
                "claim_days": cd,
                "in_my_missions": r["q"] in committed_qids,
                "period_key": pk,
                "current_value": cur_val,
                "current_rating": cur_rating,
                "feedback": fb,
                "progress_pos": pos,
                "progress_req": req,
                "ready_to_claim": bool(req and pos >= req),
                "state": st.state if st else "active",
                "claimed_days": float(st.claimed_days) if st else 0.0,
            }
        )

    return {
        "categories": ms["cats"],
        "periods": ms["pers"],
        "has_committed": len(committed_qids) > 0,
        "items": items,
        "scorecard": _build_scorecard(db, user.id),
    }


@router.post("/missions/checkin")
def log_checkin(
    body: CheckinIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ms = _load_missions()
    row = next((r for r in ms["rows"] if r["i"] == body.action_id), None)
    if not row:
        raise HTTPException(status_code=404, detail="Unknown action_id")
    today = date.today()
    pk = _period_key(row["P"], today)

    existing_vals = {
        c.period_key: c.value_json
        for c in db.scalars(
            select(MissionCheckin).where(
                MissionCheckin.user_id == user.id,
                MissionCheckin.action_id == body.action_id,
            )
        ).all()
    }
    existing_vals[pk] = body.value
    rating = _rate_action(row, body.value, existing_vals, today)

    rec = db.scalar(
        select(MissionCheckin).where(
            MissionCheckin.user_id == user.id,
            MissionCheckin.action_id == body.action_id,
            MissionCheckin.period_key == pk,
        )
    )
    if not rec:
        rec = MissionCheckin(user_id=user.id, action_id=body.action_id, period_key=pk, value_json=body.value, rating=rating)
        db.add(rec)
    else:
        rec.value_json = body.value
        rec.rating = rating
    db.commit()
    return {"ok": True, "period_key": pk, "rating": rating, "scorecard": _build_scorecard(db, user.id)}


@router.post("/missions/{action_id}/state")
def set_mission_state(
    action_id: str,
    body: MissionStateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    ms = _load_missions()
    row = next((r for r in ms["rows"] if r["i"] == action_id), None)
    if not row:
        raise HTTPException(status_code=404, detail="Unknown action_id")
    rec = db.scalar(
        select(MissionState).where(MissionState.user_id == user.id, MissionState.action_id == action_id)
    )
    if body.state == "active":
        if rec:
            db.delete(rec)
    else:
        cd = _claim_days(row, ms["qs"]) if body.state == "claimed" else 0.0
        if not rec:
            rec = MissionState(user_id=user.id, action_id=action_id, state=body.state, claimed_days=str(cd))
            db.add(rec)
        else:
            rec.state = body.state
            rec.claimed_days = str(cd)
    db.commit()
    return {"ok": True, "state": body.state, "scorecard": _build_scorecard(db, user.id)}


@router.get("/scorecard")
def get_scorecard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return _build_scorecard(db, user.id)
