"""Authorization rules, in one place so views and API agree."""

from .models import Issue


def can_edit(user, issue: Issue) -> bool:
    """Reporter, current assignee and staff may edit or move an issue."""
    if not user.is_authenticated:
        return False
    return user.is_staff or user.pk in (issue.reporter_id, issue.assignee_id)


def can_manage_labels(user) -> bool:
    return user.is_authenticated and user.is_staff
