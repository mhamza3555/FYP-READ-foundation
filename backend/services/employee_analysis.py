import pandas as pd


DATASET_PATH = "data/Extended_Employee_Performance_and_Productivity_Data.csv"


def load_employee_dataset():
    """
    Load the employee performance dataset.
    """
    return pd.read_csv(DATASET_PATH)


def employee_summary(df):
    """
    Calculate overall employee performance statistics.
    """

    return {
        "employee_count": int(len(df)),
        "average_performance_score": round(
            df["Performance_Score"].mean(), 2
        ),
        "average_training_hours": round(
            df["Training_Hours"].mean(), 2
        ),
        "average_satisfaction_score": round(
            df["Employee_Satisfaction_Score"].mean(), 2
        ),
        "average_projects_handled": round(
            df["Projects_Handled"].mean(), 2
        ),
    }


def department_performance(df):
    """
    Calculate average performance score for each department.
    """

    summary = (
        df.groupby("Department")["Performance_Score"]
        .mean()
        .round(2)
        .reset_index()
    )

    summary.columns = [
        "department",
        "average_performance_score",
    ]

    return summary


def training_performance(df):
    """
    Calculate average performance for different
    training-hour groups.
    """

    df = df.copy()

    df["training_group"] = pd.cut(
        df["Training_Hours"],
        bins=[-1, 20, 40, 60, 80, float("inf")],
        labels=[
            "0-20",
            "21-40",
            "41-60",
            "61-80",
            "80+",
        ],
    )

    summary = (
        df.groupby("training_group", observed=False)["Performance_Score"]
        .agg(["count", "mean"])
        .round(2)
        .reset_index()
    )

    summary.columns = [
        "training_group",
        "employee_count",
        "average_performance_score",
    ]

    return summary


def training_satisfaction(df):
    """
    Calculate average satisfaction for different
    training-hour groups.
    """

    df = df.copy()

    df["training_group"] = pd.cut(
        df["Training_Hours"],
        bins=[-1, 20, 40, 60, 80, float("inf")],
        labels=[
            "0-20",
            "21-40",
            "41-60",
            "61-80",
            "80+",
        ],
    )

    summary = (
        df.groupby("training_group", observed=False)[
            "Employee_Satisfaction_Score"
        ]
        .agg(["count", "mean"])
        .round(2)
        .reset_index()
    )

    summary.columns = [
        "training_group",
        "employee_count",
        "average_satisfaction_score",
    ]

    return summary