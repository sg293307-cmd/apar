from django import forms

from .models import FeedbackCampaign


class FeedbackCampaignForm(forms.ModelForm):
    class Meta:
        model = FeedbackCampaign
        fields = ["staff", "title", "audience", "opens_at", "closes_at"]
        widgets = {
            "opens_at": forms.DateInput(attrs={"type": "date"}),
            "closes_at": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, staff_queryset=None, year=None, **kwargs):
        super().__init__(*args, **kwargs)
        if staff_queryset is not None:
            self.fields["staff"].queryset = staff_queryset
        if year:
            self.fields["closes_at"].initial = year.review_deadline
        for field in self.fields.values():
            css = "form-control"
            if isinstance(field.widget, forms.Select):
                css = "form-select"
            field.widget.attrs.setdefault("class", css)
