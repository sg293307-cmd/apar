from django import forms

from accounts.models import Department, RoleAssignment, User
from staff.models import AcademicYear

from .models import ScoringSettings


class ThresholdForm(forms.ModelForm):
    class Meta:
        model = ScoringSettings
        fields = [
            "outstanding_min",
            "very_good_min",
            "good_min",
            "average_min",
            "suggestion_enabled",
            "target_resolution_hours",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault(
                "class", "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else "form-control"
            )

    def clean(self):
        cleaned = super().clean()
        values = [
            cleaned.get("outstanding_min"),
            cleaned.get("very_good_min"),
            cleaned.get("good_min"),
            cleaned.get("average_min"),
        ]
        if all(v is not None for v in values):
            if values != sorted(values, reverse=True) or len(set(values)) != 4:
                raise forms.ValidationError(
                    "Thresholds must be strictly descending (for example 90, 75, 60, 40)."
                )
        return cleaned


class AcademicYearForm(forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ["name", "start_date", "end_date", "review_deadline", "is_active"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "review_deadline": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault(
                "class", "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else "form-control"
            )

    def clean(self):
        cleaned = super().clean()
        start, end, deadline = cleaned.get("start_date"), cleaned.get("end_date"), cleaned.get("review_deadline")
        if start and end and start >= end:
            raise forms.ValidationError("The academic year must end after it starts.")
        if end and deadline and deadline > end:
            raise forms.ValidationError("The review deadline must fall inside the academic year.")
        return cleaned


class RoleForm(forms.Form):
    email = forms.EmailField(label="Institutional email")
    role = forms.ChoiceField(choices=RoleAssignment.ROLE_CHOICES)
    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(is_active=True), required=False
    )
    notes = forms.CharField(max_length=240, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class", "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        from django.conf import settings

        if not email.endswith(f"@{settings.NITP_EMAIL_DOMAIN}"):
            raise forms.ValidationError(f"Only @{settings.NITP_EMAIL_DOMAIN} accounts can hold a role.")
        return email


class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ["code", "name", "short_name", "order"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    def clean_code(self):
        return self.cleaned_data["code"].upper().strip()
