"""Authenticated Rwanda learning-gain experiment. No access to participant records."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from services.auth_service import require_user
from services.gain_parameters import TRACKS, METRICS

router = APIRouter(prefix="/api/ml", tags=["Learning gain research"],
                   dependencies=[Depends(require_user)])


class Assessment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    track: str = Field(min_length=1, max_length=64)
    pre: float = Field(ge=0, le=100, allow_inf_nan=False)


@router.get("/gain")
def overview():
    return {"metrics": METRICS, "tracks": [
        {"name": name, **{k: row[k] for k in ("low", "high", "count")}}
        for name, row in TRACKS.items()
    ]}


@router.post("/gain")
def estimate(body: Assessment):
    row = TRACKS.get(body.track)
    if not row:
        raise HTTPException(422, "Select a supported training subject.")
    if not row["low"] <= body.pre <= row["high"]:
        raise HTTPException(422, "Score outside the observed range for this subject.")
    gain = row["intercept"] + row["slope"] * body.pre
    return dict(track=body.track, pre=body.pre, gain=round(gain, 2),
                post=round(body.pre + gain, 2), research_only=True)
