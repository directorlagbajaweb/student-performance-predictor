"""Prediction engine: loads the trained models and creates predictions."""

import io
import json
import threading

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.db import DatabaseError

from .models import Prediction, TrainingRun

ML_DIR = settings.BASE_DIR / "ml"
CLASSIFIER_PATH = ML_DIR / "classifier.joblib"
REGRESSOR_PATH = ML_DIR / "regressor.joblib"
MODEL_INFO_PATH = ML_DIR / "model_info.json"

YES_NO_FIELDS = ["higher", "internet", "schoolsup", "famsup", "activities"]
TOP_N_FACTORS = 3

# Category bands for the predicted score (percentage).
PASS_THRESHOLD = 60  # 60 and above = Pass
AT_RISK_THRESHOLD = 50  # 50 to below 60 = At Risk; below 50 = Fail

_models = None
_lock = threading.Lock()


def _active_run_id():
    """ID of the active TrainingRun that has stored models, or None."""
    try:
        return (
            TrainingRun.objects.filter(
                is_active=True,
                classifier_file__isnull=False,
                regressor_file__isnull=False,
            )
            .values_list("pk", flat=True)
            .first()
        )
    except DatabaseError:
        # e.g. migrations not applied yet: fall back to the files in ml/.
        return None


def _load(run_id):
    if run_id is not None:
        run = TrainingRun.objects.get(pk=run_id)
        return {
            "classifier": joblib.load(io.BytesIO(bytes(run.classifier_file))),
            "regressor": joblib.load(io.BytesIO(bytes(run.regressor_file))),
            "info": run.model_info,
            "run_id": run_id,
        }
    with open(MODEL_INFO_PATH) as f:
        model_info = json.load(f)
    return {
        "classifier": joblib.load(CLASSIFIER_PATH),
        "regressor": joblib.load(REGRESSOR_PATH),
        "info": model_info,
        "run_id": None,
    }


def get_models():
    """Return the cached models for the active TrainingRun (or the ml/ files).

    The active run is checked on every call (one small query), so every worker
    process picks up a retrained or rolled-back model, not just the one that
    called reload_models().
    """
    global _models
    run_id = _active_run_id()
    if _models is None or _models["run_id"] != run_id:
        with _lock:
            if _models is None or _models["run_id"] != run_id:
                _models = _load(run_id)
    return _models


def reload_models():
    """Clear the model cache; the next get_models() call loads them again."""
    global _models
    with _lock:
        _models = None


def profile_feature_values(profile):
    """A StudentProfile's values as model features (0-20 grades, 1/0 flags)."""
    values = {
        "age": profile.age,
        "sex": 1 if profile.sex == "M" else 0,
        "studytime": profile.studytime,
        "traveltime": profile.traveltime,
        "failures": profile.failures,
        "absences": profile.absences,
        "G1": profile.test1_score / 5,
        "G2": profile.test2_score / 5,
        "goout": profile.goout,
        "health": profile.health,
    }
    for field in YES_NO_FIELDS:
        values[field] = 1 if getattr(profile, field) else 0
    return values


def build_features(profile, models=None):
    """Return a one-row DataFrame in the exact feature order the models expect."""
    models = models or get_models()
    values = profile_feature_values(profile)
    features = models["info"]["features"]
    return pd.DataFrame([[values[name] for name in features]], columns=features)


def _importance_lookup(models=None):
    info = (models or get_models())["info"]
    return {item["feature"]: item["importance"] for item in info.get("feature_importance", [])}


def get_factors(profile, models=None):
    """Rule-based risk and strength factors, sorted by feature importance.

    Returns up to 3 risks followed by up to 3 strengths.
    """
    low_test = profile.test1_score < 50 or profile.test2_score < 50
    risks = []
    strengths = []

    def risk(feature, label, tip):
        risks.append({"feature": feature, "label": label, "type": "risk", "tip": tip})

    def strength(feature, label):
        strengths.append({"feature": feature, "label": label, "type": "strength"})

    # Risks
    if profile.absences > 10:
        risk("absences", f"High absences ({profile.absences} classes missed)",
             "Attend more classes. Missing classes is strongly linked to lower final grades.")
    if profile.failures >= 1:
        risk("failures", f"Past failed courses ({profile.get_failures_display()})",
             "Revisit topics from courses you failed before, as gaps in earlier material can carry over.")
    if profile.studytime == 1:
        risk("studytime", "Low weekly study time (less than 2 hours)",
             "Set aside regular study time each week. Even 2 to 5 hours makes a clear difference.")
    if low_test:
        risk("test_scores", "Test score below 50%",
             "Review your test mistakes and ask your lecturer about the topics you found hardest.")
    if profile.goout >= 4:
        risk("goout", "Going out with friends often",
             "Balance social time with study, especially in the weeks before tests and exams.")
    if not profile.higher:
        risk("higher", "Not planning further education",
             "Set a clear goal for after graduation. Students with a goal tend to stay more motivated.")
    if not profile.internet:
        risk("internet", "No internet access at home",
             "Use the library or campus internet to access learning materials and course updates.")
    if profile.health <= 2:
        risk("health", "Poor health",
             "Look after your health and visit the campus clinic if you need support.")
    if profile.traveltime >= 3:
        risk("traveltime", "Long travel time to school",
             "Use your travel time to review notes, or plan your day so travelling doesn't cut into study time.")
    if not profile.schoolsup and low_test:
        risk("schoolsup", "No extra school support while test scores are low",
             "Ask about tutorials, extra classes or study groups offered by your department.")

    # Strengths
    if profile.absences <= 3:
        strength("absences", "Excellent class attendance")
    if profile.failures == 0:
        strength("failures", "No past failed courses")
    if profile.studytime >= 3:
        strength("studytime", f"Good weekly study time ({profile.get_studytime_display()})")
    if profile.test1_score >= 70 and profile.test2_score >= 70:
        strength("test_scores", "Strong test scores (70% and above)")
    if profile.higher:
        strength("higher", "Plans to pursue further education")
    if profile.activities:
        strength("activities", "Takes part in extracurricular activities")

    importance = _importance_lookup(models)

    def sort_key(factor):
        if factor["feature"] == "test_scores":
            return max(importance.get("G1", 0), importance.get("G2", 0))
        return importance.get(factor["feature"], 0)

    risks.sort(key=sort_key, reverse=True)
    strengths.sort(key=sort_key, reverse=True)
    return risks[:TOP_N_FACTORS] + strengths[:TOP_N_FACTORS]


def category_for_score(score):
    """Map a predicted score (percentage) to its category band."""
    if score >= PASS_THRESHOLD:
        return Prediction.Category.PASS.value
    if score >= AT_RISK_THRESHOLD:
        return Prediction.Category.AT_RISK.value
    return Prediction.Category.FAIL.value


def make_prediction(profile):
    """Predict score and category for a student and save a Prediction record."""
    models = get_models()
    X = build_features(profile, models)

    g3 = float(models["regressor"].predict(X)[0])
    score = round(float(np.clip(g3 * 5, 0, 100)), 1)

    category = category_for_score(score)

    # Confidence = the classifier's probability for the score-based category.
    classifier = models["classifier"]
    probabilities = dict(zip(classifier.classes_, classifier.predict_proba(X)[0]))
    confidence = round(float(probabilities.get(category, 0.0)) * 100, 1)

    return Prediction.objects.create(
        student=profile,
        predicted_score=score,
        predicted_category=category,
        confidence=confidence,
        top_factors=get_factors(profile, models),
        classifier_name=models["info"]["best_classifier"],
        regressor_name=models["info"]["best_regressor"],
    )
