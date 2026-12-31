"""Simple, accessible forms for the built-in Paperly Admin portal."""
from django import forms

from academics.models import Course, Department, Subject
from accounts.models import User


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ("name", "code", "head", "description")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Computer Science"}),
            "code": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., CS"}),
            "head": forms.Select(attrs={"class": "form-select"}),
            "description": forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional short note"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["head"].queryset = User.objects.filter(
            role__in=(User.Role.STAFF, User.Role.COLLEGE, User.Role.ADMIN),
            is_active=True,
        ).order_by("role", "username")
        self.fields["head"].empty_label = "No authority assigned yet"


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ("department", "name", "code", "duration_years", "total_semesters")
        widgets = {
            "department": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Bachelor of Computer Applications"}),
            "code": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., BCA"}),
            "duration_years": forms.NumberInput(attrs={"class": "form-control tabular-nums", "min": 1}),
            "total_semesters": forms.NumberInput(attrs={"class": "form-control tabular-nums", "min": 1}),
        }


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ("course", "name", "code", "semester", "total_units")
        widgets = {
            "course": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Operating Systems"}),
            "code": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., BCA304"}),
            "semester": forms.NumberInput(attrs={"class": "form-control tabular-nums", "min": 1}),
            "total_units": forms.NumberInput(attrs={"class": "form-control tabular-nums", "min": 1}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.select_related("department").order_by(
            "department__name", "code"
        )


class AdminUserCreateForm(forms.ModelForm):
    password = forms.CharField(
        label="Password",
        min_length=6,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "At least 6 characters"}),
    )

    class Meta:
        model = User
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "department",
            "designation",
            "reports_to",
            "phone",
            "is_active",
        )
        widgets = {
            "username": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., prof_mehta"}),
            "first_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "First name"}),
            "last_name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Last name"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "name@college.edu"}),
            "role": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "designation": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., HOD, Vice Principal, Senior Faculty, Secretary"}
            ),
            "reports_to": forms.Select(attrs={"class": "form-select"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional phone"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].empty_label = "University-wide (no single department)"
        self.fields["reports_to"].queryset = User.objects.filter(
            role__in=(User.Role.ADMIN, User.Role.COLLEGE, User.Role.STAFF),
            is_active=True,
        ).order_by("role", "username")
        self.fields["reports_to"].empty_label = "None / Top level"

    def clean_reports_to(self):
        supervisor = self.cleaned_data.get("reports_to")
        if supervisor and self.instance and self.instance.pk:
            seen = {self.instance.pk}
            curr = supervisor
            while curr is not None:
                if curr.pk in seen:
                    raise forms.ValidationError("This reporting assignment creates a circular reporting chain.")
                seen.add(curr.pk)
                curr = curr.reports_to
        return supervisor

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class AdminUserEditForm(forms.ModelForm):
    new_password = forms.CharField(
        label="New password (leave blank to keep current)",
        required=False,
        min_length=6,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Leave blank to keep unchanged"}),
    )

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "email",
            "role",
            "department",
            "designation",
            "reports_to",
            "phone",
            "is_active",
        )
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "role": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "designation": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g., HOD, Vice Principal, Senior Faculty, Secretary"}
            ),
            "reports_to": forms.Select(attrs={"class": "form-select"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].empty_label = "University-wide (no single department)"
        qs = User.objects.filter(
            role__in=(User.Role.ADMIN, User.Role.COLLEGE, User.Role.STAFF),
            is_active=True,
        ).order_by("role", "username")
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        self.fields["reports_to"].queryset = qs
        self.fields["reports_to"].empty_label = "None / Top level"

    def clean_reports_to(self):
        supervisor = self.cleaned_data.get("reports_to")
        if supervisor and self.instance and self.instance.pk:
            seen = {self.instance.pk}
            curr = supervisor
            while curr is not None:
                if curr.pk in seen:
                    raise forms.ValidationError("This reporting assignment creates a circular reporting chain.")
                seen.add(curr.pk)
                curr = curr.reports_to
        return supervisor

    def save(self, commit=True):
        user = super().save(commit=False)
        pwd = self.cleaned_data.get("new_password")
        if pwd:
            user.set_password(pwd)
        if commit:
            user.save()
        return user
