"""Advisory profile matching (FR-15, FR-27). Separate AJK next-session forecast ranking."""
from datetime import date
import json
from pathlib import Path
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


def load_forecasts(rows):
    path = Path(__file__).resolve().parents[1] / "data" / "ajk" / "forecasts.json"
    try:
        bundle = json.loads(path.read_text(encoding="utf8"))
        ratings = bundle["ratings"]
        if not isinstance(ratings, dict) or not set(ratings).issubset({r["Trainer_ID"] for r in rows}) or not {r["Trainer_ID"] for r in rows if not r["Trainer_ID"].startswith("DIR-")}.issubset(ratings):
            return None
        if not all(type(v) in (float,int) and 1 <= v <= 5 for v in ratings.values()):
            return None
        with engine.connect() as conn:
            digest = conn.exec_driver_sql("select digest from ajk.source").scalar_one()
        if bundle["digest"] == digest and isinstance(bundle["model"], str):
            return bundle
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def load_ranker(rows):
    path = Path(__file__).resolve().parents[1] / "data" / "ajk" / "region_ranker.json"
    try:
        bundle = json.loads(path.read_text(encoding="utf8"))
        scores = bundle["scores"]
        if (bundle["model"] != "XGBoost" or not isinstance(scores, dict)
                or set(scores) != {r["Trainer_ID"] for r in rows}
                or not all(type(x) in (int, float) and isfinite(x) for x in scores.values())):
            return None
        with engine.connect() as conn:
            if bundle["digest"] == conn.exec_driver_sql("select digest from ajk.source").scalar_one():
                return scores
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        pass
    return None


def rank(rows, request, forecast=None, rank_scores=None):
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
    if rank_scores and request.priority == "Balanced":
        # Compare margins within the requested subject. Points are relative, not probabilities.
        low = min(rank_scores[m["id"]] for m in matches)
        high = max(rank_scores[m["id"]] for m in matches)
        for m in matches:
            fraction = (rank_scores[m["id"]] - low) / (high - low) if high > low else .5
            points = {"XGBoost rank": round(fraction * (49 if request.region else 100), 2)}
            if request.region:
                points["Region"] = 51 if m["region"] == request.region else 0
                if request.district:
                    points["Region"] = 34 if m["region"] == request.region else 0
                    points["District"] = 17 if points["Region"] and m["district"] == request.district else 0
            m["points"] = points
            m["score"] = round(sum(points.values()), 2)
        matches.sort(key=lambda m: (-m["score"], -rank_scores[m["id"]], m["id"]))
        return dict(matches=matches[:5], eligible=len(matches), excluded=skipped,
                    model="XGBoost", predicted=[], criteria=request, weights={})
    predicted = []
    if forecast:
        ratings = forecast["ratings"]
        covered = [m for m in matches if m["id"] in ratings]
        for match in covered:
            match["forecast"] = round(ratings[match["id"]], 3)
        predicted = sorted(covered, key=lambda m: (-ratings[m["id"]], m["id"]))[:5]
    return dict(matches=matches[:5], eligible=len(matches), excluded=skipped,
                model=forecast["model"] if predicted else None, predicted=predicted,
                criteria=request, weights=dict(gain=wg, feedback=wf, attendance=wa))


@router.post("/recommendations")
def recommend(request: Criteria):
    rows = profiles()
    from services.display_ids import display_ids
    scores = load_ranker(rows) if request.priority == "Balanced" else None
    result = rank(rows, request, None if scores else load_forecasts(rows), scores)
    codes = display_ids()["TR"]
    for match in result["matches"] + result["predicted"]:
        match["display_id"] = codes[match["id"]]
    return result
