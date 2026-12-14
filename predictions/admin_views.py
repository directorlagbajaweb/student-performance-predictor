"""Admin dashboard, user management and model management views."""

import json
import logging
from datetime import datetime, timezone as dt_timezone

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, BooleanField, Count, ExpressionWrapper, F, FloatField, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.forms import AdminLecturerForm
from accounts.models import User

from .forms import DatasetUploadForm
from .models import ActualResult, DatasetUpload, Prediction, TrainingRun
from .services import MODEL_INFO_PATH, reload_models
from .training import DatasetError, train_models
from .views import students_with_latest_prediction

logger = logging.getLogger(__name__)

USERS_PER_PAGE = 20
MODEL_FILE_FIELDS = ("classifier_file", "regressor_file")
ADMIN = User.Role.ADMIN


def redirect_back(request, default):
    """Redirect to the posted/queried `next` URL if it is safe, else to `default`."""
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect(default)


def safe_next(request, default):
    next_url = request.GET.get("next") or request.POST.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return next_url
    return reverse(default)


# ---------------------------------------------------------------------------
# Admin dashboard
# ---------------------------------------------------------------------------

@login_required
@role_required(ADMIN)
def admin_dashboard(request):
    students = students_with_latest_prediction()
    breakdown = students.aggregate(
        total=Count("pk"),
        passed=Count("pk", filter=Q(latest_category=Prediction.Category.PASS)),
        at_risk=Count("pk", filter=Q(latest_category=Prediction.Category.AT_RISK)),
        failed=Count("pk", filter=Q(latest_category=Prediction.Category.FAIL)),
        no_prediction=Count("pk", filter=Q(latest_category__isnull=True)),
    )
    user_counts = User.objects.aggregate(
        lecturers=Count("pk", filter=Q(role=User.Role.LECTURER)),
        pending=Count("pk", filter=Q(role=User.Role.LECTURER, is_approved=False)),
    )
    department_averages = list(
        students.filter(latest_score__isnull=False)
        .values("department")
        .annotate(average=Avg("latest_score"))
        .order_by("department")
    )
    pending_lecturers = (
        User.objects.filter(role=User.Role.LECTURER, is_approved=False)
        .select_related("lecturer_profile")
        .order_by("date_joined")
    )

    context = {
        "summary": {
            "students": breakdown["total"],
            "lecturers": user_counts["lecturers"],
            "pending": user_counts["pending"],
            "predictions": Prediction.objects.count(),
            "at_risk_or_fail": breakdown["at_risk"] + breakdown["failed"],
        },
        "has_students": breakdown["total"] > 0,
        "has_department_data": bool(department_averages),
        "category_data": {
            "labels": ["Pass", "At Risk", "Fail", "No prediction yet"],
            "counts": [
                breakdown["passed"],
                breakdown["at_risk"],
                breakdown["failed"],
                breakdown["no_prediction"],
            ],
        },
        "department_data": {
            "labels": [row["department"] for row in department_averages],
            "averages": [round(row["average"], 1) for row in department_averages],
        },
        "pending_lecturers": pending_lecturers,
    }
    return render(request, "predictions/admin_dashboard.html", context)


# ---------------------------------------------------------------------------
# User management
# ---------------------------------------------------------------------------

@login_required
@role_required(ADMIN)
def user_management(request):
    form = AdminLecturerForm()
    if request.method == "POST":
        form = AdminLecturerForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request, f"Lecturer account for {user.get_full_name()} created and approved."
            )
            return redirect(request.get_full_path())

    role = request.GET.get("role", "").strip()
    approved = request.GET.get("approved", "").strip()
    search = request.GET.get("q", "").strip()

    users = User.objects.order_by("-date_joined")
    if role in User.Role.values:
        users = users.filter(role=role)
    if approved == "yes":
        users = users.filter(is_approved=True)
    elif approved == "no":
        users = users.filter(is_approved=False)
    for term in search.split():
        users = users.filter(
            Q(first_name__icontains=term)
            | Q(last_name__icontains=term)
            | Q(username__icontains=term)
            | Q(email__icontains=term)
        )

    page = Paginator(users, USERS_PER_PAGE).get_page(request.GET.get("page"))
    context = {
        "page": page,
        "form": form,
        "roles": User.Role.choices,
        "selected": {"role": role, "approved": approved, "q": search},
    }
    return render(request, "predictions/admin_users.html", context)


@login_required
@role_required(ADMIN)
@require_POST
def approve_lecturer(request, pk):
    user = get_object_or_404(User, pk=pk, role=User.Role.LECTURER)
    if user.is_approved:
        messages.info(request, f"{user.get_full_name() or user.username} is already approved.")
    else:
        user.is_approved = True
        user.save(update_fields=["is_approved"])
        messages.success(request, f"{user.get_full_name() or user.username} has been approved.")
    return redirect_back(request, "user_management")


@login_required
@role_required(ADMIN)
def reject_lecturer(request, pk):
    user = get_object_or_404(User, pk=pk, role=User.Role.LECTURER, is_approved=False)
    name = user.get_full_name() or user.username
    if request.method == "POST":
        user.delete()
        messages.success(request, f"The account for {name} has been rejected and deleted.")
        return redirect_back(request, "admin_dashboard")
    return render(
        request,
        "predictions/confirm_action.html",
        {
            "title": "Reject lecturer",
            "message": (
                f"Reject {name} ({user.username})? Their account will be permanently deleted."
            ),
            "confirm_label": "Reject and delete",
            "cancel_url": safe_next(request, "admin_dashboard"),
        },
    )


@login_required
@role_required(ADMIN)
@require_POST
def toggle_user_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect_back(request, "user_management")
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    state = "activated" if user.is_active else "deactivated"
    messages.success(request, f"{user.get_full_name() or user.username} has been {state}.")
    return redirect_back(request, "user_management")


# ---------------------------------------------------------------------------
# Model management
# ---------------------------------------------------------------------------

def _initial_model_card():
    """Active-model card data from ml/model_info.json (no TrainingRun yet)."""
    try:
        with open(MODEL_INFO_PATH) as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None, {}
    classifier = info.get("best_classifier", "")
    regressor = info.get("best_regressor", "")
    card = {
        "title": "Initial model (from training script)",
        "classifier": classifier,
        "regressor": regressor,
        "accuracy": info.get("classification_results", {}).get(classifier, {}).get("accuracy"),
        "mae": info.get("regression_results", {}).get(regressor, {}).get("mae"),
        "r2": info.get("regression_results", {}).get(regressor, {}).get("r2"),
        "risk_f1": info.get("regression_results", {}).get(regressor, {}).get("risk_f1"),
        "rows_used": info.get("rows_used"),
        "trained_on": datetime.fromtimestamp(
            MODEL_INFO_PATH.stat().st_mtime, tz=dt_timezone.utc
        ),
        "trained_by": None,
    }
    return card, info


@login_required
@role_required(ADMIN)
def model_management(request):
    upload_form = DatasetUploadForm()
    if request.method == "POST":
        upload_form = DatasetUploadForm(request.POST, request.FILES)
        if upload_form.is_valid():
            upload = upload_form.save(uploaded_by=request.user)
            messages.success(
                request, f'Dataset "{upload.name}" uploaded ({upload.row_count} rows).'
            )
            return redirect("model_management")

    runs = TrainingRun.objects.select_related("trained_by").defer(
        *MODEL_FILE_FIELDS, "model_info"
    )
    active = (
        TrainingRun.objects.filter(is_active=True)
        .select_related("trained_by")
        .defer(*MODEL_FILE_FIELDS)
        .first()
    )
    if active:
        info = active.model_info or {}
        card = {
            "title": "Active model",
            "classifier": active.classifier_name,
            "regressor": active.regressor_name,
            "accuracy": active.accuracy,
            "mae": active.mae,
            "r2": active.r2,
            "risk_f1": active.risk_f1,
            "rows_used": active.rows_used,
            "trained_on": active.created_at,
            "trained_by": active.trained_by,
            "notes": active.notes,
        }
    else:
        card, info = _initial_model_card()

    if card:
        card["accuracy_pct"] = card["accuracy"] * 100 if card["accuracy"] is not None else None

    best_classifier = info.get("best_classifier")
    best_regressor = info.get("best_regressor")
    classifier_rows = [
        {
            "name": name,
            "accuracy_pct": scores.get("accuracy", 0) * 100,
            "risk_f1": scores.get("risk_f1"),
            "macro_f1": scores.get("macro_f1"),
            "at_risk_recall": scores.get("at_risk_recall"),
            "fail_recall": scores.get("fail_recall"),
            "is_best": name == best_classifier,
        }
        for name, scores in info.get("classification_results", {}).items()
    ]
    regressor_rows = [
        {
            "name": name,
            "mae": scores.get("mae"),
            "r2": scores.get("r2"),
            "risk_f1": scores.get("risk_f1"),
            "at_risk_recall": scores.get("at_risk_recall"),
            "fail_recall": scores.get("fail_recall"),
            "is_best": name == best_regressor,
        }
        for name, scores in info.get("regression_results", {}).items()
    ]
    importance = info.get("feature_importance", [])

    included = DatasetUpload.objects.filter(is_included=True).aggregate(
        count=Count("pk"), rows=Sum("row_count")
    )
    context = {
        "card": card,
        "classifier_rows": classifier_rows,
        "regressor_rows": regressor_rows,
        "importance_data": {
            "labels": [item["feature"] for item in importance],
            "values": [item["importance"] for item in importance],
        },
        "has_importance": bool(importance),
        "real_results_count": ActualResult.objects.count(),
        "included_uploads_count": included["count"],
        "included_upload_rows": included["rows"] or 0,
        "upload_form": upload_form,
        "uploads": DatasetUpload.objects.select_related("uploaded_by").defer("content"),
        "runs": runs.annotate(
            accuracy_pct=ExpressionWrapper(F("accuracy") * 100, output_field=FloatField()),
            has_files=ExpressionWrapper(
                Q(classifier_file__isnull=False) & Q(regressor_file__isnull=False),
                output_field=BooleanField(),
            )
        ),
    }
    return render(request, "predictions/model_management.html", context)


@login_required
@role_required(ADMIN)
@require_POST
def retrain_model(request):
    include_real_results = request.POST.get("include_real_results") == "on"
    include_uploads = request.POST.get("include_uploads") == "on"
    try:
        run = train_models(
            include_real_results=include_real_results,
            include_uploads=include_uploads,
            trained_by=request.user,
        )
    except DatasetError as error:
        messages.error(request, "Training failed: " + " ".join(error.problems))
    except Exception as error:
        logger.exception("Model retraining failed")
        messages.error(request, f"Training failed: {error}")
    else:
        messages.success(
            request,
            f"Model retrained on {run.rows_used} rows and is now active. "
            "Models are chosen for being best at catching At Risk and Fail students (Risk F1); "
            "ties use higher accuracy for the classifier and lower MAE for the regressor. "
            f"Classifier: {run.classifier_name} (accuracy {run.accuracy:.1%}). "
            f"Regressor: {run.regressor_name} (Risk F1 {run.risk_f1:.3f}; "
            f"MAE {run.mae:.2f} on the 0–20 scale, about {run.mae * 5:.1f} percentage points).",
        )
    return redirect("model_management")


@login_required
@role_required(ADMIN)
@require_POST
def toggle_dataset(request, pk):
    upload = get_object_or_404(DatasetUpload.objects.defer("content"), pk=pk)
    upload.is_included = not upload.is_included
    upload.save(update_fields=["is_included"])
    state = "included in" if upload.is_included else "excluded from"
    messages.success(request, f'"{upload.name}" will be {state} the next retraining.')
    return redirect("model_management")


@login_required
@role_required(ADMIN)
def delete_dataset(request, pk):
    upload = get_object_or_404(DatasetUpload.objects.defer("content"), pk=pk)
    if request.method == "POST":
        name = upload.name
        upload.delete()
        messages.success(request, f'Dataset "{name}" deleted.')
        return redirect("model_management")
    return render(
        request,
        "predictions/confirm_action.html",
        {
            "title": "Delete dataset",
            "message": (
                f'Delete the uploaded dataset "{upload.name}" ({upload.row_count} rows)? '
                "Models already trained with it are not affected."
            ),
            "confirm_label": "Delete dataset",
            "cancel_url": reverse("model_management"),
        },
    )


@login_required
@role_required(ADMIN)
@require_POST
def activate_training_run(request, pk):
    run = get_object_or_404(TrainingRun.objects.defer(*MODEL_FILE_FIELDS), pk=pk)
    has_files = TrainingRun.objects.filter(
        pk=pk, classifier_file__isnull=False, regressor_file__isnull=False
    ).exists()
    if not has_files:
        messages.error(request, "This training run has no saved models, so it can't be activated.")
    elif run.is_active:
        messages.info(request, "This model is already active.")
    else:
        run.is_active = True
        run.save(update_fields=["is_active"])
        reload_models()
        messages.success(
            request,
            f"Rolled back to the model trained on {run.created_at:%d %b %Y, %H:%M}.",
        )
    return redirect("model_management")
