from django.contrib import admin

from .models import Comment, Issue, IssueEvent, Label


class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0


class EventInline(admin.TabularInline):
    model = IssueEvent
    extra = 0
    readonly_fields = ["actor", "kind", "old_value", "new_value", "created_at"]
    can_delete = False


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "status", "priority", "assignee", "updated_at"]
    list_filter = ["status", "priority", "labels"]
    search_fields = ["title", "description"]
    filter_horizontal = ["labels"]
    inlines = [CommentInline, EventInline]


@admin.register(Label)
class LabelAdmin(admin.ModelAdmin):
    list_display = ["name", "color", "description"]
