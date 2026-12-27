"""Authenticated, aggregate-only training dashboard."""
from collections import Counter, defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from database.database import engine
from import_data import MAX, POST, PRE
from services.auth_service import require_user
from services.learning_gain import linked_assessments, summary
from services.ajk import source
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


@router.get("/api/read-foundation/dashboard", dependencies=[Depends(require_user)])
def get_dashboard(response: Response, region: str = "", district: str = "",
                  trainer: str = "", start: date | None = None, end: date | None = None):
    response.headers["Cache-Control"] = "no-store"
    records, links = source()
    report = dashboard(records, links, region, district, trainer, start, end)
    report["trainer_labels"] = display_ids()["TR"]
    return report
