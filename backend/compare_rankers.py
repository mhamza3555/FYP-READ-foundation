"""Rolling trainer forecasts and subject-level ranking on the existing AJK split."""
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text
from train_ajk import DATA, SQL, engine, ranking_scores

X = ["rating", "recent", "trend", "spread", "gain", "attendance", "sessions",
     "recent_gain", "responses", "weighted", "relative", "recency"]


def snapshot(raw, directory, day, end=None):
    # Only observations finished and reported before this date can influence features.
    prior = raw[raw.available < day].sort_values(["available","sid"])
    groups = prior.groupby("trainer")
    f = groups.agg(rating=("y","mean"), spread=("y","std"), gain=("gain","mean"),
                   attendance=("attendance","mean"), sessions=("sid","size"),
                   responses=("responses","mean"), last=("available","max"))
    f["recency"] = (day - f.pop("last")).dt.days
    f["subject"] = directory.subject
    f = f[f.sessions >= 2].copy()
    recent = groups.tail(5).groupby("trainer")
    f["recent"] = recent.y.mean()
    f["trend"] = f.recent - f.rating
    f["recent_gain"] = recent.gain.mean()
    f["weighted"] = (prior.y*prior.responses).groupby(prior.trainer).sum()/groups.responses.sum()
    f["relative"] = f.rating - f.groupby("subject").rating.transform("mean")
    if end is not None:
        future = raw[(raw.day >= day) & (raw.available < end)]
        f["observed"] = future.groupby("trainer").y.mean()
        f = f.dropna(subset=["observed"])
    f["cut"] = day
    return f.sort_values(["subject","trainer"])


def base(train, query):
    from lightgbm import LGBMRegressor
    from xgboost import XGBRegressor
    models = [
        make_pipeline(StandardScaler(), Ridge(alpha=20)),
        XGBRegressor(n_estimators=65,max_depth=2,learning_rate=.06,reg_lambda=8,n_jobs=2,random_state=42),
        LGBMRegressor(n_estimators=65,num_leaves=5,learning_rate=.06,verbosity=-1,n_jobs=2,random_state=42),
    ]
    return np.column_stack([m.fit(train[X],train.observed).predict(query[X]) for m in models])


def compare(raw, directory, cutoff, end):
    from xgboost import XGBRanker
    # Sliding 90-day labels. No fold trains on outcomes crossing its own origin.
    dates = pd.date_range(raw.day.min()+pd.Timedelta(days=100),
                          cutoff-pd.Timedelta(days=90),freq="30D")
    horizon = pd.Timedelta(days=90)
    windows = [snapshot(raw,directory,d,d+horizon) for d in dates]
    meta_x,meta_y = [],[]
    for d, target in zip(dates,windows):
        earlier = [w for start,w in zip(dates,windows) if start+horizon<=d]
        if len(earlier)>=2:
            meta_x.append(base(pd.concat(earlier),target))
            meta_y.extend(target.observed)
    train = pd.concat(windows)
    query = snapshot(raw,directory,cutoff,end)
    inputs = base(train,query)
    query["stack"] = Ridge(alpha=.5,positive=True).fit(np.vstack(meta_x),meta_y).predict(inputs)
    query["feature_ridge"] = inputs[:,0]
    query["ensemble"] = inputs.mean(axis=1)
    train = train.sort_values(["cut","subject","trainer"])
    groups = train.groupby(["cut","subject"],sort=False)
    sizes = groups.size().to_numpy()
    relevance = groups["observed"].rank(method="average",pct=True).mul(9).round().astype(int)
    for depth in [2,3]:
        model = XGBRanker(objective="rank:ndcg",n_estimators=60,max_depth=depth,
                          learning_rate=.05,n_jobs=2,random_state=42,reg_lambda=5,
                          lambdarank_pair_method="topk",lambdarank_num_pair_per_sample=5)
        model.fit(train[X],relevance,group=sizes)
        query["ndcg"+str(depth)] = model.predict(query[X])
    scores = {name:ranking_scores(query,name) for name in
              ["stack","feature_ridge","ensemble","ndcg2","ndcg3","rating"]}
    if any(v["subjects"]!=14 for v in scores.values()):
        raise ValueError("Not all 14 subjects have complete comparison groups")
    return {name:round(v["precision_at_5"]*70) for name,v in scores.items()}


def main():
    with engine.connect() as c:
        c.exec_driver_sql("set transaction read only")
        directory = pd.read_sql(text("select id,subject from ajk.trainers"),c,index_col="id")
        raw = pd.read_sql(text(SQL),c,parse_dates=["day","available"])
    sessions = raw.drop_duplicates("sid").sort_values("day")
    valid, test = [sessions.day.iloc[int(len(sessions)*p)] for p in (.64,.8)]
    validation = compare(raw,directory,valid,test)
    winner = max(validation,key=validation.get)
    final = compare(raw,directory,test,raw.available.max()+pd.Timedelta(days=1))
    result = dict(validation_hits=validation,selected=winner,test_hits=final,
                  denominator=70,cutoff=str(test.date()))
    print(result)
    dest = DATA/"ajk"
    dest.mkdir(exist_ok=True)
    (dest/"ranking_comparison.json").write_text(json.dumps(result,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
