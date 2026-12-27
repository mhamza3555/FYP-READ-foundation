"""Offline next-session feedback experiment. No writes to source tables."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

DATA = Path(__file__).resolve().parent / "data"
FEATURES = ["prior_rating", "log_sessions"]


def candidates():
    from lightgbm import LGBMRegressor
    from xgboost import XGBRegressor
    from catboost import CatBoostRegressor
    return {
        "Ridge": Ridge(alpha=10),
        "Random Forest": RandomForestRegressor(n_estimators=100, min_samples_leaf=50,
                                              random_state=42, n_jobs=3),
        "XGBoost": XGBRegressor(n_estimators=80, max_depth=3, learning_rate=.05,
                                reg_lambda=5, random_state=42, n_jobs=3),
        "LightGBM": LGBMRegressor(n_estimators=80, num_leaves=7, learning_rate=.05,
                                  min_child_samples=50, verbosity=-1, random_state=42, n_jobs=3),
        "CatBoost": CatBoostRegressor(iterations=80, depth=4, learning_rate=.05,
                                      verbose=False, allow_writing_files=False, thread_count=3,
                                      random_seed=42),
    }


def external(path):
    df = pd.read_csv(path, usecols=["Training_Date", "Trainer_Name", "Rating_Out_of_5", "Session_ID"])
    raw = df.Training_Date.str.strip()
    a, b, named = [pd.to_datetime(raw, format=f, errors="coerce") for f in
               ("%m/%d/%Y", "%d/%m/%Y", "%d-%b-%y")]
    df["day"] = a.fillna(b).fillna(named).mask(a.notna() & b.notna() & a.ne(b))
    # A reused session ID with conflicting or unknown dates cannot cross splits.
    valid = df.groupby("Session_ID").day.transform(lambda d: d.notna().all() and d.nunique() == 1)
    clean = df.loc[valid.eq(True) & df.Rating_Out_of_5.between(1, 5)].copy()
    clean["key"] = clean.Trainer_Name.str.strip().str.casefold()
    out = clean.groupby(["key", "Session_ID", "day"], as_index=False).agg(y=("Rating_Out_of_5", "mean"))
    return out.assign(available=out.day)


def examples(df):
    # Each session contributes once, after all its ratings are available.
    frames = []
    for _, group in df.groupby("key"):
        history = group.sort_values("available")
        n = history.available.searchsorted(group.day, side="left")
        total = np.r_[0., history.y.cumsum().to_numpy()][n]
        frames.append(group.assign(prior_rating=total / np.maximum(n, 1),
                                   log_sessions=np.log1p(n), count_prior=n))
    if not frames:
        raise ValueError("No valid session histories")
    return pd.concat(frames).query("count_prior >= 2").sort_values("day")


def measure(df, pred):
    return dict(n=len(df), mae=mean_absolute_error(df.y, pred),
                rmse=float(mean_squared_error(df.y, pred)**.5), r2=r2_score(df.y, pred))


def main():
    from database.database import engine
    path = DATA / "Participant_Training_Feedback_Dataset.csv"
    digest = hashlib.sha256(path.read_bytes()).digest()
    with engine.connect() as c:
        c.exec_driver_sql("SET TRANSACTION READ ONLY")
        df = pd.read_sql("""
            SELECT trainer_id as key, session_id, min(training_date::date) as day,
                   max(greatest(feedback_date::date,training_end_date::date)) as available,
                   avg(rating_out_of_5::float) as y
            FROM simulation.feedback
            GROUP BY trainer_id, session_id
            HAVING count(distinct training_date)=1 AND min(rating_out_of_5::float)>=1
               AND max(rating_out_of_5::float)<=5
            ORDER BY trainer_id, session_id
        """, c, parse_dates=["day", "available"])
    assert (df.available >= df.day).all()
    data = examples(df)
    train = data[data.available < "2025-04-01"]
    val = data[(data.day >= "2025-04-01") & (data.available < "2025-09-01")]
    test = data[data.day >= "2025-09-01"]
    def predict(model, block):
        return np.clip(model.predict(block[FEATURES]), 1, 5)
    models = candidates()
    scores = {}
    for name, model in models.items():
        model.fit(train[FEATURES], train.y)
        scores[name] = measure(val, predict(model, val))["mae"]
    winner = min(scores, key=scores.get)
    fit = data[data.available < "2025-09-01"]
    model = models[winner].fit(fit[FEATURES], fit.y)
    def evaluate(block, mean):
        return {"model": measure(block, predict(model, block)),
                "prior": measure(block, block.prior_rating),
                "constant": measure(block, np.full(len(block), mean))}
    report = dict(source_pairs=len(df), train=len(train), validation=len(val),
                  refit=len(fit), validation_mae=scores, selected=winner,
                  synthetic=evaluate(test, fit.y.mean()))
    real = external(path)
    probe = examples(real)
    cutoff = probe.day.sort_values().iloc[int(.7 * len(probe))]
    holdout = probe[probe.day >= cutoff]
    report.update(clean_read_pairs=len(real), read_groups=int(holdout.key.nunique()),
                  read_probe=evaluate(holdout, real.loc[real.day < cutoff, "y"].mean()))
    assert hashlib.sha256(path.read_bytes()).digest() == digest
    print(json.dumps(report, indent=2))
    dest = DATA / "feedback_experiment"
    dest.mkdir(exist_ok=True)
    (dest / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    import joblib
    joblib.dump(model, dest / "research_only.joblib")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--forecast", nargs=2, type=float, metavar=("MEAN", "SESSIONS"))
    args = parser.parse_args()
    if args.forecast is None:
        main()
    else:
        import joblib
        mean, n = args.forecast
        if not (1 <= mean <= 5 and n.is_integer() and n >= 2):
            parser.error("Provide a rating from 1 to 5 and at least two completed sessions.")
        estimator = joblib.load(DATA / "feedback_experiment" / "research_only.joblib")
        row = pd.DataFrame([[mean, np.log1p(n)]], columns=FEATURES)
        value = np.clip(estimator.predict(row)[0], 1, 5)
        print(f"Experimental next-session estimate: {value:.2f}/5")
