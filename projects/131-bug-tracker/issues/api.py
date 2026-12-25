"""
A small JSON API built on plain Django (no DRF), to show what a REST layer
does under the hood: serialization, status codes, method dispatch and
authentication.

    GET  /issues/api/issues/                 list (accepts the same filters as the UI)
    GET  /issues/api/issues/<id>/            detail, including the event log
    POST /issues/api/issues/<id>/transition/ body: {"status": "resolved"}
"""

import json

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from .filters import filter_issues
from .models import Issue
from .permissions import can_edit

MAX_LIMIT = 100


def _api_login_required(view):
    """Like @login_required, but answers 401 JSON instead of redirecting."""

    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "authentication required"}, status=401)
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return wrapper


def serialize_issue(issue: Issue, *, detail: bool = False) -> dict:
    data = {
        "id": issue.pk,
        "title": issue.title,
        "status": issue.status,
        "priority": issue.get_priority_display().lower(),
        "reporter": issue.reporter.get_username(),
        "assignee": issue.assignee.get_username() if issue.assignee else None,
        "labels": [label.name for label in issue.labels.all()],
        "created_at": issue.created_at.isoformat(),
        "updated_at": issue.updated_at.isoformat(),
    }
    if detail:
        data["description"] = issue.description
        data["allowed_transitions"] = issue.allowed_transitions()
        data["events"] = [
            {
                "kind": e.kind,
                "actor": e.actor.get_username() if e.actor else None,
                "old": e.old_value,
                "new": e.new_value,
                "at": e.created_at.isoformat(),
            }
            for e in issue.events.select_related("actor")
        ]
    return data


@require_GET
@_api_login_required
def issue_list(request):
    try:
        limit = min(max(int(request.GET.get("limit", 50)), 1), MAX_LIMIT)
        offset = max(int(request.GET.get("offset", 0)), 0)
    except ValueError:
        return JsonResponse({"error": "limit and offset must be integers"}, status=400)
    qs = filter_issues(request.GET, user=request.user)
    total = qs.count()
    results = [serialize_issue(i) for i in qs[offset : offset + limit]]
    return JsonResponse({"count": total, "limit": limit, "offset": offset, "results": results})


@require_GET
@_api_login_required
def issue_detail(request, pk):
    issue = get_object_or_404(
        Issue.objects.select_related("reporter", "assignee").prefetch_related("labels"), pk=pk
    )
    return JsonResponse(serialize_issue(issue, detail=True))


@require_POST
@_api_login_required
def issue_transition(request, pk):
    issue = get_object_or_404(Issue, pk=pk)
    if not can_edit(request.user, issue):
        return JsonResponse({"error": "forbidden"}, status=403)
    try:
        payload = json.loads(request.body or b"{}")
        new_status = payload["status"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return JsonResponse({"error": 'body must be JSON like {"status": "resolved"}'}, status=400)
    try:
        issue.transition_to(new_status, request.user)
    except ValidationError as exc:
        return JsonResponse(
            {"error": " ".join(exc.messages), "allowed": issue.allowed_transitions()}, status=409
        )
    return JsonResponse(serialize_issue(issue, detail=True))
