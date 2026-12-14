from sklearn.preprocessing import LabelEncoder
from xgboost import XGBClassifier


class EncodedXGBClassifier:
    """XGBoost classifier that exposes the original text labels."""

    def __init__(self, random_state=42):
        self.random_state = random_state

    def fit(self, X, y):
        self.label_encoder_ = LabelEncoder()
        encoded_y = self.label_encoder_.fit_transform(y)
        self.model_ = XGBClassifier(random_state=self.random_state)
        self.model_.fit(X, encoded_y)
        self.classes_ = self.label_encoder_.classes_
        return self

    def predict(self, X):
        encoded_predictions = self.model_.predict(X).astype(int)
        return self.label_encoder_.inverse_transform(encoded_predictions)

    def predict_proba(self, X):
        return self.model_.predict_proba(X)
