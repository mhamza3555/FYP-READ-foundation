
import pandas as pd


FEEDBACK_COLUMNS = [
    f"Feedback St #{number}"
    for number in range(1, 17)
]

COMMENT_COLUMN = "Comment"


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
