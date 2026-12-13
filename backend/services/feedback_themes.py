
import re
from collections import Counter


# =========================================================
# FEEDBACK THEME DEFINITIONS
# =========================================================

THEME_KEYWORDS = {
    "Teaching Methods": [
        "teaching method",
        "teaching methods",
        "teaching strategies",
        "lesson planning",
        "explanation",
        "explained",
        "examples",
        "practical activities",
        "activities",
        "classroom teaching",
    ],
    "Training Duration": [
        "duration",
        "short",
        "more time",
        "time for practice",
        "slower pace",
        "pace",
        "topics covered",
        "discussion",
    ],
    "Classroom Resources": [
        "classroom resources",
        "resources",
        "teaching materials",
        "materials",
        "classroom",
        "learning materials",
    ],
    "Follow-up Support": [
        "follow-up",
        "follow up",
        "support",
        "guidance",
        "continued support",
        "after training",
    ],
    "Participant Engagement": [
        "participation",
        "interactive",
        "interaction",
        "engaging",
        "engagement",
        "questions",
        "discussion",
    ],
    "Training Content": [
        "training content",
        "content",
        "topics",
        "relevant",
        "informative",
        "professional development",
        "training session",
    ],
}


# =========================================================
# TEXT NORMALIZATION
# =========================================================

def normalize_text(text):
    """Normalize a comment for keyword matching."""

    if not isinstance(text, str):
        return ""

    text = text.lower()
    text = re.sub(r"[^a-z0-9\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


# =========================================================
# SINGLE-COMMENT THEME EXTRACTION
# =========================================================

def extract_comment_themes(comment):
    """
    Return every theme whose keywords occur in a comment.

    A comment may belong to multiple themes.
    """

    normalized_comment = normalize_text(comment)

    if not normalized_comment:
        return []

    matched_themes = []

    for theme, keywords in THEME_KEYWORDS.items():
        for keyword in keywords:
            normalized_keyword = normalize_text(keyword)

            pattern = (
                r"(?<![a-z0-9])"
                + re.escape(normalized_keyword)
                + r"(?![a-z0-9])"
            )

            if re.search(pattern, normalized_comment):
                matched_themes.append(theme)
                break

    return matched_themes


# =========================================================
# DATASET-WIDE THEME ANALYSIS
# =========================================================

def analyze_feedback_themes(comments):
    """
    Analyze participant comments and summarize recurring themes.
    Each comment is counted at most once per theme.
    """

    analyzed_comments = []
    theme_counts = Counter()

    for index, comment in enumerate(comments, start=1):
        if not isinstance(comment, str) or not comment.strip():
            continue

        matched_themes = extract_comment_themes(comment)

        for theme in matched_themes:
            theme_counts[theme] += 1

        analyzed_comments.append({
            "comment_id": index,
            "comment": comment.strip(),
            "themes": matched_themes,
        })

    total_comments = len(analyzed_comments)

    theme_summaries = []

    for theme, count in theme_counts.most_common():
        percentage = (
            round(count / total_comments * 100, 2)
            if total_comments
            else 0.0
        )

        theme_summaries.append({
            "theme": theme,
            "comment_count": count,
            "percentage_of_comments": percentage,
        })

    return {
        "method": "Keyword-based theme extraction",
        "total_comments_analyzed": total_comments,
        "comments_with_themes": sum(
            bool(item["themes"])
            for item in analyzed_comments
        ),
        "comments_without_themes": sum(
            not item["themes"]
            for item in analyzed_comments
        ),
        "theme_count": len(theme_summaries),
        "theme_summaries": theme_summaries,
        "comments": analyzed_comments,
    }
