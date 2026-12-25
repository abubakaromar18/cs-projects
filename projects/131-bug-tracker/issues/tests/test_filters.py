from django.contrib.auth import get_user_model
from django.http import QueryDict
from django.test import TestCase

from issues import services
from issues.filters import filter_issues
from issues.models import Comment, Issue, Label


def titles(qs):
    return sorted(i.title for i in qs)


class FilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("alice", password="x")
        cls.bob = User.objects.create_user("bob", password="x")
        bug = Label.objects.create(name="bug")
        ui = Label.objects.create(name="ui")
        P = Issue.Priority
        cls.a = services.create_issue(reporter=cls.alice, title="Login crash", description="null pointer",
                                      priority=P.CRITICAL, assignee=cls.bob, labels=[bug, ui])
        cls.b = services.create_issue(reporter=cls.alice, title="Button colour", priority=P.LOW,
                                      labels=[ui])
        cls.c = services.create_issue(reporter=cls.bob, title="Slow login", priority=P.HIGH,
                                      assignee=cls.alice, labels=[bug])
        cls.c.transition_to(Issue.Status.CLOSED, cls.bob)
        Comment.objects.create(issue=cls.b, author=cls.bob, body="1")
        Comment.objects.create(issue=cls.b, author=cls.bob, body="2")

    def f(self, qs="", user=None):
        return filter_issues(QueryDict(qs), user=user)

    def test_no_filters_returns_all_by_priority(self):
        self.assertEqual([i.title for i in self.f()], ["Login crash", "Slow login", "Button colour"])

    def test_search_is_case_insensitive_and_covers_description(self):
        self.assertEqual(titles(self.f("q=LOGIN")), ["Login crash", "Slow login"])
        self.assertEqual(titles(self.f("q=pointer")), ["Login crash"])

    def test_search_terms_are_anded(self):
        self.assertEqual(titles(self.f("q=login+slow")), ["Slow login"])

    def test_status_and_active(self):
        self.assertEqual(titles(self.f("status=closed")), ["Slow login"])
        self.assertEqual(titles(self.f("status=active")), ["Button colour", "Login crash"])

    def test_multiple_labels_require_all(self):
        self.assertEqual(titles(self.f("label=ui")), ["Button colour", "Login crash"])
        self.assertEqual(titles(self.f("label=ui&label=bug")), ["Login crash"])

    def test_assignee_variants(self):
        self.assertEqual(titles(self.f("assignee=bob")), ["Login crash"])
        self.assertEqual(titles(self.f("assignee=none")), ["Button colour"])
        self.assertEqual(titles(self.f("assignee=me", user=self.alice)), ["Slow login"])

    def test_min_priority(self):
        self.assertEqual(titles(self.f("priority=3")), ["Login crash", "Slow login"])

    def test_sort_by_comments(self):
        self.assertEqual(self.f("sort=comments")[0].title, "Button colour")
        self.assertEqual(self.f("sort=comments")[0].num_comments, 2)

    def test_garbage_params_are_ignored(self):
        self.assertEqual(len(self.f("status=bogus&priority=abc&sort=nope")), 3)

    def test_label_join_does_not_duplicate_rows(self):
        self.assertEqual(self.f("q=login").count(), 2)
