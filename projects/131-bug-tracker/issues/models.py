"""
Domain model for the bug tracker.

An Issue moves through a small state machine (see ``Status.TRANSITIONS``).
Every meaningful change is recorded as an ``IssueEvent`` so each issue has
an append-only audit trail, similar to the activity feed in GitHub or Jira.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.urls import reverse


class Label(models.Model):
    """A coloured tag such as ``bug``, ``ui`` or ``needs-triage``."""

    name = models.CharField(max_length=50, unique=True)
    color = models.CharField(
        max_length=7,
        default="#6b7280",
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a hex colour like #ff8800.")],
    )
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def text_color(self) -> str:
        """Black or white, whichever contrasts better with the label colour.

        Uses the relative-luminance approximation from WCAG
        (0.299 R + 0.587 G + 0.114 B).
        """
        r, g, b = (int(self.color[i : i + 2], 16) for i in (1, 3, 5))
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        return "#000000" if luminance > 0.6 else "#ffffff"


class Issue(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    class Priority(models.IntegerChoices):
        LOW = 1, "Low"
        MEDIUM = 2, "Medium"
        HIGH = 3, "High"
        CRITICAL = 4, "Critical"

    # The workflow as an adjacency list: state -> states reachable in one step.
    TRANSITIONS: dict[str, set[str]] = {
        Status.OPEN: {Status.IN_PROGRESS, Status.RESOLVED, Status.CLOSED},
        Status.IN_PROGRESS: {Status.OPEN, Status.RESOLVED},
        Status.RESOLVED: {Status.CLOSED, Status.OPEN},  # reopen if the fix failed
        Status.CLOSED: {Status.OPEN},
    }

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    priority = models.IntegerField(choices=Priority.choices, default=Priority.MEDIUM)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reported_issues"
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_issues",
    )
    labels = models.ManyToManyField(Label, blank=True, related_name="issues")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-priority", "-created_at"]
        indexes = [
            models.Index(fields=["status", "priority"]),
            models.Index(fields=["assignee", "status"]),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.title}"

    def get_absolute_url(self) -> str:
        return reverse("issues:detail", args=[self.pk])

    @property
    def is_active(self) -> bool:
        return self.status in (self.Status.OPEN, self.Status.IN_PROGRESS)

    def allowed_transitions(self) -> list[str]:
        """Statuses this issue may move to next, in a stable display order."""
        reachable = self.TRANSITIONS[self.status]
        return [s for s in self.Status.values if s in reachable]

    def can_transition_to(self, new_status: str) -> bool:
        return new_status in self.TRANSITIONS.get(self.status, set())

    def transition_to(self, new_status: str, actor) -> "IssueEvent":
        """Move to ``new_status`` if the workflow allows it, logging an event.

        Raises ``ValidationError`` for an illegal transition so the caller
        (a view or the API) can surface a friendly message.
        """
        if new_status not in self.Status.values:
            raise ValidationError(f"Unknown status {new_status!r}.")
        if not self.can_transition_to(new_status):
            raise ValidationError(
                f"Cannot move from {self.get_status_display()} to "
                f"{self.Status(new_status).label}."
            )
        old = self.status
        self.status = new_status
        self.save(update_fields=["status", "updated_at"])
        return IssueEvent.objects.create(
            issue=self,
            actor=actor,
            kind=IssueEvent.Kind.STATUS,
            old_value=old,
            new_value=new_status,
        )


class Comment(models.Model):
    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment by {self.author} on {self.issue}"


class IssueEvent(models.Model):
    """One entry in an issue's audit log."""

    class Kind(models.TextChoices):
        CREATED = "created", "created"
        STATUS = "status", "changed status"
        ASSIGNEE = "assignee", "changed assignee"
        PRIORITY = "priority", "changed priority"
        LABELS = "labels", "changed labels"
        TITLE = "title", "renamed"

    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    old_value = models.CharField(max_length=500, blank=True)
    new_value = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self) -> str:
        return f"{self.actor} {self.get_kind_display()} on {self.issue}"
