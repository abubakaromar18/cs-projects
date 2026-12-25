"""HTML views. Thin: parsing and rendering here, logic in services/filters."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services
from .filters import SORT_OPTIONS, filter_issues
from .forms import CommentForm, IssueForm, LabelForm, StatusForm
from .models import Issue, Label
from .permissions import can_edit, can_manage_labels


@login_required
def issue_list(request):
    issues = filter_issues(request.GET, user=request.user)
    page = Paginator(issues, settings.ISSUES_PER_PAGE).get_page(request.GET.get("page"))

    # Preserve the current filters in pagination links, minus the page number.
    query = request.GET.copy()
    query.pop("page", None)

    counts = Issue.objects.aggregate(
        active=Count("pk", filter=Q(status__in=[Issue.Status.OPEN, Issue.Status.IN_PROGRESS])),
        done=Count("pk", filter=Q(status__in=[Issue.Status.RESOLVED, Issue.Status.CLOSED])),
    )
    return render(
        request,
        "issues/issue_list.html",
        {
            "page": page,
            "query": query.urlencode(),
            "params": request.GET,
            "selected_labels": request.GET.getlist("label"),
            "labels": Label.objects.all(),
            "users": get_user_model().objects.filter(is_active=True).order_by("username"),
            "statuses": Issue.Status.choices,
            "priorities": Issue.Priority.choices,
            "sort_options": SORT_OPTIONS.keys(),
            "counts": counts,
        },
    )


@login_required
def issue_detail(request, pk):
    issue = get_object_or_404(
        Issue.objects.select_related("reporter", "assignee").prefetch_related("labels"), pk=pk
    )
    # Merge comments and events into one chronological timeline.
    timeline = sorted(
        [("comment", c) for c in issue.comments.select_related("author")]
        + [("event", e) for e in issue.events.select_related("actor")],
        key=lambda item: item[1].created_at,
    )
    return render(
        request,
        "issues/issue_detail.html",
        {
            "issue": issue,
            "timeline": timeline,
            "comment_form": CommentForm(),
            "status_form": StatusForm(issue),
            "can_edit": can_edit(request.user, issue),
            "can_self_assign": issue.assignee_id != request.user.pk
            and (issue.assignee_id is None or can_edit(request.user, issue)),
        },
    )


@login_required
def issue_create(request):
    form = IssueForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        issue = services.create_issue(
            reporter=request.user,
            title=data["title"],
            description=data["description"],
            priority=data["priority"],
            assignee=data["assignee"],
            labels=data["labels"],
        )
        messages.success(request, f"Created issue #{issue.pk}.")
        return redirect(issue)
    return render(request, "issues/issue_form.html", {"form": form, "creating": True})


@login_required
def issue_edit(request, pk):
    issue = get_object_or_404(Issue, pk=pk)
    if not can_edit(request.user, issue):
        raise PermissionDenied
    form = IssueForm(request.POST or None, instance=issue)
    if request.method == "POST" and form.is_valid():
        services.save_with_history(form, request.user)
        messages.success(request, "Issue updated.")
        return redirect(issue)
    return render(request, "issues/issue_form.html", {"form": form, "issue": issue})


@login_required
@require_POST
def issue_transition(request, pk):
    issue = get_object_or_404(Issue, pk=pk)
    if not can_edit(request.user, issue):
        raise PermissionDenied
    form = StatusForm(issue, request.POST)
    if form.is_valid():
        try:
            issue.transition_to(form.cleaned_data["status"], request.user)
            messages.success(request, f"Status is now {issue.get_status_display()}.")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
    else:
        messages.error(request, "That status change is not allowed.")
    return redirect(issue)


@login_required
@require_POST
def assign_to_me(request, pk):
    """Self-service: anyone signed in may pick up an unassigned issue."""
    issue = get_object_or_404(Issue, pk=pk)
    if issue.assignee_id and not can_edit(request.user, issue):
        raise PermissionDenied
    services.assign(issue, request.user, request.user)
    messages.success(request, "You are now the assignee.")
    return redirect(issue)


@login_required
@require_POST
def add_comment(request, pk):
    issue = get_object_or_404(Issue, pk=pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.issue = issue
        comment.author = request.user
        comment.save()
    else:
        messages.error(request, "Comment cannot be empty.")
    return redirect(issue)


@login_required
def label_list(request):
    form = LabelForm(request.POST or None)
    if request.method == "POST":
        if not can_manage_labels(request.user):
            raise PermissionDenied
        if form.is_valid():
            form.save()
            messages.success(request, "Label created.")
            return redirect("issues:labels")
    labels = Label.objects.annotate(
        open_count=Count("issues", filter=~Q(issues__status=Issue.Status.CLOSED))
    )
    return render(
        request,
        "issues/label_list.html",
        {"labels": labels, "form": form, "can_manage": can_manage_labels(request.user)},
    )
