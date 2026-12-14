from django import forms

from accounts.models import Department, User

from .models import StaffProfile


class StaffProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=80, label="First name")
    last_name = forms.CharField(max_length=80, label="Last name")

    class Meta:
        model = StaffProfile
        fields = [
            "employee_code",
            "father_name",
            "date_of_birth",
            "designation",
            "employment_type",
            "pay_level",
            "department",
            "lab_name",
            "date_of_joining",
            "current_post_since",
            "highest_qualification",
            "office_phone",
            "office_location",
            "reporting_officer",
            "reviewing_officer",
            "is_active",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "date_of_joining": forms.DateInput(attrs={"type": "date"}),
            "current_post_since": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
        self.fields["reporting_officer"].queryset = User.objects.filter(
            assignments__role__in=["REPORTING", "ADMIN"], assignments__is_active=True
        ).distinct()
        self.fields["reviewing_officer"].queryset = User.objects.filter(
            assignments__role__in=["REVIEWING", "ADMIN"], assignments__is_active=True
        ).distinct()
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        for field in self.fields.values():
            css = "form-control"
            if isinstance(field.widget, forms.Select):
                css = "form-select"
            elif isinstance(field.widget, forms.CheckboxInput):
                css = "form-check-input"
            field.widget.attrs.setdefault("class", css)

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if commit:
            profile.user.first_name = self.cleaned_data["first_name"]
            profile.user.last_name = self.cleaned_data["last_name"]
            profile.user.save(update_fields=["first_name", "last_name"])
        return profile
