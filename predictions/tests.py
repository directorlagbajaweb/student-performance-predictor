from django.test import TestCase
import io

import joblib
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from accounts.models import User

from .categories import category_for_score as shared_category_for_score
from .models import ActualResult, LecturerProfile, Prediction, StudentProfile, TrainingRun
from .services import (
    AT_RISK_THRESHOLD,
    PASS_THRESHOLD,
    build_features,
    category_for_score,
    get_factors,
    get_models,
    make_prediction,
)
from .training import FEATURES, fit_models, grade_to_category, load_base_dataset, train_models
from .xgboost_classifier import EncodedXGBClassifier

PASSWORD = "Str0ng-pass-123"


def make_student(username="student", **details):
    user = User.objects.create_user(
        username, password=PASSWORD, first_name="Ade", last_name="Bello",
        role=User.Role.STUDENT,
    )
    values = {
        "age": 20, "sex": "M", "studytime": 2, "traveltime": 1, "failures": 0,
        "absences": 2, "test1_score": 60, "test2_score": 70, "higher": True,
        "internet": False, "schoolsup": False, "famsup": True, "activities": True,
        "goout": 3, "health": 4,
    }
    values.update(details)
    return StudentProfile.objects.create(
        user=user, matric_number=f"M-{username}", department="Computer Science",
        level=200, **values,
    )


def make_lecturer(username="lecturer"):
    user = User.objects.create_user(
        username, password=PASSWORD, role=User.Role.LECTURER, is_approved=True
    )
    LecturerProfile.objects.create(
        user=user, staff_id=f"S-{username}", department="Computer Science"
    )
    return user


def make_admin(username="admin"):
    return User.objects.create_user(
        username, password=PASSWORD, role=User.Role.ADMIN, is_approved=True
    )


def expected_category(score):
    if score >= PASS_THRESHOLD:
        return "Pass"
    if score >= AT_RISK_THRESHOLD:
        return "At Risk"
    return "Fail"


class ModelComparisonTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.result = fit_models(load_base_dataset())

    def test_all_five_models_of_each_type_are_compared(self):
        info = self.result["info"]
        classifier_names = {
            "Random Forest", "Decision Tree", "Logistic Regression", "SVM", "XGBoost"
        }
        regressor_names = {
            "Random Forest", "Decision Tree", "Linear Regression", "SVM", "XGBoost"
        }
        self.assertEqual(set(info["classification_results"]), classifier_names)
        self.assertEqual(set(info["regression_results"]), regressor_names)
        classifier_metrics = {
            "accuracy", "risk_f1", "macro_f1", "at_risk_recall", "fail_recall"
        }
        regressor_metrics = {
            "mae", "r2", "accuracy", "risk_f1", "macro_f1",
            "at_risk_recall", "fail_recall",
        }
        for metrics in info["classification_results"].values():
            self.assertTrue(classifier_metrics.issubset(metrics))
        for metrics in info["regression_results"].values():
            self.assertTrue(regressor_metrics.issubset(metrics))

    def test_classifier_is_chosen_by_risk_f1_then_accuracy(self):
        results = self.result["info"]["classification_results"]
        expected = max(
            results, key=lambda name: (results[name]["risk_f1"], results[name]["accuracy"])
        )
        self.assertEqual(self.result["info"]["best_classifier"], expected)

    def test_regressor_is_chosen_by_banded_risk_f1_then_lower_mae(self):
        results = self.result["info"]["regression_results"]
        expected = max(
            results, key=lambda name: (results[name]["risk_f1"], -results[name]["mae"])
        )
        self.assertEqual(self.result["info"]["best_regressor"], expected)

    def test_saved_xgboost_classifier_loads_and_returns_category_confidence(self):
        data = load_base_dataset()
        X = data[FEATURES]
        y = data["G3"].apply(grade_to_category)
        classifier = EncodedXGBClassifier(random_state=42).fit(X, y)

        model_bytes = io.BytesIO()
        joblib.dump(classifier, model_bytes)
        model_bytes.seek(0)
        loaded = joblib.load(model_bytes)

        sample = X.iloc[:1]
        predicted_category = loaded.predict(sample)[0]
        probabilities = dict(zip(loaded.classes_, loaded.predict_proba(sample)[0]))
        confidence = round(float(probabilities[predicted_category]) * 100, 1)
        self.assertIn(predicted_category, {"Pass", "At Risk", "Fail"})
        self.assertGreater(confidence, 0)
        self.assertEqual(list(loaded.classes_), list(loaded.label_encoder_.classes_))

    def test_training_categories_reuse_prediction_score_bands(self):
        for score in (0, 49.9, 50, 59.9, 60, 100):
            with self.subTest(score=score):
                self.assertEqual(
                    grade_to_category(score / 5),
                    shared_category_for_score(score),
                )


class BuildFeaturesTests(TestCase):
    def test_columns_in_model_order_with_converted_values(self):
        profile = make_student(sex="M", test1_score=60, test2_score=75, internet=False)
        df = build_features(profile)

        self.assertEqual(list(df.columns), get_models()["info"]["features"])
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertEqual(row["sex"], 1)
        self.assertEqual(row["G1"], 12)    # 60% / 5
        self.assertEqual(row["G2"], 15)    # 75% / 5
        self.assertEqual(row["higher"], 1)
        self.assertEqual(row["internet"], 0)
        self.assertEqual(row["absences"], 2)
        self.assertEqual(row["age"], 20)

    def test_female_is_zero(self):
        self.assertEqual(build_features(make_student(sex="F")).iloc[0]["sex"], 0)


class MakePredictionTests(TestCase):
    def test_saves_prediction_with_valid_score_and_matching_category(self):
        cases = {
            "weak": dict(test1_score=20, test2_score=25, absences=30, failures=3, studytime=1),
            "average": dict(test1_score=52, test2_score=55),
            "strong": dict(test1_score=90, test2_score=95, studytime=4),
        }
        for name, details in cases.items():
            with self.subTest(name):
                profile = make_student(username=name, **details)
                prediction = make_prediction(profile)

                prediction.refresh_from_db()
                self.assertEqual(prediction.student, profile)
                self.assertGreaterEqual(prediction.predicted_score, 0)
                self.assertLessEqual(prediction.predicted_score, 100)
                self.assertEqual(
                    prediction.predicted_category, expected_category(prediction.predicted_score)
                )
                self.assertGreaterEqual(prediction.confidence, 0)
                self.assertLessEqual(prediction.confidence, 100)
                self.assertTrue(prediction.classifier_name)
                self.assertTrue(prediction.regressor_name)
                self.assertIsInstance(prediction.top_factors, list)

    def test_weak_and_strong_students_land_in_different_bands(self):
        weak = make_prediction(make_student("weak", test1_score=15, test2_score=20, failures=3))
        strong = make_prediction(make_student("strong", test1_score=95, test2_score=95))
        self.assertEqual(weak.predicted_category, "Fail")
        self.assertEqual(strong.predicted_category, "Pass")

    def test_category_band_boundaries(self):
        self.assertEqual(category_for_score(49.9), "Fail")
        self.assertEqual(category_for_score(50), "At Risk")
        self.assertEqual(category_for_score(59.9), "At Risk")
        self.assertEqual(category_for_score(60), "Pass")


class GetFactorsTests(TestCase):
    def test_high_absences_is_a_risk(self):
        factors = get_factors(make_student(absences=20))
        risks = [f for f in factors if f["type"] == "risk"]
        absence = [f for f in risks if f["feature"] == "absences"]
        self.assertEqual(len(absence), 1)
        self.assertIn("20", absence[0]["label"])
        self.assertTrue(absence[0]["tip"])

    def test_good_attendance_is_a_strength_not_a_risk(self):
        factors = get_factors(make_student(absences=1))
        self.assertIn(("absences", "strength"), {(f["feature"], f["type"]) for f in factors})
        self.assertNotIn(("absences", "risk"), {(f["feature"], f["type"]) for f in factors})

    def test_returns_at_most_three_of_each(self):
        factors = get_factors(make_student(
            absences=20, failures=2, studytime=1, test1_score=30, goout=5, higher=False,
            internet=False, health=1, traveltime=4,
        ))
        self.assertEqual(sum(f["type"] == "risk" for f in factors), 3)
        self.assertLessEqual(sum(f["type"] == "strength" for f in factors), 3)


class LecturerTests(TestCase):
    def setUp(self):
        self.lecturer = make_lecturer()
        self.profile = make_student()
        self.url = reverse("lecturer_student_detail", args=[self.profile.pk])
        self.client.force_login(self.lecturer)

    def test_update_test_scores_creates_new_prediction(self):
        make_prediction(self.profile)
        response = self.client.post(
            self.url, {"action": "scores", "test1_score": "85", "test2_score": "90"}, follow=True
        )
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.test1_score, 85)
        self.assertEqual(self.profile.test2_score, 90)
        self.assertEqual(self.profile.predictions.count(), 2)
        self.assertContains(response, "Test scores updated and a new prediction was made.")

    def test_enter_final_result(self):
        self.client.post(
            self.url, {"action": "result", "session": "2025/2026", "final_score": "68"}
        )
        result = ActualResult.objects.get(student=self.profile)
        self.assertEqual(result.session, "2025/2026")
        self.assertEqual(result.final_score, 68)
        self.assertEqual(result.entered_by, self.lecturer)

    def test_same_session_twice_updates_instead_of_duplicating(self):
        self.client.post(self.url, {"action": "result", "session": "2025/2026", "final_score": "68"})
        response = self.client.post(
            self.url, {"action": "result", "session": "2025/2026", "final_score": "72.5"},
            follow=True,
        )
        self.assertEqual(ActualResult.objects.filter(student=self.profile).count(), 1)
        self.assertEqual(ActualResult.objects.get(student=self.profile).final_score, 72.5)
        self.assertContains(response, "Final result for 2025/2026 updated.")

    def test_invalid_session_format_is_rejected(self):
        response = self.client.post(
            self.url, {"action": "result", "session": "2025-2026", "final_score": "68"}
        )
        self.assertIn("session", response.context["result_form"].errors)
        self.assertFalse(ActualResult.objects.exists())


class AdminTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.client.force_login(self.admin)

    def test_admin_can_approve_lecturer(self):
        pending = User.objects.create_user(
            "pending", password=PASSWORD, role=User.Role.LECTURER
        )
        self.assertFalse(pending.is_approved)
        self.client.post(reverse("approve_lecturer", args=[pending.pk]))
        pending.refresh_from_db()
        self.assertTrue(pending.is_approved)

    def test_retraining_creates_single_active_run(self):
        first = train_models(trained_by=self.admin)
        self.assertTrue(first.is_active)
        self.assertGreater(first.rows_used, 0)
        self.assertTrue(first.classifier_file)
        self.assertTrue(first.regressor_file)
        self.assertEqual(first.model_info["best_classifier"], first.classifier_name)
        self.assertEqual(
            first.risk_f1,
            first.model_info["regression_results"][first.regressor_name]["risk_f1"],
        )
        self.assertEqual(get_models()["run_id"], first.pk)

        response = self.client.post(reverse("retrain_model"), follow=True)
        self.assertContains(response, "Model retrained on")

        self.assertEqual(TrainingRun.objects.count(), 2)
        self.assertEqual(TrainingRun.objects.filter(is_active=True).count(), 1)
        first.refresh_from_db()
        self.assertFalse(first.is_active)
        latest = TrainingRun.objects.get(is_active=True)
        self.assertEqual(latest.trained_by, self.admin)
        self.assertEqual(get_models()["run_id"], latest.pk)


class StudentAccessTests(TestCase):
    def test_student_cannot_open_lecturer_or_admin_pages(self):
        profile = make_student()
        self.client.force_login(profile.user)
        urls = [
            reverse("lecturer_dashboard"),
            reverse("lecturer_student_detail", args=[profile.pk]),
            reverse("admin_dashboard"),
            reverse("user_management"),
            reverse("model_management"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(
                    response, reverse("dashboard"), fetch_redirect_response=False
                )
                final = self.client.get(url, follow=True)
                self.assertEqual(final.redirect_chain[-1][0], reverse("student_dashboard"))

    def test_student_cannot_post_admin_actions(self):
        profile = make_student()
        pending = User.objects.create_user("pending", password=PASSWORD, role=User.Role.LECTURER)
        self.client.force_login(profile.user)

        self.client.post(reverse("approve_lecturer", args=[pending.pk]))
        self.client.post(reverse("retrain_model"))

        pending.refresh_from_db()
        self.assertFalse(pending.is_approved)
        self.assertFalse(TrainingRun.objects.exists())
        self.assertFalse(Prediction.objects.exists())
