from datetime import timedelta

from django import forms
from django.utils import timezone

from .models import FaultTicket, Task


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["staff", "title", "description", "category", "priority", "due_on"]
        widgets = {
            "due_on": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, staff_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if staff_queryset is not None:
            self.fields["staff"].queryset = staff_queryset
        self.fields["due_on"].initial = timezone.localdate() + timedelta(days=14)
        for field in self.fields.values():
            css = "form-control"
            if isinstance(field.widget, forms.Select):
                css = "form-select"
            field.widget.attrs.setdefault("class", css)


class FaultTicketForm(forms.ModelForm):
    class Meta:
        model = FaultTicket
        fields = ["staff", "title", "description", "category", "reported_by", "priority"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, staff_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        if staff_queryset is not None:
            self.fields["staff"].queryset = staff_queryset
        for field in self.fields.values():
            css = "form-control"
            if isinstance(field.widget, forms.Select):
                css = "form-select"
            field.widget.attrs.setdefault("class", css)
