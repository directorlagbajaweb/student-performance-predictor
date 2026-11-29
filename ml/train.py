"""Train the models from data/student-por.csv and save them in the ml/ folder.

Usage (from any folder):  python ml/train.py

The training logic lives in predictions/training.py and is shared with the
admin "Retrain" feature. This script only uses the base dataset and saves
the result to files; it does not need Django or the database.
"""

import json
import sys
from pathlib import Path

import joblib

ML_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ML_DIR.parent))

from predictions.training import FEATURES, fit_models, load_base_dataset  # noqa: E402


def main():
    df = load_base_dataset()
    print(f"Dataset size: {len(df)} rows, {len(FEATURES)} features")

    result = fit_models(df)
    info = result["info"]

    print("Category counts:")
    for category, count in result["category_counts"].items():
        print(f"  {category}: {count}")

    print("\nClassification results (accuracy):")
    for name, scores in info["classification_results"].items():
        print(f"  {name}: {scores['accuracy']:.4f}")

    print("\nRegression results:")
    for name, scores in info["regression_results"].items():
        print(f"  {name}: MAE={scores['mae']:.4f}, R2={scores['r2']:.4f}")

    classifier_path = ML_DIR / "classifier.joblib"
    regressor_path = ML_DIR / "regressor.joblib"
    info_path = ML_DIR / "model_info.json"

    joblib.dump(result["classifier"], classifier_path)
    joblib.dump(result["regressor"], regressor_path)
    with open(info_path, "w") as f:
        json.dump(info, f, indent=2)

    print("\nSaved models:")
    print(f"  Classifier: {info['best_classifier']} -> {classifier_path}")
    print(f"  Regressor:  {info['best_regressor']} -> {regressor_path}")
    print(f"  Model info: {info_path}")


if __name__ == "__main__":
    main()
