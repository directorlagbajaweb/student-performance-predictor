from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction
from django.forms.models import fields_for_model

from predictions.models import LecturerProfile, StudentProfile

from .models import User

ACCOUNT_FIELDS = ["first_name", "last_name", "username", "email", "password1", "password2"]
SCHOOL_FIELDS = ["matric_number", "department", "level"]
ACADEMIC_FIELDS = [
    "age", "sex", "studytime", "traveltime", "failures", "absences",
    "test1_score", "test2_score", "higher", "internet", "schoolsup",
    "famsup", "activities", "goout", "health",
]
YES_NO_FIELDS = ["higher", "internet", "schoolsup", "famsup", "activities"]

STUDENT_LABELS = {
    "matric_number": "Matric number",
    "department": "Department",
    "level": "Level",
    "age": "Age",
    "sex": "Sex",
    "studytime": "Weekly study time",
    "traveltime": "Travel time to school",
    "failures": "Past failed courses",
    "absences": "Classes missed",
    "test1_score": "Test 1 score (%)",
    "test2_score": "Test 2 score (%)",
    "higher": "Do you want to pursue higher education?",
    "internet": "Do you have internet access at home?",
    "schoolsup": "Do you receive extra school support?",
    "famsup": "Do you receive educational support from your family?",
    "activities": "Do you take part in extracurricular activities?",
    "goout": "How often do you go out with friends?",
    "health": "Current health status",
}
STUDENT_HELP_TEXTS = {
    "matric_number": "Your unique matriculation number.",
    "age": "Between 15 and 30.",
    "studytime": "Hours you spend studying outside class each week.",
    "traveltime": "How long it takes you to get to school.",
    "failures": "Number of courses you have failed before. Choose 3 for 3 or more.",
    "absences": "Number of classes you have missed (0 to 93).",
    "test1_score": "Your first test score as a percentage (0 to 100).",
    "test2_score": "Your second test score as a percentage (0 to 100).",
    "schoolsup": "For example tutoring or extra classes from the school.",
    "goout": "1 = very low, 5 = very high.",
    "health": "1 = very bad, 5 = very good.",
}


def yes_no_field(label, help_text=""):
    return forms.TypedChoiceField(
        label=label,
        help_text=help_text,
        choices=[("", "Select..."), ("True", "Yes"), ("False", "No")],
        coerce=lambda value: value == "True",
    )


class BootstrapFormMixin:
    """Adds Bootstrap CSS classes to every widget."""

    def apply_bootstrap(self):
        for field in self.fields.values():
            widget = field.widget
            css = "form-select" if isinstance(widget, forms.Select) else "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()


class BaseSignUpForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name", "email"):
            self.fields[name].required = True


class StudentSignUpForm(BaseSignUpForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        profile_fields = fields_for_model(
            StudentProfile,
            fields=SCHOOL_FIELDS + ACADEMIC_FIELDS,
            labels=STUDENT_LABELS,
            help_texts=STUDENT_HELP_TEXTS,
        )
        for name in YES_NO_FIELDS:
            profile_fields[name] = yes_no_field(
                STUDENT_LABELS[name], STUDENT_HELP_TEXTS.get(name, "")
            )
        self.fields.update(profile_fields)
        self.apply_bootstrap()

    @property
    def sections(self):
        return [
            ("Account details", [self[name] for name in ACCOUNT_FIELDS]),
            ("School details", [self[name] for name in SCHOOL_FIELDS]),
            ("Academic information", [self[name] for name in ACADEMIC_FIELDS]),
        ]

    def clean_matric_number(self):
        matric_number = self.cleaned_data["matric_number"].strip()
        if StudentProfile.objects.filter(matric_number__iexact=matric_number).exists():
            raise forms.ValidationError("A student with this matric number already exists.")
        return matric_number

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.save()
        StudentProfile.objects.create(
            user=user,
            **{name: self.cleaned_data[name] for name in SCHOOL_FIELDS + ACADEMIC_FIELDS},
        )
        return user


class LecturerSignUpForm(BaseSignUpForm):
    auto_approve = False

    staff_id = forms.CharField(label="Staff ID", max_length=30)
    department = forms.CharField(label="Department", max_length=100)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()

    def clean_staff_id(self):
        staff_id = self.cleaned_data["staff_id"].strip()
        if LecturerProfile.objects.filter(staff_id__iexact=staff_id).exists():
            raise forms.ValidationError("A lecturer with this staff ID already exists.")
        return staff_id

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.LECTURER
        user.is_approved = self.auto_approve
        user.save()
        LecturerProfile.objects.create(
            user=user,
            staff_id=self.cleaned_data["staff_id"],
            department=self.cleaned_data["department"],
        )
        return user


class AdminLecturerForm(LecturerSignUpForm):
    """Used by admins to add a lecturer. The account is approved straight away."""

    auto_approve = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The form sits below the users table, so don't jump the page to it.
        self.fields["username"].widget.attrs.pop("autofocus", None)


class ApprovedUserLoginForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_approved:
            raise forms.ValidationError(
                "Your account is awaiting admin approval.", code="not_approved"
            )
