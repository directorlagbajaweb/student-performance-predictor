PASS_THRESHOLD = 60
AT_RISK_THRESHOLD = 50


def category_for_score(score):
    """Map a predicted percentage score to its category band."""
    if score >= PASS_THRESHOLD:
        return "Pass"
    if score >= AT_RISK_THRESHOLD:
        return "At Risk"
    return "Fail"
