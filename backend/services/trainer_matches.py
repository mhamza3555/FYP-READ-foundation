"""Advisory profile matching (FR-15, FR-27). No simulation tables or predictions."""
from datetime import date
from math import isfinite

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from database.database import engine
from services.auth_service import require_user
from services.trainer_repository import serialize, trainer_profiles_query

router = APIRouter(prefix="/api/trainers", dependencies=[Depends(require_user)])
weights = {"Balanced": (20, 20, 10), "Learning gain": (30, 10, 10),
           "Feedback": (10, 30, 10), "Attendance": (10, 10, 30)}


class Criteria(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    subject: str
    region: str = ""
    district: str = ""
    priority: str = "Balanced"
    planned_date: date | None = None


def profiles():
    with engine.connect() as conn:
        return [serialize(r) for r in conn.execute(select(trainer_profiles_query())).mappings()]


def options(rows):
    return dict(subjects=sorted({r[k] for r in rows for k in
                                ("Primary_Specialization", "Secondary_Specialization") if r[k]}),
                locations=[dict(region=a, district=b) for a, b in sorted(
                    {(r["Region"], r["District"]) for r in rows if r["Region"] and r["District"]})],
                priorities=list(weights))


@router.get("/recommendations")
def choices():
    return options(profiles())


def rank(rows, request):
    opts = options(rows)
    if (request.subject not in opts["subjects"] or request.priority not in weights
            or (request.region and not any(x["region"] == request.region for x in opts["locations"]))
            or (request.district and dict(region=request.region, district=request.district)
                not in opts["locations"])):
        raise HTTPException(400, "Choose a listed subject, priority and valid location.")
    matches = []
    skipped = 0
    wg, wf, wa = weights[request.priority]
    for r in rows:
        primary = r["Primary_Specialization"] == request.subject
        if not primary and r["Secondary_Specialization"] != request.subject:
            continue
        gain = r["Average_Pre_Post_Gain_Percentage_Points"]
        rating = r["Average_Feedback_Rating_Out_of_5"]
        attendance = r["Average_Attendance_Rate_Percent"]
        sessions = r["Training_Sessions_Delivered"]
        if (not r["Trainer_Name"] or not sessions or sessions < 1
                or any(v is None or not isfinite(v) for v in (gain, rating, attendance))
                or not (-100 <= gain <= 100 and 0 <= rating <= 5 and 0 <= attendance <= 100)):
            skipped += 1
            continue
        local = bool(request.region and r["Region"] == request.region)
        exact = local and (not request.district or request.district == r["District"])
        points = {"Expertise": 40 if primary else 30,
                  "Gain": wg * min(1, max(0, gain / 30)),
                  "Feedback": wf * rating / 5, "Attendance": wa * attendance / 100}
        if request.region:
            points["Location"] = 10 if exact else 5 if local else 0
        total = 100 if request.region else 90
        matches.append(dict(id=r["Trainer_ID"], name=r["Trainer_Name"], region=r["Region"],
                            district=r["District"], expertise="Primary" if primary else "Secondary",
                            location="Preferred location" if exact else "Same region, different district"
                            if local else "Outside preferred region" if request.region else "",
                            sessions=sessions, gain=gain, rating=rating, attendance=attendance,
                            points={k: round(v, 2) for k, v in points.items()},
                            score=round(sum(points.values()) * 100 / total, 2)))
    if not matches:
        raise HTTPException(422, "No subject matches with sufficient performance data.")
    matches.sort(key=lambda x: (-x["score"], -x["sessions"], str(x["id"])))
    return dict(matches=matches[:5], eligible=len(matches), excluded=skipped,
                criteria=request, weights=dict(gain=wg, feedback=wf, attendance=wa))


@router.post("/recommendations")
def recommend(request: Criteria):
    return rank(profiles(), request)
