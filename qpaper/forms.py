"""Forms for uploading old question paper PDFs and managing questions."""
from django import forms

from academics.models import Subject

from .models import OldQuestionPaper, PaperTemplate, Question

MAX_PDF_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class OldPaperUploadForm(forms.ModelForm):
    """Upload form with strict PDF extension, magic-header, and size validation."""

    default_marks = forms.IntegerField(
        label="Default marks (when PDF has no marks hint)",
        initial=5,
        min_value=1,
        max_value=50,
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
    )

    class Meta:
        model = OldQuestionPaper
        fields = ("subject", "exam_year", "pdf_file", "notes")
        widgets = {
            "subject": forms.Select(attrs={"class": "form-select"}),
            "exam_year": forms.NumberInput(
                attrs={"class": "form-control", "inputmode": "numeric", "placeholder": "e.g. 2024"}
            ),
            "pdf_file": forms.ClearableFileInput(
                attrs={"class": "form-control", "accept": ".pdf,application/pdf"}
            ),
            "notes": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Optional notes (e.g., May 2024 Regular)"}
            ),
        }

    def __init__(self, *args, subjects_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].queryset = (
            subjects_qs if subjects_qs is not None else Subject.objects.select_related("course").all()
        )

    def clean_pdf_file(self):
        uploaded = self.cleaned_data.get("pdf_file")
        if not uploaded:
            raise forms.ValidationError("Please choose a PDF file to upload.")
        if not uploaded.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Only .pdf files are allowed.")
        if uploaded.size > MAX_PDF_SIZE_BYTES:
            raise forms.ValidationError("PDF file must be 10 MB or smaller.")

        # Validate PDF magic bytes safely without consuming the stream permanently
        header = uploaded.read(5)
        uploaded.seek(0)
        if header != b"%PDF-":
            raise forms.ValidationError("The uploaded file is not a valid PDF document.")
        return uploaded


class PasteQuestionsForm(forms.Form):
    """Alternative import when a PDF is scanned or copied as plain text."""

    subject = forms.ModelChoiceField(
        queryset=Subject.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    default_marks = forms.IntegerField(
        label="Default marks (when text has no marks hint)",
        initial=5,
        min_value=1,
        max_value=50,
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
    )
    raw_text = forms.CharField(
        label="Paste question paper text",
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 7,
                "placeholder": (
                    "1. Define operating system and list its functions. [2 Marks]\n"
                    "2. Explain deadlock conditions with examples. [5 Marks]\n"
                    "3. Design a scheduling comparison table for CPU algorithms. [10 Marks]"
                ),
            }
        ),
    )

    def __init__(self, *args, subjects_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].queryset = (
            subjects_qs if subjects_qs is not None else Subject.objects.select_related("course").all()
        )


class QuestionForm(forms.ModelForm):
    """Add or edit a single categorized question."""

    auto_classify = forms.BooleanField(
        label="Auto-detect difficulty from question verbs",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    confirm_duplicate = forms.BooleanField(
        required=False,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = Question
        fields = ("subject", "unit_number", "marks", "difficulty", "frequency_count", "question_text")
        widgets = {
            "subject": forms.Select(attrs={"class": "form-select"}),
            "unit_number": forms.NumberInput(
                attrs={"class": "form-control", "inputmode": "numeric", "min": 1}
            ),
            "marks": forms.NumberInput(
                attrs={"class": "form-control", "inputmode": "numeric", "min": 1, "max": 100}
            ),
            "difficulty": forms.Select(attrs={"class": "form-select"}),
            "frequency_count": forms.NumberInput(
                attrs={"class": "form-control", "inputmode": "numeric", "min": 1}
            ),
            "question_text": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "e.g., Explain normalization and compare 2NF with 3NF using an example.",
                }
            ),
        }

    def __init__(self, *args, subjects_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["subject"].queryset = (
            subjects_qs if subjects_qs is not None else Subject.objects.select_related("course").all()
        )
        self.fields["frequency_count"].initial = self.instance.frequency_count if self.instance.pk else 1

    def clean(self):
        cleaned = super().clean()
        subject = cleaned.get("subject")
        unit_number = cleaned.get("unit_number")
        if subject and unit_number and unit_number > subject.total_units:
            self.add_error(
                "unit_number",
                f"{subject.code} has {subject.total_units} unit(s). Choose a value between 1 and {subject.total_units}.",
            )
        return cleaned


class PaperTemplateForm(forms.ModelForm):
    """Form for Admin, Staff, or College roles to create/edit reusable exam templates."""

    class Meta:
        model = PaperTemplate
        fields = (
            "name",
            "exam_type",
            "department",
            "subject",
            "description",
            "duration_minutes",
            "part_a_count",
            "part_a_marks",
            "part_b_count",
            "part_b_marks",
            "part_c_count",
            "part_c_marks",
            "easy_pct",
            "medium_pct",
            "hard_pct",
            "is_active",
        )
        widgets = {
            "name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., Internal Assessment / Mid-Sem (30 Marks)"}
            ),
            "exam_type": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "subject": forms.Select(attrs={"class": "form-select"}),
            "description": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Optional guidance for students"}
            ),
            "duration_minutes": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "part_a_count": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "part_a_marks": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "part_b_count": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "part_b_marks": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "part_c_count": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "part_c_marks": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "easy_pct": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "medium_pct": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "hard_pct": forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from academics.models import Department

        self._user = user
        self.fields["department"].queryset = Department.objects.all().order_by("name")
        self.fields["department"].empty_label = "All departments (university-wide)"
        subjects_qs = Subject.objects.select_related("course", "course__department").all()
        if user and not user.is_admin_role:
            if user.department_id:
                self.fields["department"].queryset = Department.objects.filter(pk=user.department_id)
                self.fields["department"].initial = user.department_id
                self.fields["department"].empty_label = None
                subjects_qs = subjects_qs.filter(course__department_id=user.department_id)
            else:
                self.fields["department"].queryset = Department.objects.none()
                subjects_qs = Subject.objects.none()
        self.fields["subject"].queryset = subjects_qs
        self.fields["subject"].empty_label = "All subjects in selected department"

    def clean(self):
        cleaned = super().clean()
        total_slots = (
            (cleaned.get("part_a_count") or 0)
            + (cleaned.get("part_b_count") or 0)
            + (cleaned.get("part_c_count") or 0)
        )
        if total_slots == 0:
            raise forms.ValidationError("Add at least 1 question in Part A, Part B, or Part C.")
        dept = cleaned.get("department")
        subj = cleaned.get("subject")
        if self._user and not self._user.is_admin_role:
            if not self._user.department_id:
                raise forms.ValidationError("Your account must be assigned to a department before managing templates.")
            if dept is None or dept.id != self._user.department_id:
                self.add_error("department", "You can only create or edit templates for your own department.")
        if subj and not dept:
            cleaned["department"] = subj.course.department
        elif subj and dept and subj.course.department_id != dept.id:
            self.add_error(
                "subject",
                f"{subj.code} belongs to {subj.course.department.name}, not {dept.name}.",
            )
        easy = cleaned.get("easy_pct")
        medium = cleaned.get("medium_pct")
        hard = cleaned.get("hard_pct")
        if None not in (easy, medium, hard) and (easy + medium + hard != 100):
            raise forms.ValidationError("Difficulty percentages (Easy + Medium + Hard) must add up to 100%.")
        return cleaned


class PaperGeneratorForm(forms.Form):
    """Blueprint form for generating a balanced, non-repetitive question paper."""

    template = forms.ModelChoiceField(
        label="Exam template (optional)",
        queryset=PaperTemplate.objects.none(),
        required=False,
        empty_label="Custom blueprint (set values manually)",
        widget=forms.Select(attrs={"class": "form-select", "data-template-select": "true"}),
    )
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    title = forms.CharField(
        max_length=200,
        initial="Semester End Examination",
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g., Third Semester BCA Examination 2026"}
        ),
    )
    exam_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    duration_minutes = forms.IntegerField(
        label="Duration (minutes)",
        initial=180,
        min_value=15,
        max_value=600,
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
    )

    part_a_count = forms.IntegerField(
        label="Part A questions",
        initial=5,
        min_value=0,
        max_value=30,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )
    part_a_marks = forms.IntegerField(
        label="Part A marks each",
        initial=2,
        min_value=1,
        max_value=50,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )

    part_b_count = forms.IntegerField(
        label="Part B questions",
        initial=5,
        min_value=0,
        max_value=30,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )
    part_b_marks = forms.IntegerField(
        label="Part B marks each",
        initial=5,
        min_value=1,
        max_value=50,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )

    part_c_count = forms.IntegerField(
        label="Part C questions",
        initial=4,
        min_value=0,
        max_value=30,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )
    part_c_marks = forms.IntegerField(
        label="Part C marks each",
        initial=10,
        min_value=1,
        max_value=50,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )

    easy_pct = forms.IntegerField(
        label="Easy (%)",
        initial=30,
        min_value=0,
        max_value=100,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )
    medium_pct = forms.IntegerField(
        label="Medium (%)",
        initial=50,
        min_value=0,
        max_value=100,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )
    hard_pct = forms.IntegerField(
        label="Hard (%)",
        initial=20,
        min_value=0,
        max_value=100,
        widget=forms.NumberInput(attrs={"class": "form-control tabular-nums", "inputmode": "numeric"}),
    )

    avoid_last_paper = forms.BooleanField(
        label="Avoid repeating questions from the last generated paper for this subject",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    uploaded_pdf_only = forms.BooleanField(
        label="Only use questions from uploaded PDF files (ignore manual/demo questions)",
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    source_papers = forms.ModelMultipleChoiceField(
        label="Limit to specific uploaded PDF(s) (optional)",
        queryset=OldQuestionPaper.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from django.db.models import Q

        templates_qs = PaperTemplate.objects.filter(is_active=True).select_related(
            "department", "subject", "subject__course__department"
        )
        subjects_qs = Subject.objects.select_related("course", "course__department").all()
        if user and not user.is_admin_role:
            if user.department_id:
                subjects_qs = subjects_qs.filter(course__department_id=user.department_id)
                templates_qs = templates_qs.filter(
                    Q(department__isnull=True) | Q(department_id=user.department_id)
                )
            else:
                subjects_qs = Subject.objects.none()
                templates_qs = templates_qs.filter(department__isnull=True)
        self.fields["template"].queryset = templates_qs
        self.fields["subject"].queryset = subjects_qs
        self.fields["source_papers"].queryset = OldQuestionPaper.objects.select_related("subject").filter(
            subject__in=subjects_qs
        )

    def clean(self):
        cleaned = super().clean()
        total_slots = (
            (cleaned.get("part_a_count") or 0)
            + (cleaned.get("part_b_count") or 0)
            + (cleaned.get("part_c_count") or 0)
        )
        if total_slots == 0:
            raise forms.ValidationError("Add at least 1 question in Part A, Part B, or Part C.")

        easy = cleaned.get("easy_pct")
        medium = cleaned.get("medium_pct")
        hard = cleaned.get("hard_pct")
        if None not in (easy, medium, hard) and (easy + medium + hard != 100):
            raise forms.ValidationError("Difficulty percentages (Easy + Medium + Hard) must add up to 100%.")
        return cleaned
