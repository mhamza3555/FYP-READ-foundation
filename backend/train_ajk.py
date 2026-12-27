"""Predict future mean trainer feedback, isolated by workshop start date."""
from train_feedback import DATA, candidates, measure
import pandas as pd
import numpy as np
import json
import joblib
from database.database import engine
from sqlalchemy import text

FEATURES = ["history_rating","history_gain","history_attendance","sessions"]
SQL = """select v.sid,f.trainer,min(v.day) as day,max(greatest(v.finish,f.rated)) as available,
avg(f.rating)::float as y,avg(v.post-v.pre) as gain,
avg(length(replace(v.attendance,'A',''))::float / length(v.attendance)) as attendance
from ajk.feedback f join ajk.visits v on f.visit=v.id group by v.sid,f.trainer order by day,v.sid"""


def histories(rows):
    frames = []
    for _, g in rows.groupby("trainer"):
        h = g.sort_values("available")
        n = h.available.searchsorted(g.day, side="left")
        block = g.assign(sessions=n)
        for dest, field in zip(FEATURES, ["y","gain","attendance"]):
            block[dest] = np.r_[0.,h[field].cumsum().to_numpy()][n] / np.maximum(n,1)
        frames.append(block[n >= 2])
    return pd.concat(frames)


def main():
    with engine.connect() as conn:
        conn.exec_driver_sql("set transaction read only")
        raw = pd.read_sql(text(SQL),conn,parse_dates=["day","available"])
    sessions = raw.drop_duplicates("sid").sort_values("day")
    boundary = sessions.day.iloc[int(len(sessions)*.8)]
    valid = sessions.day.iloc[int(len(sessions)*.64)]
    data = histories(raw)
    train = data[data.available < valid]
    val = data[(data.day >= valid) & (data.available < boundary)]
    fit = data[data.available < boundary]
    test = data[data.day >= boundary]
    assert not set(fit.sid) & set(test.sid)
    models = candidates()
    def assess(model, a, b):
        model.fit(a[FEATURES],a.y)
        return measure(b,np.clip(model.predict(b[FEATURES]),1,5))
    scores = {k:assess(m,train,val) for k,m in models.items()}
    best = min(scores,key=lambda k:scores[k]["mae"])
    metrics = dict(selected=best,validation=scores,cutoff=str(boundary.date()),
                   workshops=len(sessions),fit_workshops=fit.sid.nunique(),test_workshops=test.sid.nunique(),
                   fit_pairs=len(fit),test=assess(models[best],fit,test),
                   historical_average=measure(test,test.history_rating))
    print(json.dumps(metrics,indent=2))
    dest = DATA/"ajk"
    dest.mkdir(exist_ok=True)
    (dest/"metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf8")
    joblib.dump(models[best],dest/"feedback.joblib")


if __name__=="__main__":
    main()
