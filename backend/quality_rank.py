"""Read-only quality audit and forward evaluation of trainer history features."""
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text
from compare_rankers import snapshot, X
from train_ajk import SQL, DATA, engine

EXTRA = ["stabilized","sem","decay","peer_delta","shared","rating_sd","momentum"]
AUDIT = """
select
 (select count(*)-count(distinct (visit,trainer)) from ajk.feedback) duplicate_feedback,
 (select count(*)-count(distinct (sid,participant)) from ajk.visits) duplicate_visits,
 (select count(*) from ajk.visits where pre is null or post is null or
 pre not between 0 and 100 or post not between 0 and 100 or
 length(attendance)<>finish-day+1 or attendance !~ '^[PA]+$' or strpos(attendance,'P')=0) invalid_visits,
 (select count(*) from ajk.feedback f join ajk.visits v on v.id=f.visit join ajk.trainers t
 on t.id=f.trainer where rated<finish or rated is null or rating is null
 or t.subject<>v.subject or rating not between 1 and 5) invalid_feedback,
 (select count(*) from (select sid from ajk.visits group by sid
 having count(distinct(day,finish,subject,district))>1) q) conflicting_sessions
"""


def features(raw, directory, day, end):
    frame = snapshot(raw,directory,day,end)
    prior = raw.loc[raw.available < day].copy()
    by_session = prior.groupby("sid").y
    n = by_session.transform("size")
    prior["shared"] = n.gt(1)
    prior["delta"] = (prior.y*n-by_session.transform("sum")) / (n-1).clip(lower=1)
    prior["weight"] = np.exp2(-(day-prior.available).dt.days/180)
    groups = prior.groupby("trainer")
    # Four virtual workshops at the subject mean temper noisy short histories.
    mean = frame.groupby("subject").rating.transform("mean")
    frame["stabilized"] = (frame.rating*frame.sessions + 4*mean)/(frame.sessions+4)
    frame["sem"] = frame.spread/np.sqrt(frame.sessions)
    frame["decay"] = (prior.weight*prior.y).groupby(prior.trainer).sum()/groups.weight.sum()
    frame["momentum"] = frame.decay-frame.rating
    frame["shared"] = groups.shared.mean()
    frame["peer_delta"] = groups.delta.sum()/(groups.shared.sum()+4)
    frame["rating_sd"] = groups.rating_sd.mean()
    return frame


def evaluate(train, query):
    candidates = {"prior_mean":query.rating, "stabilized":query.stabilized}
    for name, cols in [("control",X),("quality",X+EXTRA)]:
        model = make_pipeline(StandardScaler(),Ridge(alpha=20))
        model.fit(train[cols],train.observed)
        candidates[name] = np.clip(model.predict(query[cols]),1,5)
    scores = {}
    for name,pred in candidates.items():
        rows = query.assign(pred=pred)
        hits = {}
        for subject,g in rows.groupby("subject"):
            if len(g)!=10:
                raise ValueError("Incomplete subject group")
            hits[subject] = len(set(g.nlargest(5,"observed").index)&set(g.nlargest(5,"pred").index))
        if len(hits)!=14:
            raise ValueError("Incomplete evaluation")
        scores[name] = dict(hits=sum(hits.values()),precision=sum(hits.values())/70,
                            mae=float((rows.pred-rows.observed).abs().mean()))
    return scores


def main():
    with engine.connect() as conn:
        conn.exec_driver_sql("set transaction read only")
        checks = dict(conn.exec_driver_sql(AUDIT).mappings().one())
        if any(checks.values()):
            raise ValueError(checks)
        sql = SQL.replace("avg(f.rating)::float as y", "stddev_pop(f.rating)::float as rating_sd,avg(f.rating)::float as y")
        raw = pd.read_sql(text(sql),conn,parse_dates=["day","available"])
        directory = pd.read_sql(text("select id,subject from ajk.trainers"),conn,index_col="id")
    sessions = raw.drop_duplicates("sid").sort_values("day")
    valid,test = [sessions.day.iloc[int(len(sessions)*p)] for p in (.64,.8)]
    def run(cut,end):
        days = pd.date_range(raw.day.min()+pd.Timedelta(days=100),cut-pd.Timedelta(days=90),freq="30D")
        train = pd.concat([features(raw,directory,d,d+pd.Timedelta(days=90)) for d in days])
        return evaluate(train,features(raw,directory,cut,end))
    validation = run(valid,test)
    selected = min(validation,key=lambda k:(-validation[k]["hits"],validation[k]["mae"]))
    report = dict(checks=checks,validation=validation,selected=selected,cutoff=str(test.date()),
                  test=run(test,raw.available.max()+pd.Timedelta(days=1)))
    print(report)
    (DATA/"ajk"/"quality_rank.json").write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
