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


from fastapi import HTTPException, Query
from sqlalchemy import text
from services.ajk import versioned
from services.display_ids import display_ids


def combined(groups):
    n = sum(g.n for g in groups)
    return dict(count=n, pre=round(sum(g.pre for g in groups)/n,2),
                post=round(sum(g.post for g in groups)/n,2),
                gain=round(sum(g.gain for g in groups)/n,2),
                improved=sum(g.up for g in groups), decreased=sum(g.down for g in groups),
                unchanged=sum(g.same for g in groups))


@versioned
def grouped_report():
    from services.dashboard import report_for
    with engine.connect() as conn:
        groups = conn.exec_driver_sql("""
            select sid, district,subject,day,count(*) n,sum(pre) pre,sum(post) post,
                   sum(post-pre) gain,count(*) filter(where post>pre) up,
                   count(*) filter(where post<pre) down,count(*) filter(where post=pre) same
            from ajk.visits group by sid,district,subject,day""").all()
        roster = defaultdict(set)
        for sid, tid in conn.exec_driver_sql("""
            select distinct v.sid,f.trainer from ajk.visits v join ajk.feedback f on f.visit=v.id"""):
            roster[sid].add(tid)
    if not groups:
        raise HTTPException(503, "No assessment records")
    info = report_for("", "", "", None, None)
    locations = {r["district"]: r["region"] for r in info["rows"]}
    ids = display_ids()
    overall = combined(groups)
    sessions, trainers = [], []
    regions, histories = defaultdict(list), defaultdict(list)
    for g in groups:
        regions[locations[g.district]].append(g)
        stats = combined([g])
        label = "Small group" if g.n < MIN_GROUP else "At average"
        if g.n >= MIN_GROUP and stats["gain"] != overall["gain"]:
            label = "Above" if stats["gain"] > overall["gain"] else "Below"
        people = sorted(roster[g.sid])
        sessions.append(dict(name=g.sid, display_id=ids["WS"][g.sid], topic=g.subject,
                             district=g.district,date=g.day.isoformat(),result=label,
                             trainers=[info["trainers"][t] for t in people], **stats))
        for t in people:
            histories[t].append((g,label))
    for tid, history in histories.items():
        results = [v for _,v in history if v != "Small group"]
        trainers.append(dict(id=tid,display_id=ids["TR"][tid],name=info["trainers"][tid],
                             sessions=len(history),eligible=len(results),result=pattern(results),
                             **combined([g for g,_ in history])))
    def ranked(rows):
        return sorted(rows,key=lambda r:(-r["gain"], r["name"]))
    return dict(overall=overall,benchmark=overall["gain"],linked=overall["count"],
                regions=ranked([dict(name=k,**combined(v)) for k,v in regions.items()]),
                sessions=ranked(sessions),trainers=ranked(trainers),
                rules=dict(min_group=MIN_GROUP,min_sessions=MIN_SESSIONS,
                           consistency_pct=round(CONSISTENCY*100)))


@router.get("/api/read-foundation/learning-gain/report")
def learning_gain_report(user: dict = Depends(require_user)):
    from fastapi.responses import JSONResponse
    return JSONResponse(dict(grouped_report(),can_view_participants=user["role"]=="admin"),
                        headers={"Cache-Control":"no-store"})


@router.get("/api/read-foundation/learning-gain/participants")
def participants(response: Response, page: int = Query(0, ge=0), search: str = Query("",max_length=100),
                 status: str = "", user: dict = Depends(require_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator required")
    response.headers["Cache-Control"] = "no-store"
    filters = {"Improved":"post>pre","Decreased":"post<pre","Unchanged":"post=pre","":"true"}
    if status not in filters:
        raise HTTPException(422, "Invalid outcome")
    from services.dashboard import directory
    from services.ajk import version
    locations = directory(version())[1]
    needle = search.strip().lower()
    params = dict(offset=page*10,needle=needle,
                  districts=[k for k,v in locations.items() if needle in v.lower()])
    clause = filters[status]
    if needle:
        clause += """ and (district=any(:districts) or strpos(lower(district),:needle)>0
          or strpos(lower(participant),:needle)>0 or strpos(lower(id),:needle)>0
          or strpos(lower(sid),:needle)>0 or sid=any(:sessions))"""
        params["sessions"] = [k for k,v in display_ids()["WS"].items() if needle in v.lower()]
    with engine.connect() as conn:
        total = conn.execute(text("select count(*) from ajk.visits where "+clause), params).scalar_one()
        rows = conn.execute(text("select id,participant,district,sid,pre,post from ajk.visits where "
                                 +clause+" order by id limit 10 offset :offset"), params).all()
    ids = display_ids()["WS"]
    return dict(total=total,rows=[dict(reference=r.id,participant=r.participant,district=r.district,
                session=r.sid,display_id=ids[r.sid],pre=r.pre,post=r.post,max=100,
                points=round(r.post-r.pre,8),gain=round(r.post-r.pre,2)) for r in rows])
