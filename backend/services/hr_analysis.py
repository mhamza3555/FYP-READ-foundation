import pandas as pd


DATASET_PATH = "data/WA_Fn-UseC_-HR-Employee-Attrition.csv"


def load_hr_dataset():
    """
    Load the HR employee attrition dataset.
    """
    return pd.read_csv(DATASET_PATH)


def hr_summary(df):
    """
    Calculate overall HR and attrition statistics.
    """

    total_employees = len(df)

    resigned = (df["Attrition"] == "Yes").sum()

    attrition_rate = (resigned / total_employees) * 100

    training_by_status = (
        df.groupby("Attrition")["TrainingTimesLastYear"]
        .mean()
        .round(2)
    )

    satisfaction_by_status = (
        df.groupby("Attrition")["JobSatisfaction"]
        .mean()
        .round(2)
    )

    return {
        "total_employees": int(total_employees),

        "resigned_employees": int(resigned),

        "attrition_rate": round(attrition_rate, 2),

        "average_training_sessions": {
            "stayed": float(training_by_status.get("No", 0)),
            "resigned": float(training_by_status.get("Yes", 0)),
        },

        "average_job_satisfaction": {
            "stayed": float(satisfaction_by_status.get("No", 0)),
            "resigned": float(satisfaction_by_status.get("Yes", 0)),
        },
    }


def department_attrition(df):
    """
    Calculate attrition rate for each department.
    """

    summary = (
        df.groupby("Department")["Attrition"]
        .apply(lambda x: (x == "Yes").mean() * 100)
        .round(2)
        .reset_index()
    )

    summary.columns = [
        "department",
        "attrition_rate",
    ]

    return summary