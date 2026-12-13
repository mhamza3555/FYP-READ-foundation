from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


# =========================================================
# SENTIMENT ANALYSIS SERVICE
# =========================================================

analyzer = SentimentIntensityAnalyzer()


# =========================================================
# CONSTRUCTIVE CRITICISM DETECTION
# =========================================================

IMPROVEMENT_PHRASES = [
    "more time",
    "needed more",
    "need more",
    "needs more",
    "should be improved",
    "would improve",
    "would help",
    "could improve",
    "could be improved",
    "not enough",
    "too short",
    "too fast",
    "more examples",
    "more practice",
    "more discussion",
    "more resources",
    "additional support",
    "follow-up support",
    "would benefit from",
    "room for improvement",
    "but more",
    "however",
    "although",
]


def detect_constructive_criticism(comment):
    """
    Detect possible suggestions for improvement using
    a rule-based keyword approach.

    This is a separate indicator from overall sentiment.
    """

    if not isinstance(comment, str) or not comment.strip():
        return False

    normalized_comment = comment.lower()

    return any(
        phrase in normalized_comment
        for phrase in IMPROVEMENT_PHRASES
    )


# =========================================================
# INDIVIDUAL COMMENT CLASSIFICATION
# =========================================================

def classify_comment(comment):
    """
    Classify overall comment sentiment using VADER.

    Returns:
        sentiment: Positive, Neutral, or Negative
        score: VADER compound sentiment score
        constructive_criticism: Boolean indicator
    """

    if not isinstance(comment, str) or not comment.strip():
        return {
            "sentiment": "Neutral",
            "score": 0.0,
            "constructive_criticism": False,
        }

    scores = analyzer.polarity_scores(comment)
    compound_score = scores["compound"]

    if compound_score >= 0.05:
        sentiment = "Positive"
    elif compound_score <= -0.05:
        sentiment = "Negative"
    else:
        sentiment = "Neutral"

    constructive_criticism = detect_constructive_criticism(
        comment
    )

    return {
        "sentiment": sentiment,
        "score": round(compound_score, 4),
        "constructive_criticism": constructive_criticism,
    }


# =========================================================
# ANALYZE ALL FEEDBACK COMMENTS
# =========================================================

def analyze_feedback_comments(comments):
    """
    Analyze participant comments and calculate sentiment
    statistics and constructive criticism statistics.
    """

    results = []

    for index, comment in enumerate(comments, start=1):

        # Ignore empty or missing comments.
        if not isinstance(comment, str) or not comment.strip():
            continue

        analysis = classify_comment(comment)

        results.append({
            "comment_id": index,
            "comment": comment.strip(),
            "sentiment": analysis["sentiment"],
            "sentiment_score": analysis["score"],
            "constructive_criticism": (
                analysis["constructive_criticism"]
            ),
        })

    total = len(results)

    positive = sum(
        item["sentiment"] == "Positive"
        for item in results
    )

    neutral = sum(
        item["sentiment"] == "Neutral"
        for item in results
    )

    negative = sum(
        item["sentiment"] == "Negative"
        for item in results
    )

    improvement_count = sum(
        item["constructive_criticism"]
        for item in results
    )

    def percentage(count):
        if total == 0:
            return 0.0

        return round((count / total) * 100, 2)

    return {
        "method": (
            "VADER sentiment analysis with rule-based "
            "constructive-criticism detection"
        ),
        "total_comments_analyzed": total,
        "positive_count": positive,
        "neutral_count": neutral,
        "negative_count": negative,
        "positive_percentage": percentage(positive),
        "neutral_percentage": percentage(neutral),
        "negative_percentage": percentage(negative),
        "constructive_criticism_count": improvement_count,
        "constructive_criticism_percentage": percentage(
            improvement_count
        ),
        "comments": results,
    }
