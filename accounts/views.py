import logging
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from predictions.services import make_prediction

from .forms import ApprovedUserLoginForm, LecturerSignUpForm, StudentSignUpForm

logger = logging.getLogger(__name__)


def student_signup(request):
    if request.method == "POST":
        form = StudentSignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Your account has been created. Welcome!")
            try:
                make_prediction(user.student_profile)
            except Exception:
                logger.exception("Prediction failed after signup for user %s", user.pk)
                messages.warning(
                    request,
                    "We couldn't generate your prediction right now. "
                    "You can try again from your dashboard.",
                )
            return redirect("dashboard")
    else:
        form = StudentSignUpForm()
    return render(request, "accounts/student_signup.html", {"form": form})


def lecturer_signup(request):
    if request.method == "POST":
        form = LecturerSignUpForm(request.POST)
        if form.is_valid():
            form.save()
            messages.info(
                request,
                "Your lecturer account has been created. "
                "Your account is awaiting admin approval.",
            )
            return redirect("login")
    else:
        form = LecturerSignUpForm()
    return render(request, "accounts/lecturer_signup.html", {"form": form})


class UserLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = ApprovedUserLoginForm
    redirect_authenticated_user = True


def logged_out_only(view_func):
    """Send logged-in users to their dashboard instead of showing the page."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


@logged_out_only
def get_started(request):
    return render(request, "accounts/get_started.html")


@logged_out_only
def get_started_student(request):
    return render(request, "accounts/onboarding_student.html")


@logged_out_only
def get_started_lecturer(request):
    return render(request, "accounts/onboarding_lecturer.html")


@login_required
@require_POST
def complete_tour(request):
    """Mark the dashboard tour as seen (called when the tour is finished or closed)."""
    if not request.user.has_seen_tour:
        request.user.has_seen_tour = True
        request.user.save(update_fields=["has_seen_tour"])
    return JsonResponse({"has_seen_tour": True})


def csrf_failure(request, reason=""):
    """Friendly replacement for Django's CSRF failure page (settings.CSRF_FAILURE_VIEW).

    Usually caused by a stale form: the user logged in or out in another tab,
    or left the page open until the session/token changed. `reason` is
    technical and is only logged, never shown.
    """
    logger.info("CSRF failure on %s: %s", request.path, reason)

    if request.path == reverse("logout"):
        # They wanted to log out anyway, so finish the job.
        logout(request)
        messages.info(request, "You've been logged out.")
        return redirect("login")

    retry_paths = {reverse("login"), reverse("student_signup"), reverse("lecturer_signup")}
    if request.path in retry_paths:
        # Reload the same page as a fresh GET (keeping ?next= etc.). The POST
        # body, including any passwords, is discarded.
        messages.warning(request, "Your session was refreshed. Please try again.")
        return redirect(request.get_full_path())

    referer = request.META.get("HTTP_REFERER", "")
    if referer and url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        back_url = referer
    else:
        back_url = reverse("dashboard" if request.user.is_authenticated else "home")

    return render(request, "errors/csrf.html", {"back_url": back_url}, status=403)
