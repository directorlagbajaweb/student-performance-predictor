from django import forms

from accounts.forms import (
    ACADEMIC_FIELDS,
    STUDENT_HELP_TEXTS,
    STUDENT_LABELS,
    YES_NO_FIELDS,
    BootstrapFormMixin,
    yes_no_field,
)

from .models import DatasetUpload, StudentProfile
from .training import DatasetError, parse_dataset


class StudentAcademicForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ACADEMIC_FIELDS
        labels = {name: STUDENT_LABELS[name] for name in ACADEMIC_FIELDS}
        help_texts = {
            name: text for name, text in STUDENT_HELP_TEXTS.items() if name in ACADEMIC_FIELDS
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in YES_NO_FIELDS:
            self.fields[name] = yes_no_field(
                STUDENT_LABELS[name], STUDENT_HELP_TEXTS.get(name, "")
            )
        self.apply_bootstrap()


class TestScoresForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ["test1_score", "test2_score"]
        labels = {name: STUDENT_LABELS[name] for name in fields}
        help_texts = {"test1_score": "0 to 100.", "test2_score": "0 to 100."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()


class ActualResultForm(BootstrapFormMixin, forms.Form):
    session = forms.RegexField(
        label="Session",
        regex=r"^\d{4}/\d{4}$",
        max_length=9,
        help_text='For example "2025/2026".',
        error_messages={"invalid": 'Enter the session in the format YYYY/YYYY, e.g. "2025/2026".'},
    )
    final_score = forms.FloatField(
        label="Final score (%)",
        min_value=0,
        max_value=100,
        help_text="0 to 100.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()

    def clean_session(self):
        session = self.cleaned_data["session"]
        start, end = (int(year) for year in session.split("/"))
        if end != start + 1:
            raise forms.ValidationError(
                "The second year must follow the first, e.g. 2025/2026."
            )
        return session


MAX_UPLOAD_BYTES = 2 * 1024 * 1024


class DatasetUploadForm(BootstrapFormMixin, forms.Form):
    file = forms.FileField(
        label="CSV file",
        help_text=(
            "Same columns as the UCI student-por.csv file, separated by semicolons "
            "or commas. It must include the 15 feature columns and G3. Max 2 MB."
        ),
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if not upload.name.lower().endswith(".csv"):
            raise forms.ValidationError("Please upload a .csv file.")
        if upload.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("The file is larger than 2 MB.")
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise forms.ValidationError("The file must be a UTF-8 text (CSV) file.")
        try:
            data = parse_dataset(text)
        except DatasetError as error:
            raise forms.ValidationError(
                ["The file was rejected:"] + error.problems, code="invalid_dataset"
            )
        self.csv_text = text
        self.row_count = len(data)
        return upload

    def save(self, uploaded_by):
        return DatasetUpload.objects.create(
            name=self.cleaned_data["file"].name[:255],
            uploaded_by=uploaded_by,
            content=self.csv_text,
            row_count=self.row_count,
        )
