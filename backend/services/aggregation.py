
import pandas as pd


FEEDBACK_COLUMNS = [
    f"Feedback St #{number}"
    for number in range(1, 17)
]

COMMENT_COLUMN = "Comment"


def load_dataset(file_path):
    """Load a CSV dataset into a Pandas DataFrame."""
    return pd.read_csv(file_path)


def trainer_summary(df, trainer_column, score_column):
    """Calculate average performance for each trainer."""
    summary = (
        df.groupby(trainer_column)[score_column]
        .agg(["count", "mean"])
        .reset_index()
    )

    summary.columns = [
        trainer_column,
        "training_count",
        "average_score",
    ]

    return summary


def calculate_learning_gain(df):
    """Calculate learning gain from pre-test and post-test scores."""
    df = df.copy()
    df["learning_gain"] = df["posttest"] - df["pretest"]
    return df


def learning_gain_summary(df):
    """Calculate overall learning gain statistics."""
    return {
        "average_pretest": round(df["pretest"].mean(), 2),
        "average_posttest": round(df["posttest"].mean(), 2),
        "average_learning_gain": round(df["learning_gain"].mean(), 2),
        "highest_learning_gain": round(df["learning_gain"].max(), 2),
        "lowest_learning_gain": round(df["learning_gain"].min(), 2),
    }


def teaching_method_summary(df):
    """Calculate average learning gain for each teaching method."""
    summary = (
        df.groupby("teaching_method")["learning_gain"]
        .agg(["count", "mean"])
        .reset_index()
    )

    summary.columns = [
        "teaching_method",
        "student_count",
        "average_learning_gain",
    ]

    summary["average_learning_gain"] = summary[
        "average_learning_gain"
    ].round(2)

    return summary


def school_setting_summary(df):
    """Calculate average learning gain for each school setting."""
    summary = (
        df.groupby("school_setting")["learning_gain"]
        .agg(["count", "mean"])
        .reset_index()
    )

    summary.columns = [
        "school_setting",
        "student_count",
        "average_learning_gain",
    ]

    summary["average_learning_gain"] = summary[
        "average_learning_gain"
    ].round(2)

    return summary


def feedback_summary(df):
    """
    Summarize the actual READ Foundation feedback responses.

    Feedback answers use labels such as:
    5-Strongly Agree, 4-Agree, 3-Neutral,
    2-Disagree, and 1-Strongly Disagree.
    """

    available_columns = [
        column for column in FEEDBACK_COLUMNS
        if column in df.columns
    ]

    if not available_columns:
        raise ValueError("No feedback question columns were found.")

    responses = df[available_columns].copy()

    # Convert answers like "5-Strongly Agree" into numeric scores.
    numeric_responses = responses.apply(
        lambda column: pd.to_numeric(
            column.astype("string").str.extract(r"^\s*(\d+)")[0],
            errors="coerce",
        )
    )

    valid_scores = numeric_responses.stack()

    score_counts = {
        "strongly_agree": int((valid_scores == 5).sum()),
        "agree": int((valid_scores == 4).sum()),
        "neutral": int((valid_scores == 3).sum()),
        "disagree": int((valid_scores == 2).sum()),
        "strongly_disagree": int((valid_scores == 1).sum()),
    }

    total_responses = int(valid_scores.count())
    average_rating = (
        round(float(valid_scores.mean()), 2)
        if total_responses
        else None
    )

    positive_count = score_counts["strongly_agree"] + score_counts["agree"]
    neutral_count = score_counts["neutral"]
    negative_count = (
        score_counts["disagree"] + score_counts["strongly_disagree"]
    )

    def percentage(count):
        return round(count / total_responses * 100, 2) if total_responses else 0

    comments = []
    if COMMENT_COLUMN in df.columns:
        comments = [
            str(comment).strip()
            for comment in df[COMMENT_COLUMN].dropna()
            if str(comment).strip()
        ]

    question_summaries = []

    for column in available_columns:
        scores = numeric_responses[column].dropna()

        question_summaries.append({
            "question": column,
            "response_count": int(scores.count()),
            "average_score": (
                round(float(scores.mean()), 2)
                if not scores.empty
                else None
            ),
        })

    question_summaries.sort(
        key=lambda item: (
            item["average_score"] is None,
            item["average_score"] if item["average_score"] is not None else 0,
        ),
        reverse=True,
    )

    return {
        "participants": int(len(df)),
        "feedback_questions": len(available_columns),
        "total_responses": total_responses,
        "average_rating": average_rating,
        "rating_scale": "1 to 5",
        "response_counts": score_counts,
        "positive_percentage": percentage(positive_count),
        "neutral_percentage": percentage(neutral_count),
        "negative_percentage": percentage(negative_count),
        "comments_count": len(comments),
        "comments": comments,
        "question_summaries": question_summaries,
    }
