
import pandas as pd


DATASET_PATH = "data/read_foundation/read_foundation_master.csv"


def load_read_dataset():
    """Load the combined READ Foundation participant dataset."""
    return pd.read_csv(DATASET_PATH)


def learning_gain_summary(df):
    """Summarize pre-test and post-test learning gains."""

    pre = df["Pre Assessment Score (Obtained Marks)"]
    post = df["Post Assessment Score (Obtained Marks)"]
    gain = post - pre

    return {
        "total_participants": int(len(df)),
        "average_pretest": round(float(pre.mean()), 2),
        "average_posttest": round(float(post.mean()), 2),
        "average_learning_gain": round(float(gain.mean()), 2),
        "highest_learning_gain": int(gain.max()),
        "lowest_learning_gain": int(gain.min()),
        "participants_improved": int((gain > 0).sum()),
        "participants_unchanged": int((gain == 0).sum()),
        "participants_decreased": int((gain < 0).sum()),
    }


def district_summary(df):
    """Calculate learning gain by district."""

    data = df.copy()
    data["learning_gain"] = (
        data["Post Assessment Score (Obtained Marks)"]
        - data["Pre Assessment Score (Obtained Marks)"]
    )

    summary = (
        data.groupby("District")
        .agg(
            participants=("District", "size"),
            average_pretest=(
                "Pre Assessment Score (Obtained Marks)", "mean"
            ),
            average_posttest=(
                "Post Assessment Score (Obtained Marks)", "mean"
            ),
            average_learning_gain=("learning_gain", "mean"),
        )
        .round(2)
        .reset_index()
    )

    return summary.rename(
        columns={
            "District": "district",
            "participants": "participant_count",
        }
    ).to_dict(orient="records")


def attendance_summary(df):
    """Summarize attendance categories across three training days."""

    attendance_columns = [
        "Day 1 Attendance",
        "Day 2 Attendance",
        "Day 3 Attendance",
    ]

    attendance = df[attendance_columns]
    total = int(attendance.size)

    present = int(attendance.eq("Present").sum().sum())
    late = int(attendance.eq("Late").sum().sum())
    absent = int(attendance.eq("Absent").sum().sum())
    leave = int(attendance.eq("Leave").sum().sum())

    return {
        "participants": int(len(df)),
        "training_days": len(attendance_columns),
        "total_attendance_entries": total,
        "present": present,
        "late": late,
        "absent": absent,
        "leave": leave,
        "present_only_rate_percent": round(present / total * 100, 2),
        "present_or_late_rate_percent": round(
            (present + late) / total * 100, 2
        ),
    }
