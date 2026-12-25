"""
Business operations on issues, kept out of the views so they can be reused
by the HTML views, the JSON API and the management commands alike.

The central idea is *snapshot and diff*: before an edit we take a snapshot of
the tracked fields, after saving we compare, and every difference becomes an
``IssueEvent``. That gives a complete audit log without signals or triggers.
"""

from dataclasses import dataclass

from django.db import transaction

from .models import Issue, IssueEvent, Label


@dataclass(frozen=True)
class Snapshot:
    title: str
    priority: int
    assignee_id: int | None
    label_names: frozenset[str]

    @classmethod
    def of(cls, issue: Issue) -> "Snapshot":
        labels = frozenset(issue.labels.values_list("name", flat=True)) if issue.pk else frozenset()
        return cls(issue.title, issue.priority, issue.assignee_id, labels)


def _username(user_id, users_by_id) -> str:
    if user_id is None:
        return ""
    user = users_by_id.get(user_id)
    return user.get_username() if user else str(user_id)


def diff_events(issue: Issue, before: Snapshot, after: Snapshot, actor) -> list[IssueEvent]:
    """Return (unsaved) events describing how ``before`` became ``after``."""
    events: list[IssueEvent] = []

    def add(kind, old, new):
        events.append(
            IssueEvent(issue=issue, actor=actor, kind=kind, old_value=str(old), new_value=str(new))
        )

    if before.title != after.title:
        add(IssueEvent.Kind.TITLE, before.title, after.title)
    if before.priority != after.priority:
        add(
            IssueEvent.Kind.PRIORITY,
            Issue.Priority(before.priority).label,
            Issue.Priority(after.priority).label,
        )
    if before.assignee_id != after.assignee_id:
        from django.contrib.auth import get_user_model

        ids = {i for i in (before.assignee_id, after.assignee_id) if i is not None}
        users = get_user_model().objects.in_bulk(ids)
        add(
            IssueEvent.Kind.ASSIGNEE,
            _username(before.assignee_id, users),
            _username(after.assignee_id, users),
        )
    if before.label_names != after.label_names:
        add(
            IssueEvent.Kind.LABELS,
            ", ".join(sorted(before.label_names)),
            ", ".join(sorted(after.label_names)),
        )
    return events


@transaction.atomic
def create_issue(*, reporter, title, description="", priority=Issue.Priority.MEDIUM,
                 assignee=None, labels=()) -> Issue:
    issue = Issue.objects.create(
        title=title,
        description=description,
        priority=priority,
        reporter=reporter,
        assignee=assignee,
    )
    if labels:
        issue.labels.set(labels)
    IssueEvent.objects.create(issue=issue, actor=reporter, kind=IssueEvent.Kind.CREATED)
    return issue


@transaction.atomic
def save_with_history(form, actor) -> Issue:
    """Save a bound, valid ``IssueForm`` for an existing issue and log diffs."""
    issue = form.instance
    # The form has already mutated the instance's scalar fields during
    # validation, so read the "before" state fresh from the database.
    before = Snapshot.of(Issue.objects.get(pk=issue.pk))
    issue = form.save()
    after = Snapshot.of(issue)
    IssueEvent.objects.bulk_create(diff_events(issue, before, after, actor))
    return issue


def assign(issue: Issue, assignee, actor) -> Issue:
    """Assign (or unassign with ``None``) and record the change."""
    before = Snapshot.of(issue)
    issue.assignee = assignee
    issue.save(update_fields=["assignee", "updated_at"])
    IssueEvent.objects.bulk_create(diff_events(issue, before, Snapshot.of(issue), actor))
    return issue


def get_or_create_labels(names) -> list[Label]:
    """Resolve label names, creating any that don't exist yet."""
    result = []
    for name in names:
        name = name.strip()
        if name:
            label, _ = Label.objects.get_or_create(name=name)
            result.append(label)
    return result
