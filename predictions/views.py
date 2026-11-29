import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Case, Count, F, IntegerField, OuterRef, Q, Subquery, Value, When
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import capfirst

from accounts.decorators import role_required
from accounts.models import User

from accounts.forms import ACADEMIC_FIELDS

from .forms import ActualResultForm, StudentAcademicForm, TestScoresForm
from .models import ActualResult, LecturerProfile, Prediction, StudentProfile
from .services import make_prediction

logger = logging.getLogger(__name__)

STUDENTS_PER_PAGE = 20
ALL_DEPARTMENTS = "all"
NO_PREDICTION = "none"

PREDICTION_FAILED_MESSAGE = (
    "We couldn't generate your prediction right now. Please try again later."
)


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html")


@login_required
def dashboard(request):
    role_routes = {
        User.Role.STUDENT: "student_dashboard",
        User.Role.LECTURER: "lecturer_dashboard",
        User.Role.ADMIN: "admin_dashboard",
    }
    route = role_routes.get(request.user.role)
    if route is None:
        messages.error(request, "Your account does not have a valid role.")
        return redirect("home")
    return redirect(route)


def class_average_score():
    """Average of every student's latest predicted score."""
    latest_score = (
        Prediction.objects.filter(student=OuterRef("pk"))
        .order_by("-created_at")
        .values("predicted_score")[:1]
    )
    result = StudentProfile.objects.annotate(latest=Subquery(latest_score)).aggregate(
        avg=Avg("latest")
    )
    return round(result["avg"], 1) if result["avg"] is not None else None


def history_chart_data(history):
    """Chart.js data for a list of predictions ordered oldest to newest."""
    return {
        "labels": [
            timezone.localtime(p.created_at).strftime("%d %b %Y, %H:%M") for p in history
        ],
        "scores": [p.predicted_score for p in history],
    }


def split_factors(prediction):
    factors = prediction.top_factors or []
    return (
        [f for f in factors if f.get("type") == "risk"],
        [f for f in factors if f.get("type") == "strength"],
    )


def get_student_profile(request):
    try:
        return request.user.student_profile
    except StudentProfile.DoesNotExist:
        messages.error(
            request, "Your student profile is missing. Please contact an administrator."
        )
        return None


@login_required
@role_required(User.Role.STUDENT)
def student_dashboard(request):
    profile = get_student_profile(request)
    if profile is None:
        return render(request, "predictions/student_dashboard.html", {"profile": None})

    if request.method == "POST":
        try:
            make_prediction(profile)
            messages.success(request, "Your prediction is ready.")
        except Exception:
            logger.exception("Prediction failed for student profile %s", profile.pk)
            messages.warning(request, PREDICTION_FAILED_MESSAGE)
        return redirect("student_dashboard")

    history = list(profile.predictions.order_by("created_at"))
    latest = history[-1] if history else None

    context = {"profile": profile, "latest": latest}
    if latest:
        risks, strengths = split_factors(latest)
        context.update(
            {
                "risks": risks,
                "strengths": strengths,
                "history_data": history_chart_data(history),
                "comparison_data": {
                    "you": latest.predicted_score,
                    "class_average": class_average_score(),
                },
            }
        )
    return render(request, "predictions/student_dashboard.html", context)


@login_required
@role_required(User.Role.STUDENT)
def update_student_details(request):
    profile = get_student_profile(request)
    if profile is None:
        return redirect("student_dashboard")

    if request.method == "POST":
        form = StudentAcademicForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            try:
                make_prediction(profile)
                messages.success(
                    request, "Your details have been updated and your prediction refreshed."
                )
            except Exception:
                logger.exception("Prediction failed for student profile %s", profile.pk)
                messages.success(request, "Your details have been updated.")
                messages.warning(request, PREDICTION_FAILED_MESSAGE)
            return redirect("student_dashboard")
    else:
        form = StudentAcademicForm(instance=profile)
    return render(request, "predictions/update_details.html", {"form": form})


def students_with_latest_prediction():
    """All student profiles annotated with their latest prediction (single query)."""
    latest = Prediction.objects.filter(student=OuterRef("pk")).order_by("-created_at")
    return StudentProfile.objects.select_related("user").annotate(
        latest_score=Subquery(latest.values("predicted_score")[:1]),
        latest_category=Subquery(latest.values("predicted_category")[:1]),
        latest_date=Subquery(latest.values("created_at")[:1]),
    )


@login_required
@role_required(User.Role.LECTURER)
def lecturer_dashboard(request):
    try:
        own_department = request.user.lecturer_profile.department
    except LecturerProfile.DoesNotExist:
        own_department = ""

    department = request.GET.get("department", own_department or ALL_DEPARTMENTS).strip()
    level = request.GET.get("level", "").strip()
    category = request.GET.get("category", "").strip()
    search = request.GET.get("q", "").strip()

    students = students_with_latest_prediction()

    # Department, level and search filters apply to the summary and the table.
    if department and department != ALL_DEPARTMENTS:
        students = students.filter(department__iexact=department)
    if level.isdigit():
        students = students.filter(level=int(level))
    for term in search.split():
        students = students.filter(
            Q(user__first_name__icontains=term)
            | Q(user__last_name__icontains=term)
            | Q(matric_number__icontains=term)
        )

    summary = students.aggregate(
        total=Count("pk"),
        passed=Count("pk", filter=Q(latest_category=Prediction.Category.PASS)),
        at_risk=Count("pk", filter=Q(latest_category=Prediction.Category.AT_RISK)),
        failed=Count("pk", filter=Q(latest_category=Prediction.Category.FAIL)),
        no_prediction=Count("pk", filter=Q(latest_category__isnull=True)),
    )

    # The category filter only narrows the table.
    if category == NO_PREDICTION:
        students = students.filter(latest_category__isnull=True)
    elif category in Prediction.Category.values:
        students = students.filter(latest_category=category)

    students = students.annotate(
        priority=Case(
            When(
                latest_category__in=[Prediction.Category.AT_RISK, Prediction.Category.FAIL],
                then=Value(0),
            ),
            When(latest_category=Prediction.Category.PASS, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    ).order_by(
        "priority",
        F("latest_score").asc(nulls_last=True),
        "user__last_name",
        "user__first_name",
    )

    page = Paginator(students, STUDENTS_PER_PAGE).get_page(request.GET.get("page"))

    departments = set(
        StudentProfile.objects.values_list("department", flat=True).distinct()
    )
    if own_department:
        departments.add(own_department)

    context = {
        "page": page,
        "summary": summary,
        "chart_data": {
            "labels": ["Pass", "At Risk", "Fail", "No prediction yet"],
            "counts": [
                summary["passed"],
                summary["at_risk"],
                summary["failed"],
                summary["no_prediction"],
            ],
        },
        "departments": sorted(departments, key=str.lower),
        "levels": StudentProfile.Level.choices,
        "categories": Prediction.Category.choices,
        "selected": {
            "department": department,
            "level": level,
            "category": category,
            "q": search,
        },
        "all_departments": ALL_DEPARTMENTS,
        "no_prediction": NO_PREDICTION,
        "back_query": request.GET.urlencode(),
    }
    return render(request, "predictions/lecturer_dashboard.html", context)


def academic_details(profile):
    """(label, human-readable value) pairs for the 15 academic fields."""
    details = []
    for name in ACADEMIC_FIELDS:
        field = StudentProfile._meta.get_field(name)
        value = getattr(profile, name)
        if field.choices:
            value = getattr(profile, f"get_{name}_display")()
        elif isinstance(value, bool):
            value = "Yes" if value else "No"
        elif isinstance(value, float):
            value = f"{value:g}"
        details.append((capfirst(field.verbose_name), value))
    return details


@login_required
@role_required(User.Role.LECTURER)
def lecturer_student_detail(request, pk):
    profile = get_object_or_404(StudentProfile.objects.select_related("user"), pk=pk)
    # Rebuild the dashboard query string so "Back to students" keeps the filters.
    back_query = QueryDict(request.GET.get("back", "")).urlencode()

    scores_form = TestScoresForm(instance=profile)
    result_form = ActualResultForm()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "scores":
            scores_form = TestScoresForm(request.POST, instance=profile)
            if scores_form.is_valid():
                scores_form.save()
                try:
                    make_prediction(profile)
                    messages.success(request, "Test scores updated and a new prediction was made.")
                except Exception:
                    logger.exception("Prediction failed for student profile %s", profile.pk)
                    messages.success(request, "Test scores updated.")
                    messages.warning(request, PREDICTION_FAILED_MESSAGE)
                return redirect(request.get_full_path())
        elif action == "result":
            result_form = ActualResultForm(request.POST)
            if result_form.is_valid():
                _, created = ActualResult.objects.update_or_create(
                    student=profile,
                    session=result_form.cleaned_data["session"],
                    defaults={
                        "final_score": result_form.cleaned_data["final_score"],
                        "entered_by": request.user,
                    },
                )
                session = result_form.cleaned_data["session"]
                messages.success(
                    request,
                    f"Final result for {session} {'saved' if created else 'updated'}.",
                )
                return redirect(request.get_full_path())

    history = list(profile.predictions.order_by("created_at"))
    latest = history[-1] if history else None
    risks, strengths = split_factors(latest) if latest else ([], [])

    predicted_before = (
        Prediction.objects.filter(
            student=OuterRef("student"), created_at__lte=OuterRef("created_at")
        )
        .order_by("-created_at")
        .values("predicted_score")[:1]
    )
    comparisons = []
    for result in profile.actual_results.annotate(
        predicted_score=Subquery(predicted_before)
    ).order_by("session"):
        difference = None
        if result.predicted_score is not None:
            difference = round(result.final_score - result.predicted_score, 1)
        comparisons.append(
            {
                "session": result.session,
                "actual": result.final_score,
                "predicted": result.predicted_score,
                "difference": difference,
            }
        )

    context = {
        "profile": profile,
        "details": academic_details(profile),
        "latest": latest,
        "risks": risks,
        "strengths": strengths,
        "history_data": history_chart_data(history),
        "scores_form": scores_form,
        "result_form": result_form,
        "comparisons": comparisons,
        "back_query": back_query,
    }
    return render(request, "predictions/lecturer_student_detail.html", context)
