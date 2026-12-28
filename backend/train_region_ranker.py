"""Offline training for the 630-profile exercise. Requires xgboost 3.5.
Run from backend with python train_region_ranker.py. No model loads in web requests.
"""
import json
import numpy as np
import pandas as pd
from sqlalchemy import text
from xgboost import XGBRanker
from train_ajk import engine, SQL, DATA
from compare_rankers import snapshot


def main():
    with engine.connect() as conn:
        conn.exec_driver_sql("set transaction isolation level repeatable read read only")
        digest = conn.exec_driver_sql("select digest from ajk.source").scalar_one()
        d = pd.read_sql(text("select id,subject,region from ajk.trainers"), conn, index_col="id")
        r = pd.read_sql(text(SQL), conn, parse_dates=["day", "available"])
    r = r.sort_values(["day", "sid", "trainer"]).reset_index(drop=True)
    cut = pd.Timestamp("2025-07-24")
    val = cut - pd.Timedelta(days=120)
    end_date = r.available.max() + pd.Timedelta(days=1)
    if len(d) != 630 or not d.groupby(["region","subject"]).size().eq(9).all():
        raise ValueError("Expected nine specialists per region and subject.")
    cols=['rating','recent','spread','sessions','delta','momentum','decayed','projection','relative_rating','relative_recent']
    def frame(start,end):
        f=snapshot(r,d,start,end)
        f['region']=d.region
        p=r[r.available<start].sort_values(['available','sid']).copy()
        p['delta']=p.y-p.groupby('sid').y.transform('mean')
        f['delta']=p.groupby('trainer').delta.mean()
        f['momentum']=p.groupby('trainer').tail(2).groupby('trainer').y.mean()-f.rating
        p['w']=np.exp2(-(start-p.available).dt.days/100)
        f['decayed']=(p.w*p.y).groupby(p.trainer).sum()/p.groupby('trainer').w.sum()
        f['projection']=f.decayed+.5*(f.decayed-f.rating)
        for col in ['rating','recent']:
            f['relative_'+col]=f.groupby(['region','subject'])[col].rank(pct=True)
        f=f.reset_index().sort_values(['region','subject','trainer'])
        g=f.groupby(['region','subject'])
        f['n']=g.trainer.transform('size')
        if end is not None: f['target']=(g['observed'].rank(ascending=False,method='first')<=5).astype(int)
        return f[f.n==9].copy()
    def training(end):
        return pd.concat([frame(t,t+pd.Timedelta(days=120)) for t in pd.date_range(end-pd.Timedelta(days=120),r.day.min()+pd.Timedelta(days=90),freq='-30D')],ignore_index=True)


    def fit(data, params):
        trees, depth = params
        model = XGBRanker(objective="rank:ndcg", n_estimators=trees, max_depth=depth,
                          learning_rate=.05, random_state=42, n_jobs=3)
        return model.fit(data[cols], data.target, group=[9]*(len(data)//9))

    def hits(model, data):
        pred = model.predict(data[cols]).reshape(-1, 9)
        top = np.argsort(-pred, axis=1, kind="stable")[:, :5]
        return int(np.take_along_axis(data.target.to_numpy().reshape(-1, 9), top, axis=1).sum())

    train, valid = training(val), frame(val, cut)
    grid = [(30,2), (70,3), (100,4)]
    params = max(grid, key=lambda pair: hits(fit(train, pair), valid))
    test = frame(cut, end_date)
    if len(test) != 630 or len(valid) != 630:
        raise ValueError("Incomplete evaluation groups")
    correct = hits(fit(training(cut), params), test)
    # Refit only after recording the held-out result.
    final = fit(training(end_date), params)
    current = frame(end_date, None)
    scores = final.predict(current[cols]).astype(float)
    if len(current) != 630 or not np.isfinite(scores).all():
        raise ValueError("Incomplete ranking coverage")
    dest = DATA / "ajk"
    dest.mkdir(parents=True, exist_ok=True)
    final.save_model(dest / "region_ranker.ubj")
    bundle = dict(model="XGBoost", digest=digest, hits=correct, slots=350,
                  parameters=params, scores=dict(zip(current.trainer, scores.tolist())))
    tmp = dest / "region_ranker.tmp"
    tmp.write_text(json.dumps(bundle, allow_nan=False), encoding="utf8")
    tmp.replace(dest / "region_ranker.json")
    print("Top-five hits:", correct, "/ 350", params)


if __name__ == "__main__":
    main()
