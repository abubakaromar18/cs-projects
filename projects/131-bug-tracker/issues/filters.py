"""
Turn query-string parameters into a filtered, sorted ``Issue`` queryset.

Supported parameters (all optional, all combinable):

    q         full-text-ish search over title and description
    status    one status value, or "active" for open + in progress
    label     label name; repeat the parameter to require ALL given labels
    assignee  username, "me", or "none" for unassigned
    priority  minimum priority (1-4)
    sort      one of SORT_OPTIONS keys

Unknown or malformed values are ignored rather than raising, so a hand-edited
URL never produces a 500.
"""

from django.db.models import Count, Q, QuerySet

from .models import Issue

SORT_OPTIONS = {
    "priority": ("-priority", "-created_at"),
    "newest": ("-created_at",),
    "oldest": ("created_at",),
    "updated": ("-updated_at",),
    "comments": ("-num_comments", "-created_at"),
}


def filter_issues(params, user=None, queryset: QuerySet | None = None) -> QuerySet:
    qs = queryset if queryset is not None else Issue.objects.all()
    qs = qs.select_related("assignee", "reporter").prefetch_related("labels")
    qs = qs.annotate(num_comments=Count("comments", distinct=True))

    q = (params.get("q") or "").strip()
    if q:
        # Every whitespace-separated term must match title or description.
        for term in q.split():
            qs = qs.filter(Q(title__icontains=term) | Q(description__icontains=term))

    status = params.get("status") or ""
    if status == "active":
        qs = qs.filter(status__in=[Issue.Status.OPEN, Issue.Status.IN_PROGRESS])
    elif status in Issue.Status.values:
        qs = qs.filter(status=status)

    # AND semantics over labels: chain one filter per label so each join
    # must independently match.
    for name in params.getlist("label") if hasattr(params, "getlist") else params.get("label", []):
        if name:
            qs = qs.filter(labels__name=name)

    assignee = params.get("assignee") or ""
    if assignee == "none":
        qs = qs.filter(assignee__isnull=True)
    elif assignee == "me" and user is not None and user.is_authenticated:
        qs = qs.filter(assignee=user)
    elif assignee and assignee != "me":
        qs = qs.filter(assignee__username=assignee)

    try:
        min_priority = int(params.get("priority") or 0)
    except ValueError:
        min_priority = 0
    if min_priority:
        qs = qs.filter(priority__gte=min_priority)

    ordering = SORT_OPTIONS.get(params.get("sort") or "priority", SORT_OPTIONS["priority"])
    return qs.order_by(*ordering).distinct()
