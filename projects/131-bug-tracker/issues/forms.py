from django import forms
from django.contrib.auth import get_user_model

from .models import Comment, Issue, Label


class IssueForm(forms.ModelForm):
    class Meta:
        model = Issue
        fields = ["title", "description", "priority", "assignee", "labels"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "labels": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        users = get_user_model().objects.filter(is_active=True).order_by("username")
        self.fields["assignee"].queryset = users
        self.fields["assignee"].empty_label = "Unassigned"


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 3, "placeholder": "Leave a comment"})}
        labels = {"body": ""}


class StatusForm(forms.Form):
    """Choices are limited to the transitions legal from the current status."""

    status = forms.ChoiceField()

    def __init__(self, issue: Issue, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.issue = issue
        self.fields["status"].choices = [
            (s, Issue.Status(s).label) for s in issue.allowed_transitions()
        ]


class LabelForm(forms.ModelForm):
    class Meta:
        model = Label
        fields = ["name", "color", "description"]
        widgets = {"color": forms.TextInput(attrs={"type": "color"})}
