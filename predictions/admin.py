from django.contrib import admin

from .models import ActualResult, LecturerProfile, Prediction, StudentProfile, TrainingRun


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("matric_number", "user", "department", "level", "test1_score", "test2_score", "updated_at")
    list_filter = ("level", "department", "sex")
    search_fields = ("matric_number", "user__username", "user__first_name", "user__last_name", "department")


@admin.register(LecturerProfile)
class LecturerProfileAdmin(admin.ModelAdmin):
    list_display = ("staff_id", "user", "department")
    list_filter = ("department",)
    search_fields = ("staff_id", "user__username", "user__first_name", "user__last_name", "department")


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ("student", "predicted_category", "predicted_score", "confidence", "classifier_name", "created_at")
    list_filter = ("predicted_category", "classifier_name", "created_at")
    search_fields = ("student__matric_number", "student__user__username")


@admin.register(ActualResult)
class ActualResultAdmin(admin.ModelAdmin):
    list_display = ("student", "session", "final_score", "entered_by", "created_at")
    list_filter = ("session",)
    search_fields = ("student__matric_number", "student__user__username", "session")


@admin.register(TrainingRun)
class TrainingRunAdmin(admin.ModelAdmin):
    list_display = ("created_at", "classifier_name", "regressor_name", "accuracy", "mae", "r2", "rows_used", "includes_real_results", "is_active")
    list_filter = ("is_active", "includes_real_results", "classifier_name")
    search_fields = ("classifier_name", "regressor_name", "trained_by__username")
