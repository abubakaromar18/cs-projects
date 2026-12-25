import io
import json

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from issues import services
from issues.models import Comment, Issue, Label


class BaseViewTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.reporter = User.objects.create_user("rita", password="pw")
        cls.dev = User.objects.create_user("dev", password="pw")
        cls.stranger = User.objects.create_user("sam", password="pw")
        cls.admin = User.objects.create_user("ada", password="pw", is_staff=True)
        cls.bug = Label.objects.create(name="bug", color="#d73a4a")
        cls.issue = services.create_issue(reporter=cls.reporter, title="Crash on save",
                                          assignee=cls.dev, labels=[cls.bug])


class HtmlViewTests(BaseViewTest):
    def test_login_required(self):
        resp = self.client.get(reverse("issues:list"))
        self.assertRedirects(resp, f"{reverse('login')}?next={reverse('issues:list')}")

    def test_list_and_detail_render(self):
        self.client.force_login(self.stranger)
        resp = self.client.get(reverse("issues:list"))
        self.assertContains(resp, "Crash on save")
        self.assertContains(resp, "1 active")
        resp = self.client.get(self.issue.get_absolute_url())
        self.assertContains(resp, "Crash on save")
        self.assertContains(resp, "created")

    def test_create_issue(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(reverse("issues:create"), {
            "title": "New bug", "description": "desc", "priority": 3, "labels": [self.bug.pk],
        })
        issue = Issue.objects.get(title="New bug")
        self.assertRedirects(resp, issue.get_absolute_url())
        self.assertEqual(issue.reporter, self.stranger)
        self.assertEqual(list(issue.labels.all()), [self.bug])
        self.assertTrue(issue.events.filter(kind="created").exists())

    def test_create_requires_title(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(reverse("issues:create"), {"title": "", "priority": 2})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Issue.objects.filter(reporter=self.stranger).exists())

    def test_edit_permissions(self):
        url = reverse("issues:edit", args=[self.issue.pk])
        for user, expected in [(self.stranger, 403), (self.reporter, 200), (self.dev, 200), (self.admin, 200)]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, expected, user.username)

    def test_edit_logs_history(self):
        self.client.force_login(self.reporter)
        self.client.post(reverse("issues:edit", args=[self.issue.pk]), {
            "title": "Crash on save (Windows)", "description": "", "priority": 4, "assignee": "",
        })
        kinds = set(self.issue.events.values_list("kind", flat=True))
        self.assertEqual(kinds, {"created", "title", "priority", "assignee", "labels"})

    def test_transition_via_form(self):
        self.client.force_login(self.dev)
        self.client.post(reverse("issues:transition", args=[self.issue.pk]), {"status": "resolved"})
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.status, "resolved")

    def test_illegal_transition_via_form_is_rejected(self):
        self.client.force_login(self.dev)
        self.client.post(reverse("issues:transition", args=[self.issue.pk]), {"status": "closed"})
        self.client.post(reverse("issues:transition", args=[self.issue.pk]), {"status": "resolved"})
        self.issue.refresh_from_db()
        self.assertEqual(self.issue.status, "closed")

    def test_stranger_cannot_transition(self):
        self.client.force_login(self.stranger)
        resp = self.client.post(reverse("issues:transition", args=[self.issue.pk]), {"status": "resolved"})
        self.assertEqual(resp.status_code, 403)

    def test_transition_requires_post(self):
        self.client.force_login(self.dev)
        resp = self.client.get(reverse("issues:transition", args=[self.issue.pk]))
        self.assertEqual(resp.status_code, 405)

    def test_comment(self):
        self.client.force_login(self.stranger)
        self.client.post(reverse("issues:comment", args=[self.issue.pk]), {"body": "Same here"})
        self.client.post(reverse("issues:comment", args=[self.issue.pk]), {"body": ""})
        self.assertEqual(list(Comment.objects.values_list("body", flat=True)), ["Same here"])

    def test_assign_to_me(self):
        unassigned = services.create_issue(reporter=self.reporter, title="Free")
        self.client.force_login(self.stranger)
        self.client.post(reverse("issues:assign_to_me", args=[unassigned.pk]))
        unassigned.refresh_from_db()
        self.assertEqual(unassigned.assignee, self.stranger)
        # ...but cannot steal an issue already assigned to someone else.
        resp = self.client.post(reverse("issues:assign_to_me", args=[self.issue.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_only_staff_create_labels(self):
        url = reverse("issues:labels")
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(url, {"name": "ui", "color": "#ffffff"}).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(url, {"name": "ui", "color": "#ffffff"})
        self.assertTrue(Label.objects.filter(name="ui").exists())

    @override_settings(ISSUES_PER_PAGE=2)
    def test_pagination_keeps_filters(self):
        for i in range(4):
            services.create_issue(reporter=self.reporter, title=f"Extra {i}")
        self.client.force_login(self.stranger)
        resp = self.client.get(reverse("issues:list"), {"q": "Extra"})
        self.assertContains(resp, "Page 1 of 2")
        self.assertContains(resp, "?q=Extra&page=2")


class ApiTests(BaseViewTest):
    def test_api_requires_auth(self):
        resp = self.client.get(reverse("issues:api_list"))
        self.assertEqual(resp.status_code, 401)

    def test_list_shape_and_filters(self):
        self.client.force_login(self.stranger)
        services.create_issue(reporter=self.reporter, title="Other")
        data = self.client.get(reverse("issues:api_list"), {"label": "bug"}).json()
        self.assertEqual(data["count"], 1)
        item = data["results"][0]
        self.assertEqual(item["title"], "Crash on save")
        self.assertEqual(item["assignee"], "dev")
        self.assertEqual(item["labels"], ["bug"])

    def test_limit_and_bad_params(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(reverse("issues:api_list"), {"limit": "x"}).status_code, 400)
        data = self.client.get(reverse("issues:api_list"), {"limit": 1000}).json()
        self.assertEqual(data["limit"], 100)

    def test_detail_includes_events(self):
        self.client.force_login(self.stranger)
        data = self.client.get(reverse("issues:api_detail", args=[self.issue.pk])).json()
        self.assertEqual(data["events"][0]["kind"], "created")
        self.assertEqual(data["allowed_transitions"], ["in_progress", "resolved", "closed"])

    def test_detail_404(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(reverse("issues:api_detail", args=[999])).status_code, 404)

    def post_transition(self, body):
        return self.client.post(reverse("issues:api_transition", args=[self.issue.pk]),
                                data=body, content_type="application/json")

    def test_transition_ok_conflict_and_bad_request(self):
        self.client.force_login(self.dev)
        self.assertEqual(self.post_transition(json.dumps({"status": "closed"})).status_code, 200)
        resp = self.post_transition(json.dumps({"status": "resolved"}))
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["allowed"], ["open"])
        self.assertEqual(self.post_transition("not json").status_code, 400)
        self.assertEqual(self.post_transition("{}").status_code, 400)

    def test_transition_forbidden_for_stranger(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.post_transition(json.dumps({"status": "closed"})).status_code, 403)


class SeedCommandTests(TestCase):
    def test_seed_is_idempotent(self):
        call_command("seed_demo", stdout=io.StringIO())
        n = Issue.objects.count()
        call_command("seed_demo", stdout=io.StringIO())
        self.assertEqual(Issue.objects.count(), n)
        self.assertGreater(n, 0)
