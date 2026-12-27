"""Offline READ-shaped synthetic histories. Never join identities across sources."""
import hashlib
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from train_feedback import DATA, candidates, measure

CATS = ["Primary_Specialization", "Secondary_Specialization", "Highest_Qualification",
        "Region", "District"]
NUM = ["Years_of_Experience", "Training_Sessions_Delivered",
       "Average_Pre_Post_Gain_Percentage_Points", "Average_Attendance_Rate_Percent",
       "Average_Feedback_Rating_Out_of_5"]
FIELDS = CATS[:3] + NUM[:1] + CATS[3:] + NUM[1:]
TARGET = "Next_Session_Feedback_Out_of_5"
SQL = """
SELECT trainer_id AS key, session_id, min(training_date::date) AS day,
       max(greatest(feedback_date::date,training_end_date::date)) AS available,
       min(subject) AS subject, min(region) AS region,
       avg(post_training_score_percent::float-pre_training_score_percent::float) AS gain,
       avg(attendance_rate_percent::float) AS attendance,
       avg(rating_out_of_5::float) AS rating
FROM simulation.feedback
GROUP BY trainer_id, session_id
HAVING count(distinct training_date)=1 AND count(distinct subject)=1
ORDER BY trainer_id, day, session_id
"""


def snapshots(df, domains):
    rng = np.random.default_rng(42)
    frames = []
    if not (df.available >= df.day).all():
        raise ValueError("Invalid session chronology")
    for i, (_, group) in enumerate(df.groupby("key")):
        history = group.sort_values("available")
        n = history.available.searchsorted(group.day, side="left")
        # A trainer's workshops can overlap. Never count the current session.
        def average(field):
            return np.r_[0., history[field].cumsum().to_numpy()][n] / np.maximum(1, n)
        first = group.sort_values("day").iloc[0]
        subject = first.subject
        region = first.region
        districts = domains.loc[domains.Region == region, "District"].unique()
        row = pd.DataFrame({
            "group_id": i, "day": group.day.to_numpy(), "available": group.available.to_numpy(),
            CATS[0]: subject, CATS[1]: rng.choice(sorted(set(domains[CATS[0]]) - {subject})),
            CATS[2]: rng.choice(sorted(domains[CATS[2]].unique())),
            CATS[3]: region, CATS[4]: rng.choice(sorted(districts)) if len(districts) else "Unknown",
            NUM[0]: int(rng.integers(1, 16)), NUM[1]: n, NUM[2]: average("gain"),
            NUM[3]: average("attendance"), NUM[4]: average("rating"),
            TARGET: group.rating.to_numpy(),
        })
        frames.append(row[n >= 2])
    result = pd.concat(frames, ignore_index=True)
    if result.isna().any().any() or not result[TARGET].between(1, 5).all():
        raise ValueError("Incomplete or invalid session data")
    return result


def split(df):
    def partition(block, size):
        a, b = next(GroupShuffleSplit(n_splits=1, test_size=size, random_state=42)
                    .split(block, groups=block.group_id))
        return block.iloc[a], block.iloc[b]
    rest, test = partition(df, .2)
    train, val = partition(rest, .25)
    return train, val, test


def build(model, full):
    columns = [("numeric", StandardScaler(), NUM if full else NUM[1:])]
    if full:
        columns.append(("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATS))
    return make_pipeline(ColumnTransformer(columns), model)


def evaluate(model, block):
    pred = np.clip(model.predict(block[FIELDS]), 1, 5)
    return measure(block.rename(columns={TARGET: "y"}), pred)


def main():
    from database.database import engine
    path = DATA / "Trainer_Master_Dataset.csv"
    digest = hashlib.sha256(path.read_bytes()).digest()
    # Only category dictionaries, never actual numerical outcomes or identities.
    domains = pd.read_csv(path, usecols=CATS)
    with engine.connect() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        raw = pd.read_sql(SQL, conn, parse_dates=["day", "available"])
    df = snapshots(raw, domains)
    train, val, test = split(df)
    result = {"sessions": len(raw), "rows": len(df), "validation_mae": {}, "test": {}}
    out = DATA / "profile_experiment"
    out.mkdir(exist_ok=True)
    for name, part in zip(["train", "validation", "test"], [train, val, test]):
        result[name + "_size"] = [len(part), part.group_id.nunique()]
        part[FIELDS + [TARGET]].to_csv(out / (name + ".csv"), index=False)
    refit = pd.concat([train, val])
    winners = {}
    for full, family in [(True, "ten_fields"), (False, "four_history")]:
        scores = {}
        for name, estimator in candidates().items():
            model = build(estimator, full).fit(train[FIELDS], train[TARGET])
            scores[name] = evaluate(model, val)["mae"]
        result["validation_mae"][family] = scores
        best = min(scores, key=scores.get)
        winners[family] = build(candidates()[best], full).fit(refit[FIELDS], refit[TARGET])
        result[family] = best
    selected = min(winners, key=lambda k: min(result["validation_mae"][k].values()))
    result["selected_by_validation"] = selected
    for family, model in winners.items():
        result["test"][family] = evaluate(model, test)
        joblib.dump(model, out / (family + ".joblib"))
    result["test"]["prior_average"] = measure(test.rename(columns={TARGET: "y"}), test[NUM[-1]])
    real = pd.read_csv(path, usecols=["Trainer_ID"] + FIELDS)
    if real.isna().any().any() or not real.Trainer_ID.is_unique:
        raise ValueError("Check READ profile completeness")
    estimates = real[["Trainer_ID"]].copy()
    for family, model in winners.items():
        estimates[family] = np.clip(model.predict(real[FIELDS]), 1, 5)
    assert np.isfinite(estimates[list(winners)]).all().all()
    result["read_inference_only"] = len(real)
    result["outside_training_range"] = {k: int((~real[k].between(refit[k].min(), refit[k].max())).sum())
                                        for k in NUM}
    result["unknown_categories"] = {k: int((~real[k].isin(refit[k])).sum()) for k in CATS}
    assert digest == hashlib.sha256(path.read_bytes()).digest()
    estimates.to_csv(out / "read_estimates.csv", index=False)
    report = json.dumps(result, indent=2)
    (out / "metrics.json").write_text(report, encoding="utf8")
    print(report)


if __name__ == "__main__":
    main()
