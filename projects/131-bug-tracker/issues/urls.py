from django.urls import path

from . import api, views

app_name = "issues"

urlpatterns = [
    path("", views.issue_list, name="list"),
    path("new/", views.issue_create, name="create"),
    path("<int:pk>/", views.issue_detail, name="detail"),
    path("<int:pk>/edit/", views.issue_edit, name="edit"),
    path("<int:pk>/transition/", views.issue_transition, name="transition"),
    path("<int:pk>/assign-to-me/", views.assign_to_me, name="assign_to_me"),
    path("<int:pk>/comment/", views.add_comment, name="comment"),
    path("labels/", views.label_list, name="labels"),
    # JSON API
    path("api/issues/", api.issue_list, name="api_list"),
    path("api/issues/<int:pk>/", api.issue_detail, name="api_detail"),
    path("api/issues/<int:pk>/transition/", api.issue_transition, name="api_transition"),
]
