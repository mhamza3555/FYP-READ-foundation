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
count(*) as responses,avg(f.rating)::float as y,avg(v.post-v.pre) as gain,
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


def ranking_scores(frame, score):
    """Overlap with observed later top five, averaged equally over subjects."""
    results = []
    for _, group in frame.groupby("subject"):
        if len(group) != 10:
            continue
        top = set(group.nlargest(5, score).index)
        observed = set(group.nlargest(5, "observed").index)
        results.append(len(top & observed)/5)
    return {"subjects":len(results), "precision_at_5":float(np.mean(results)) if results else None}


def rank_test(raw, boundary, model, directory):
    prior = raw[raw.available < boundary]
    future = raw[raw.day >= boundary]
    frame = prior.groupby("trainer").agg(history_rating=("y","mean"),history_gain=("gain","mean"),
                                         history_attendance=("attendance","mean"),sessions=("sid","size"))
    frame["subject"] = directory.subject
    frame["observed"] = future.groupby("trainer").y.mean()
    frame = frame.dropna().sort_index()
    frame["forecast"] = np.clip(model.predict(frame[FEATURES]),1,5)
    # Reproduce default no-location scoring with response-weighted historical metrics.
    dashboard = prior.groupby("trainer")
    def weighted(field):
        return (prior[field]*prior.responses).groupby(prior.trainer).sum()/dashboard.responses.sum()
    frame["dashboard"] = (40 + 20*weighted("gain").round(2).clip(0,30)/30
                          + 4*weighted("y").round(2) + 10*weighted("attendance").round(4)).mul(100/90).round(2)
    return {name:ranking_scores(frame,name) for name in ("forecast","history_rating","dashboard")}


def tune(train,val):
    grids = {"Ridge":("alpha",[1,10,100]),
             "Random Forest":("min_samples_leaf",[10,50,100]),
             "XGBoost":("max_depth",[2,3,5]),
             "LightGBM":("num_leaves",[4,7,15]),
             "CatBoost":("depth",[2,4,6])}
    fitted, scores = {}, {}
    for name, (param,values) in grids.items():
        for value in values:
            estimator = candidates()[name].set_params(**{param:value})
            estimator.fit(train[FEATURES],train.y)
            metrics = measure(val,np.clip(estimator.predict(val[FEATURES]),1,5))
            if name not in scores or metrics["mae"] < scores[name]["mae"]:
                fitted[name] = estimator
                scores[name] = {**metrics,param:value}
    return fitted,scores


def main():
    with engine.connect() as conn:
        conn.exec_driver_sql("set transaction read only")
        directory = pd.read_sql(text("select id,subject from ajk.trainers"),conn,index_col="id")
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
    models, scores = tune(train,val)
    def assess(model, a, b):
        model.fit(a[FEATURES],a.y)
        return measure(b,np.clip(model.predict(b[FEATURES]),1,5))

    best = min(scores,key=lambda k:scores[k]["mae"])
    metrics = dict(selected=best,validation=scores,cutoff=str(boundary.date()),
                   workshops=len(sessions),fit_workshops=fit.sid.nunique(),test_workshops=test.sid.nunique(),
                   fit_pairs=len(fit),test=assess(models[best],fit,test),
                   historical_average=measure(test,test.history_rating))
    metrics["ranking"] = rank_test(raw,boundary,models[best],directory)
    metrics["all_test"] = {k:assess(m,fit,test) for k,m in models.items()}
    print(json.dumps(metrics,indent=2))
    dest = DATA/"ajk"
    dest.mkdir(exist_ok=True)
    (dest/"metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf8")
    joblib.dump(models[best],dest/"feedback.joblib")


if __name__=="__main__":
    main()
