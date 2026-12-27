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
            "session_gain": group.gain.to_numpy(), "session_attendance": group.attendance.to_numpy(),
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


def expand_training(train, domains, source_locations):
    """Build district/subject scenarios from training donors only."""
    rng = np.random.default_rng(2026)
    original = train.copy()
    locations = set(domains[["Region", "District"]].itertuples(index=False, name=None))
    locations.update(source_locations)
    by_region = {}
    for region, district in sorted(locations):
        by_region.setdefault(region, []).append(district)
    for region, districts in by_region.items():
        if len(districts) == 1:
            mask = original.Region.eq(region) & original.District.eq("Unknown")
            original.loc[mask, "District"] = districts[0]
    subjects = sorted(domains[CATS[0]].unique())
    degrees = sorted(domains[CATS[2]].unique())
    # Hold each session rating out of its own history. Use distinct sessions
    # without replacement within a scenario and keep co-measured values together.
    donors = [g.sort_values("day").drop_duplicates("day") for _, g in train.groupby("group_id")]
    donors = [g for g in donors if len(g) >= 20]
    if not donors:
        raise ValueError("Insufficient training history for regional scenarios")
    generated = []
    for region, district in sorted(locations):
        for subject in subjects:
            donor = donors[rng.integers(len(donors))]
            sample = donor.iloc[np.sort(rng.choice(len(donor), 20, replace=False))]
            years = int(rng.integers(1, 16))
            secondary = rng.choice([s for s in subjects if s != subject])
            degree = rng.choice(degrees)
            scenario = -1 - len(generated)
            # Recompute all three means from completed sampled sessions.
            prior = sample.available.to_numpy()[None, :] < sample.day.to_numpy()[:, None]
            counts = prior.sum(axis=1)
            rows = sample.copy()
            rows["group_id"] = scenario
            for field, value in zip(CATS, [subject, secondary, degree, region, district]):
                rows[field] = value
            rows[NUM[0]] = years
            rows[NUM[1]] = counts
            for field, source in zip(NUM[2:], ["session_gain", "session_attendance", TARGET]):
                rows[field] = (prior @ sample[source].to_numpy()) / np.maximum(counts, 1)
            generated.append(rows[counts >= 6])
    expanded = pd.concat([original, *generated], ignore_index=True)
    if expanded.District.eq("Unknown").any() or not locations.issubset(
            set(zip(expanded.Region, expanded.District))):
        raise ValueError("Missing training locations")
    return expanded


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
        locations = conn.exec_driver_sql(
            "SELECT DISTINCT region, district FROM simulation.feedback"
        ).all()
    df = snapshots(raw, domains)
    train, val, test = split(df)
    train = expand_training(train, domains, locations)
    result = {"sessions": len(raw), "rows": len(train)+len(val)+len(test),
              "training_districts": train.District.nunique(),
              "generated_scenarios": train.loc[train.group_id < 0, "group_id"].nunique(), "validation_mae": {}, "test": {}}
    out = DATA / "profile_experiment"
    out.mkdir(exist_ok=True)
    for name, part in zip(["train", "validation", "test"], [train, val, test]):
        result[name + "_size"] = [len(part), part.group_id.nunique()]
        output = out / (name + ".csv")
        csv = part[FIELDS + [TARGET]].to_csv(index=False, lineterminator="\n")
        if name != "train" and output.exists():
            if output.read_text(encoding="utf8") != csv:
                raise ValueError("Evaluation split changed. Check source records.")
        else:
            output.write_text(csv, encoding="utf8", newline="\n")
    refit = pd.concat([train, val])
    winners = {}
    for full, family in [(True, "ten_fields"), (False, "four_history")]:
        scores = {}
        for name, estimator in candidates().items():
            model = build(estimator, full).fit(train[FIELDS], train[TARGET])
            scores[name] = evaluate(model, val)["mae"]
        result["validation_mae"][family] = scores
        # Preserve the original model families for a like-for-like comparison.
        best = "LightGBM" if full else "XGBoost"
        winners[family] = build(candidates()[best], full).fit(refit[FIELDS], refit[TARGET])
        result[family] = best
    selected = min(winners, key=lambda k: result["validation_mae"][k][result[k]])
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
