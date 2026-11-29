"""Model training logic, shared by ml/train.py and the admin "Retrain" feature.

Django imports are kept inside the functions that use the database, so that
ml/train.py can import this module and run from the command line without
setting up Django.
"""

import io
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import accuracy_score, mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

BASE_DIR = Path(__file__).resolve().parent.parent
BASE_DATASET_PATH = BASE_DIR / "data" / "student-por.csv"

FEATURES = [
    "age", "sex", "studytime", "traveltime", "failures", "absences",
    "G1", "G2", "higher", "internet", "schoolsup", "famsup",
    "activities", "goout", "health",
]
TARGET = "G3"
REQUIRED_COLUMNS = FEATURES + [TARGET]
YES_NO_COLUMNS = ["higher", "internet", "schoolsup", "famsup", "activities"]
RANDOM_STATE = 42
TEST_SIZE = 0.2

# Valid (min, max) ranges for numeric columns in a dataset file.
NUMERIC_RANGES = {
    "age": (15, 30),
    "studytime": (1, 4),
    "traveltime": (1, 4),
    "failures": (0, 3),
    "absences": (0, 93),
    "G1": (0, 20),
    "G2": (0, 20),
    "G3": (0, 20),
    "goout": (1, 5),
    "health": (1, 5),
}
# Grades may have decimals (e.g. converted from percentages); other columns are whole numbers.
DECIMAL_COLUMNS = {"G1", "G2", "G3"}
MAX_ROWS_LISTED = 5


class DatasetError(ValueError):
    """A dataset could not be used. `problems` is a list of readable messages."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__(" ".join(self.problems))


def grade_to_category(g3):
    if g3 >= 12:
        return "Pass"
    if g3 >= 10:
        return "At Risk"
    return "Fail"


def _describe_rows(index):
    rows = [str(i + 1) for i in index[:MAX_ROWS_LISTED]]
    extra = len(index) - MAX_ROWS_LISTED
    label = "data row" if len(index) == 1 else "data rows"
    text = ", ".join(rows)
    return f"{label} {text} and {extra} more" if extra > 0 else f"{label} {text}"


def parse_dataset(text):
    """Parse and validate CSV text in the UCI column format.

    Accepts semicolon- or comma-separated files. Returns a DataFrame with the
    15 feature columns plus G3, all numeric. Raises DatasetError listing every
    problem found.
    """
    text = text.lstrip("﻿")
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise DatasetError(["The file is empty."])

    header = lines[0]
    sep = ";" if header.count(";") >= header.count(",") else ","
    try:
        df = pd.read_csv(
            io.StringIO(text), sep=sep, dtype=str, keep_default_na=False,
            skipinitialspace=True,
        )
    except (pd.errors.ParserError, ValueError) as error:
        raise DatasetError([f"The file could not be read as CSV ({error})."])

    df.columns = [str(column).strip().strip('"') for column in df.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise DatasetError([f"Missing required columns: {', '.join(missing)}."])
    df = df.reset_index(drop=True)
    if df.empty:
        raise DatasetError(["The file has no data rows."])

    problems = []
    clean = pd.DataFrame(index=df.index)
    for column in REQUIRED_COLUMNS:
        raw = df[column].astype(str).str.strip().str.strip('"').str.strip()
        if column == "sex":
            values = raw.str.upper().map({"M": 1, "F": 0, "1": 1, "0": 0})
            bad = values.isna()
            rule = "must be M or F"
        elif column in YES_NO_COLUMNS:
            values = raw.str.lower().map({"yes": 1, "no": 0, "1": 1, "0": 0})
            bad = values.isna()
            rule = "must be yes or no"
        else:
            values = pd.to_numeric(raw, errors="coerce")
            low, high = NUMERIC_RANGES[column]
            bad = values.isna() | (values < low) | (values > high)
            if column in DECIMAL_COLUMNS:
                rule = f"must be a number from {low} to {high}"
            else:
                bad |= values % 1 != 0
                rule = f"must be a whole number from {low} to {high}"
        if bad.any():
            problems.append(f"{column} {rule} ({_describe_rows(list(df.index[bad]))}).")
        clean[column] = values

    if problems:
        raise DatasetError(problems)
    return clean[REQUIRED_COLUMNS].astype(float)


def load_base_dataset():
    """The UCI dataset (data/student-por.csv), cleaned."""
    return parse_dataset(BASE_DATASET_PATH.read_text())


def fit_models(df):
    """Train and compare all models on `df` (FEATURES + G3).

    Returns a dict with the best classifier and regressor, the category counts
    and `info` (the model_info structure).
    """
    X = df[FEATURES]
    y_class = df[TARGET].apply(grade_to_category)
    y_reg = df[TARGET]

    X_train, X_test, yc_train, yc_test, yr_train, yr_test = train_test_split(
        X, y_class, y_reg,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y_class,
    )

    classifiers = {
        "Random Forest": RandomForestClassifier(random_state=RANDOM_STATE),
        "Decision Tree": DecisionTreeClassifier(max_depth=5, random_state=RANDOM_STATE),
        "Logistic Regression": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1000)
        ),
    }
    classification_results = {}
    for name, model in classifiers.items():
        model.fit(X_train, yc_train)
        accuracy = accuracy_score(yc_test, model.predict(X_test))
        classification_results[name] = {"accuracy": round(float(accuracy), 4)}
    best_classifier = max(
        classification_results, key=lambda n: classification_results[n]["accuracy"]
    )

    regressors = {
        "Random Forest": RandomForestRegressor(random_state=RANDOM_STATE),
        "Decision Tree": DecisionTreeRegressor(max_depth=5, random_state=RANDOM_STATE),
        "Linear Regression": make_pipeline(StandardScaler(), LinearRegression()),
    }
    regression_results = {}
    for name, model in regressors.items():
        model.fit(X_train, yr_train)
        predictions = model.predict(X_test)
        regression_results[name] = {
            "mae": round(float(mean_absolute_error(yr_test, predictions)), 4),
            "r2": round(float(r2_score(yr_test, predictions)), 4),
        }
    best_regressor = min(regression_results, key=lambda n: regression_results[n]["mae"])

    feature_importance = sorted(
        (
            {"feature": feature, "importance": round(float(importance), 4)}
            for feature, importance in zip(
                FEATURES, classifiers["Random Forest"].feature_importances_
            )
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )

    info = {
        "features": FEATURES,
        "best_classifier": best_classifier,
        "best_regressor": best_regressor,
        "classification_results": classification_results,
        "regression_results": regression_results,
        "feature_importance": feature_importance,
        "rows_used": len(df),
    }
    return {
        "classifier": classifiers[best_classifier],
        "regressor": regressors[best_regressor],
        "info": info,
        "category_counts": {k: int(v) for k, v in y_class.value_counts().items()},
    }


def build_training_data(include_real_results=False, include_uploads=True):
    """Combine the base dataset with uploads and real results.

    Returns (DataFrame, notes describing the sources, number of real-result rows).
    """
    from .models import ActualResult, DatasetUpload
    from .services import profile_feature_values

    base = load_base_dataset()
    frames = [base]
    notes = [f"Base dataset: {len(base)} rows."]

    if include_uploads:
        upload_rows = 0
        uploads = DatasetUpload.objects.filter(is_included=True).order_by("created_at")
        for upload in uploads:
            try:
                data = parse_dataset(upload.content)
            except DatasetError as error:
                raise DatasetError(
                    [f'Uploaded dataset "{upload.name}": {p}' for p in error.problems]
                )
            frames.append(data)
            upload_rows += len(data)
        notes.append(f"Uploaded datasets: {len(uploads)} ({upload_rows} rows).")

    real_rows = 0
    if include_real_results:
        rows = []
        for result in ActualResult.objects.select_related("student"):
            values = profile_feature_values(result.student)
            values[TARGET] = result.final_score / 5
            rows.append(values)
        if rows:
            frames.append(pd.DataFrame(rows)[REQUIRED_COLUMNS].astype(float))
        real_rows = len(rows)
        notes.append(f"Real results from lecturers: {real_rows} rows.")

    return pd.concat(frames, ignore_index=True), " ".join(notes), real_rows


def _to_bytes(model):
    buffer = io.BytesIO()
    joblib.dump(model, buffer)
    return buffer.getvalue()


def train_models(include_real_results=False, include_uploads=True, trained_by=None):
    """Retrain, save the result as the active TrainingRun and reload the models."""
    from .models import TrainingRun
    from .services import reload_models

    df, notes, real_rows = build_training_data(include_real_results, include_uploads)
    result = fit_models(df)
    info = result["info"]
    best_classifier = info["best_classifier"]
    best_regressor = info["best_regressor"]

    run = TrainingRun.objects.create(
        trained_by=trained_by,
        classifier_name=best_classifier,
        regressor_name=best_regressor,
        accuracy=info["classification_results"][best_classifier]["accuracy"],
        mae=info["regression_results"][best_regressor]["mae"],
        r2=info["regression_results"][best_regressor]["r2"],
        rows_used=len(df),
        includes_real_results=real_rows > 0,
        is_active=True,
        classifier_file=_to_bytes(result["classifier"]),
        regressor_file=_to_bytes(result["regressor"]),
        model_info=info,
        notes=notes,
    )
    reload_models()
    return run
