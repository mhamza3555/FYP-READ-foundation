"""Learning gain by assessment, participant region and verified training delivery."""

from collections import defaultdict
from statistics import fmean

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from database import models as m
from database.database import engine
from import_data import PRE, POST, MAX
from services.auth_service import require_user
from services.neon_analytics import load_read_foundation


router = APIRouter()
MIN_GROUP = 3
MIN_SESSIONS = 3
CONSISTENCY = 0.75


def linked_assessments(conn):
    # A co-taught session contributes once to the overall result and once
    # to each trainer's own history. Feedback rows never multiply scores.
    e, a, s = m.enrollments, m.assessments, m.sessions
    st, t = m.session_trainers, m.trainers
    query = (
        select(e.c.participant_id, e.c.session_id, a.c.source_batch_id,
               a.c.pre_score, a.c.post_score, a.c.max_score, s.c.start_date,
               m.subjects.c.subject_name, m.districts.c.district_name,
               t.c.trainer_id, t.c.trainer_name)
        .select_from(e.join(a).join(s).join(m.subjects).join(m.districts)
                     .join(st, st.c.session_id == s.c.session_id)
                     .join(t, t.c.trainer_id == st.c.trainer_id))
        .where(a.c.pre_score.is_not(None), a.c.post_score.is_not(None), a.c.max_score > 0)
        .order_by(e.c.session_id, t.c.trainer_id)
    )
    links = {}
    for row in conn.execute(query):
        key = (row.source_batch_id, row.participant_id, row.session_id)
        if key not in links:
            links[key] = {
                "session": row.session_id, "topic": row.subject_name,
                "location": row.district_name, "date": row.start_date,
                "trainers": {}, "pre": float(row.pre_score),
                "post": float(row.post_score), "max": float(row.max_score),
            }
        links[key]["trainers"][row.trainer_id] = row.trainer_name
    return links


def summary(rows):
    return {
        "count": len(rows),
        "pre": round(fmean(r["pre"] * 100 / r["max"] for r in rows), 2),
        "post": round(fmean(r["post"] * 100 / r["max"] for r in rows), 2),
        "gain": round(fmean(r["gain"] for r in rows), 2),
        "improved": sum(r["points"] > 0 for r in rows),
        "unchanged": sum(r["points"] == 0 for r in rows),
        "decreased": sum(r["points"] < 0 for r in rows),
    }


def pattern(results):
    if len(results) < MIN_SESSIONS:
        return "Limited history"
    if results.count("Above") / len(results) >= CONSISTENCY:
        return "Consistently above"
    if results.count("Below") / len(results) >= CONSISTENCY:
        return "Consistently below"
    return "Mixed or typical"


def build_report(records, links, include_individuals):
    regions = defaultdict(list)
    sessions = defaultdict(list)
    session_info = {}
    assessments = []
    linked = []
    for item in records:
        ref = item.get("verified_link")
        verified = None
        if isinstance(ref, dict):
            verified = links.get((item["_batch"], ref["participant_id"], ref["session_id"]))
        pre, post, maximum = item[PRE], item[POST], item[MAX]
        if verified:
            pre, post, maximum = verified["pre"], verified["post"], verified["max"]
        points = round(post - pre, 8)
        row = {
            "reference": item["_reference"], "district": item["District"],
            "region": item.get("Province/State") or "Unspecified",
            "pre": pre, "post": post, "max": maximum,
            "points": points, "gain": 100 * points / maximum,
            "session": verified["session"] if verified else None,
        }
        if verified:
            row["participant"] = ref["participant_id"]
            sessions[row["session"]].append(row)
            session_info[row["session"]] = verified
            linked.append(row)
        assessments.append(row)
        regions[row["region"]].append(row)

    benchmark = summary(linked)["gain"] if linked else None
    session_rows = []
    histories = defaultdict(list)
    for key, rows in sessions.items():
        info = session_info[key]
        stats = summary(rows)
        result = "At average"
        if len(rows) < MIN_GROUP:
            result = "Small group"
        elif stats["gain"] != benchmark:
            result = "Above" if stats["gain"] > benchmark else "Below"
        session_rows.append({
            "name": key, "topic": info["topic"], "district": info["location"],
            "date": info["date"], "trainers": list(info["trainers"].values()),
            "result": result, **stats,
        })
        for trainer_id, name in info["trainers"].items():
            histories[(trainer_id, name)].append((rows, result))

    trainers = []
    for (trainer_id, name), history in histories.items():
        rows = [r for group, _ in history for r in group]
        results = [label for _, label in history if label != "Small group"]
        trainers.append({
            "name": name, "id": trainer_id, "sessions": len(history),
            "eligible": len(results), "result": pattern(results), **summary(rows),
        })

    def ranked(groups):
        return sorted(groups, key=lambda group: (-group["gain"], group["name"]))

    report = {
        "overall": summary(assessments),
        "regions": ranked([{"name": name, **summary(rows)} for name, rows in regions.items()]),
        "benchmark": benchmark, "linked": len(linked),
        "sessions": ranked(session_rows), "trainers": ranked(trainers),
        "rules": {"min_group": MIN_GROUP, "min_sessions": MIN_SESSIONS,
                  "consistency_pct": round(CONSISTENCY * 100)},
    }
    if include_individuals:
        report["assessments"] = [
            {**row, "gain": round(row["gain"], 2)} for row in assessments
        ]
    return report


from services.ajk import source, version
from functools import lru_cache
from fastapi.responses import JSONResponse


@lru_cache(maxsize=2)
def serialized_report(admin, revision):
    report = build_report(*source(), admin)
    from services.display_ids import display_ids
    ids = display_ids()
    for trainer in report["trainers"]:
        trainer["display_id"] = ids["TR"][trainer["id"]]
    for assessment in report.get("assessments", []):
        assessment["display_id"] = ids["WS"].get(assessment.get("session"))
    for session in report["sessions"]:
        session["display_id"] = ids["WS"][session["name"]]
        session["date"] = session["date"].isoformat()
    return JSONResponse(report).body


@router.get("/api/read-foundation/learning-gain/report")
def learning_gain_report(user: dict = Depends(require_user)):
    return Response(serialized_report(user["role"] == "admin", version()),media_type="application/json",
                    headers={"Cache-Control":"no-store"})
