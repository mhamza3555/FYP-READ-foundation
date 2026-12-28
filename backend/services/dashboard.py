"""Authenticated, aggregate-only training dashboard."""
from collections import Counter, defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from database.database import engine
from import_data import MAX, POST, PRE
from services.auth_service import require_user
from services.learning_gain import summary
from functools import lru_cache
from sqlalchemy import text
from services.ajk import version
from services.display_ids import display_ids

router = APIRouter()


def metrics(rows):
    statuses = ("present", "late", "absent", "leave")
    days = [Counter(row["attendance"][day] for row in rows if len(row["attendance"]) > day) for day in range(max(len(row["attendance"]) for row in rows))]
    total = sum(days, Counter())
    return {
        **summary(rows),
        "linked": sum(row["linked"] for row in rows),
        "attendance": round(total["present"] * 100 / sum(total.values()), 2),
        "days": [{status: day[status] for status in statuses} for day in days],
        **{status: total[status] for status in statuses},
    }


def dashboard(records, links, region="", district="", trainer="", start=None, end=None):
    if start and end and start > end:
        raise HTTPException(422, "Start date must precede end date.")
    regions, districts, trainers = set(), set(), {}
    groups = defaultdict(list)
    selected = []
    for record in records:
        area = record.get("Province/State") or "Unspecified"
        name = record["District"]
        regions.add(area)
        ref = record.get("verified_link")
        link = None
        if isinstance(ref, dict):
            link = links.get((record["_batch"], ref["participant_id"], ref["session_id"]))
        if link:
            trainers.update({str(key): value for key, value in link["trainers"].items()})
        if region and region != area:
            continue
        districts.add(name)
        if district and district != name:
            continue
        if trainer and (not link or trainer not in map(str, link["trainers"])):
            continue
        when = link and link["date"]
        if (start and (not when or when < start)) or (end and (not when or when > end)):
            continue
        pre, post, maximum = ((link["pre"], link["post"], link["max"]) if link
                              else (record[PRE], record[POST], record[MAX]))
        points = round(post - pre, 8)
        row = {
            "pre": pre, "post": post, "max": maximum, "points": points,
            "gain": points * 100 / maximum, "linked": bool(link),
            "attendance": ["present" if x=="P" else "absent" for x in record["marks"]] if "marks" in record else [str(record.get(f"Day {day} Attendance", "")).strip().lower()
                           for day in range(1, 4)],
        }
        groups[(area, name)].append(row)
        selected.append(row)
    return {
        "regions": sorted(regions), "districts": sorted(districts), "trainers": trainers,
        "overall": metrics(selected) if selected else None,
        "rows": [{"region": area, "district": name, **metrics(rows)}
                 for (area, name), rows in sorted(groups.items())],
    }


def aggregate(groups):
    count = sum(g.n for g in groups)
    if not count:
        return None
    days = [dict(present=0, absent=0, late=0, leave=0)
            for _ in range(max(len(g.attendance) for g in groups))]
    for g in groups:
        for day, mark in zip(days, g.attendance):
            day["present" if mark == "P" else "absent"] += g.n
    present = sum(day["present"] for day in days)
    absent = sum(day["absent"] for day in days)
    def mean(field):
        return round(float(sum(getattr(g, field) for g in groups)) / count, 2)
    return dict(count=count, linked=count, pre=mean("pre"), post=mean("post"),
                gain=mean("gain"), improved=sum(g.improved for g in groups),
                decreased=sum(g.decreased for g in groups),
                unchanged=sum(g.unchanged for g in groups), days=days,
                attendance=round(100 * present / (present + absent), 2),
                present=present, absent=absent, late=0, leave=0)


@lru_cache(maxsize=3)
def directory(revision):
    with engine.connect() as conn:
        trainers = dict(conn.exec_driver_sql("select id,name from ajk.trainers").all())
        districts = conn.exec_driver_sql("""
            select district,min(region) from ajk.trainers
            group by district having count(distinct region)=1""").all()
        regions = dict(districts)
        fallback = "AJK" if set(regions.values()) == {"AJK"} else "Unknown"
        has_region = conn.exec_driver_sql("""
            select 1 from information_schema.columns where table_schema='ajk'
            and table_name='visits' and column_name='region'""").scalar()
        query = ("select district,min(region) from ajk.visits group by district" if has_region
                 else "select distinct district,null from ajk.visits")
        regions = {name: area or regions.get(name, fallback)
                   for name, area in conn.exec_driver_sql(query)}
    return trainers, regions, display_ids()["TR"]


@lru_cache(maxsize=64)
def grouped_visits(revision, trainer, start, end):
    # A visit counts once even if several trainers taught the workshop.
    clauses, params = [], {}
    if trainer:
        clauses.append("exists (select 1 from ajk.feedback f where f.visit=v.id and f.trainer=:trainer)")
        params["trainer"] = trainer
    if start:
        clauses.append("v.day >= :start")
        params["start"] = start
    if end:
        clauses.append("v.day <= :end")
        params["end"] = end
    where = " where " + " and ".join(clauses) if clauses else ""
    with engine.connect() as conn:
        return conn.execute(text("""
            select district,attendance,count(*) n,sum(pre) pre,sum(post) post,
                   sum(post-pre) gain,count(*) filter(where post>pre) improved,
                   count(*) filter(where post<pre) decreased,
                   count(*) filter(where post=pre) unchanged
            from ajk.visits v""" + where + " group by district,attendance"), params).all()


def report_for(region, district, trainer, start, end):
    if start and end and start > end:
        raise HTTPException(422, "Start date must precede end date.")
    revision = version()
    trainers, locations, labels = directory(revision)
    districts = sorted(k for k, v in locations.items() if not region or v == region)
    grouped = defaultdict(list)
    for row in grouped_visits(revision, trainer, start, end):
        if row.district in districts and (not district or district == row.district):
            grouped[locations[row.district], row.district].append(row)
    return dict(regions=sorted(set(locations.values())), districts=districts,
                trainers=trainers, trainer_labels=labels,
                overall=aggregate([r for group in grouped.values() for r in group]),
                rows=[dict(region=a, district=b, **aggregate(group))
                      for (a,b), group in sorted(grouped.items())])


@router.get("/api/read-foundation/dashboard", dependencies=[Depends(require_user)])
def get_dashboard(response: Response, region: str = "", district: str = "",
                  trainer: str = "", start: date | None = None, end: date | None = None):
    response.headers["Cache-Control"] = "no-store"
    return report_for(region, district, trainer, start, end)
