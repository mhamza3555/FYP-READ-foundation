"""Offline comparison of within-subject rankings. Numeric AJK history only."""
import json
from itertools import product

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text

from quality_rank import AUDIT, EXTRA, X, features
from train_ajk import DATA, SQL, engine

COLS = X + EXTRA + ["lower_quartile", "upper_quartile", "last3_delta", "log_volume"]


def frame(raw, directory, day, end):
    f = features(raw, directory, day, end)
    prior = raw[raw.available < day].sort_values(["available", "sid"])
    g = prior.groupby("trainer")
    f["lower_quartile"] = g.y.quantile(.25)
    f["upper_quartile"] = g.y.quantile(.75)
    f["last3_delta"] = g.tail(3).groupby("trainer").y.mean() - f.rating
    f["log_volume"] = np.log1p(g.responses.sum())

    def avg(key):
        return (prior[key]*prior.responses).groupby(prior.trainer).sum()/g.responses.sum()

    f["dashboard"] = ((40 + 20*avg("gain").round(2).clip(0,30)/30 +
                       4*avg("y").round(2) + 10*avg("attendance").round(4))*100/90).round(2)
    return f


def pairs(history):
    differences, labels = [], []
    for _, group in history.groupby(["cut", "subject"]):
        x = group[COLS].to_numpy(dtype=float)
        y = group["observed"].to_numpy()
        # Include both directions and discard ties.
        i, j = np.where(y[:, None] != y[None, :])
        differences.append(x[i] - x[j])
        labels.append(y[i] > y[j])
    return np.vstack(differences), np.concatenate(labels)


def metrics(query, scores):
    weights = 1/np.log2(np.arange(2,7))
    hits, dcgs = [], []
    for _, g in query.assign(score=scores).groupby("subject"):
        if len(g) != 10:
            raise ValueError("Incomplete subject pool")
        top = g.nlargest(5, "observed").index
        order = g.sort_values(["score","sessions"],ascending=False,kind="stable").head(5)
        relevance = order.index.isin(top)
        hits.append(int(relevance.sum()))
        dcgs.append(float(relevance @ weights / weights.sum()))
    if len(hits) != 14:
        raise ValueError("Incomplete subject coverage")
    return dict(hits=sum(hits), precision_at_5=sum(hits)/70, ndcg_at_5=float(np.mean(dcgs)))


def standardize(query, values):
    series = pd.Series(values, index=query.index)
    groups = series.groupby(query.subject)
    return (series-groups.transform("mean"))/groups.transform("std").clip(lower=1e-8)


def evaluate(raw, directory, day, end, configs):
    dates = pd.date_range(raw.day.min()+pd.Timedelta(days=100),
                          day-pd.Timedelta(days=90), freq="30D")
    history = pd.concat([frame(raw,directory,d,d+pd.Timedelta(days=90)) for d in dates])
    query = frame(raw,directory,day,end)
    x, y = pairs(history)
    baseline = standardize(query,query.dashboard)
    results = {"dashboard":metrics(query,query.dashboard)}
    for c, alpha, share in configs:
        classifier = make_pipeline(StandardScaler(),LogisticRegression(C=c,fit_intercept=False))
        classifier.fit(x,y)
        wins = pd.Series(index=query.index,dtype=float)
        for _, g in query.groupby("subject"):
            a = g[COLS].to_numpy(dtype=float)
            diffs = (a[:,None,:]-a[None,:,:]).reshape(-1,len(COLS))
            prob = classifier.predict_proba(diffs)[:,1].reshape(len(a),len(a))
            np.fill_diagonal(prob,0)
            wins.loc[g.index] = prob.sum(axis=1)
        reg = make_pipeline(StandardScaler(), Ridge(alpha=alpha))
        reg.fit(history[COLS],history.observed)
        rating = reg.predict(query[COLS])
        hybrid = share*standardize(query,wins)+(1-share)*(
            standardize(query,rating)+baseline)/2
        results[str((c,alpha,share))] = metrics(query,hybrid)
        if len(configs)==1:
            results["pair_only"] = metrics(query,wins)
    return results


def main():
    with engine.connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        if any(conn.exec_driver_sql(AUDIT).one()):
            raise ValueError("Review source checks first")
        sql = SQL.replace("avg(f.rating)::float as y",
                          "stddev_pop(f.rating)::float as rating_sd,avg(f.rating)::float as y")
        raw = pd.read_sql(text(sql),conn,parse_dates=["day","available"])
        directory = pd.read_sql(text("select id,subject from ajk.trainers"),conn,index_col="id")
    dates = raw.drop_duplicates("sid").day.sort_values()
    valid,test = [dates.iloc[int(len(dates)*p)] for p in (.64,.8)]
    configs = list(product([.001,.1,1.], [10,100], [.25,.5,.75]))
    val = evaluate(raw,directory,valid,test,configs)
    best = max(configs,key=lambda cfg:(val[str(cfg)]["hits"],val[str(cfg)]["ndcg_at_5"]))
    scores = evaluate(raw,directory,test,raw.available.max()+pd.Timedelta(days=1),[best])
    print(test, best, val[str(best)], scores)
    out = DATA/"ajk"
    out.mkdir(exist_ok=True)
    report = dict(cutoff=str(test.date()),selected=best,validation=val,test=scores)
    (out/"pairwise.json").write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__ == "__main__":
    main()
