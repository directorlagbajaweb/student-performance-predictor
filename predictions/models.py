from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction


def range_validators(low, high):
    return [MinValueValidator(low), MaxValueValidator(high)]


class StudentProfile(models.Model):
    class Level(models.IntegerChoices):
        L100 = 100, "100 Level"
        L200 = 200, "200 Level"
        L300 = 300, "300 Level"
        L400 = 400, "400 Level"
        L500 = 500, "500 Level"

    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"

    class StudyTime(models.IntegerChoices):
        UNDER_2 = 1, "Less than 2 hours/week"
        FROM_2_TO_5 = 2, "2 to 5 hours/week"
        FROM_5_TO_10 = 3, "5 to 10 hours/week"
        OVER_10 = 4, "More than 10 hours/week"

    class TravelTime(models.IntegerChoices):
        UNDER_15 = 1, "Less than 15 minutes"
        FROM_15_TO_30 = 2, "15 to 30 minutes"
        FROM_30_TO_60 = 3, "30 minutes to 1 hour"
        OVER_60 = 4, "More than 1 hour"

    class Failures(models.IntegerChoices):
        NONE = 0, "0"
        ONE = 1, "1"
        TWO = 2, "2"
        THREE_PLUS = 3, "3 or more"

    class Scale(models.IntegerChoices):
        VERY_LOW = 1, "1 - Very low"
        LOW = 2, "2 - Low"
        MEDIUM = 3, "3 - Medium"
        HIGH = 4, "4 - High"
        VERY_HIGH = 5, "5 - Very high"

    class Health(models.IntegerChoices):
        VERY_BAD = 1, "1 - Very bad"
        BAD = 2, "2 - Bad"
        FAIR = 3, "3 - Fair"
        GOOD = 4, "4 - Good"
        VERY_GOOD = 5, "5 - Very good"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    matric_number = models.CharField(max_length=30, unique=True)
    department = models.CharField(max_length=100)
    level = models.PositiveSmallIntegerField(choices=Level.choices)

    # ML input fields
    age = models.PositiveSmallIntegerField(validators=range_validators(15, 30))
    sex = models.CharField(max_length=1, choices=Sex.choices)
    studytime = models.PositiveSmallIntegerField(
        "weekly study time", choices=StudyTime.choices
    )
    traveltime = models.PositiveSmallIntegerField(
        "travel time to school", choices=TravelTime.choices
    )
    failures = models.PositiveSmallIntegerField(
        "past failed courses",
        choices=Failures.choices,
        validators=range_validators(0, 3),
    )
    absences = models.PositiveSmallIntegerField(
        "classes missed", validators=range_validators(0, 93)
    )
    test1_score = models.FloatField(
        "test 1 score (%)", validators=range_validators(0, 100)
    )
    test2_score = models.FloatField(
        "test 2 score (%)", validators=range_validators(0, 100)
    )
    higher = models.BooleanField("wants to pursue higher education", default=False)
    internet = models.BooleanField("has internet access at home", default=False)
    schoolsup = models.BooleanField("receives extra school support", default=False)
    famsup = models.BooleanField("receives family educational support", default=False)
    activities = models.BooleanField(
        "takes part in extracurricular activities", default=False
    )
    goout = models.PositiveSmallIntegerField(
        "goes out with friends", choices=Scale.choices
    )
    health = models.PositiveSmallIntegerField(
        "current health status", choices=Health.choices
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.matric_number} ({self.user.get_full_name() or self.user.username})"


class LecturerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lecturer_profile",
    )
    staff_id = models.CharField(max_length=30, unique=True)
    department = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.staff_id} ({self.user.get_full_name() or self.user.username})"


class Prediction(models.Model):
    class Category(models.TextChoices):
        PASS = "Pass", "Pass"
        AT_RISK = "At Risk", "At Risk"
        FAIL = "Fail", "Fail"

    student = models.ForeignKey(
        StudentProfile, on_delete=models.CASCADE, related_name="predictions"
    )
    predicted_score = models.FloatField(
        "predicted score (%)", validators=range_validators(0, 100)
    )
    predicted_category = models.CharField(max_length=10, choices=Category.choices)
    confidence = models.FloatField(
        "confidence (%)", validators=range_validators(0, 100)
    )
    top_factors = models.JSONField(default=list, blank=True)
    classifier_name = models.CharField(max_length=100)
    regressor_name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.student.matric_number}: {self.predicted_category} "
            f"({self.predicted_score:.1f}%) on {self.created_at:%Y-%m-%d}"
        )


class ActualResult(models.Model):
    student = models.ForeignKey(
        StudentProfile, on_delete=models.CASCADE, related_name="actual_results"
    )
    final_score = models.FloatField(
        "final score (%)", validators=range_validators(0, 100)
    )
    session = models.CharField(max_length=9, help_text='e.g. "2025/2026"')
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entered_results",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("student", "session")

    def __str__(self):
        return f"{self.student.matric_number} {self.session}: {self.final_score:.1f}%"


class TrainingRun(models.Model):
    trained_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="training_runs",
    )
    classifier_name = models.CharField(max_length=100)
    regressor_name = models.CharField(max_length=100)
    accuracy = models.FloatField()
    mae = models.FloatField()
    r2 = models.FloatField()
    risk_f1 = models.FloatField(null=True, blank=True)
    rows_used = models.PositiveIntegerField()
    includes_real_results = models.BooleanField(default=False)
    is_active = models.BooleanField(default=False)
    # Trained models are stored in the database (joblib-pickled) so they survive
    # restarts on hosts with an ephemeral filesystem.
    classifier_file = models.BinaryField(null=True, blank=True)
    regressor_file = models.BinaryField(null=True, blank=True)
    model_info = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_active:
                TrainingRun.objects.filter(is_active=True).exclude(pk=self.pk).update(
                    is_active=False
                )
            super().save(*args, **kwargs)

    def __str__(self):
        status = " (active)" if self.is_active else ""
        return f"Training run {self.created_at:%Y-%m-%d %H:%M}: {self.classifier_name}{status}"


class DatasetUpload(models.Model):
    """Extra training data uploaded by an admin (same columns as the UCI file)."""

    name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dataset_uploads",
    )
    content = models.TextField(help_text="The CSV file's text.")
    row_count = models.PositiveIntegerField()
    is_included = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.row_count} rows)"
