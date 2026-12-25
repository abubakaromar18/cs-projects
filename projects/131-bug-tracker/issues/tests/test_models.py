from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from issues import services
from issues.models import Issue, IssueEvent, Label

S = Issue.Status


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("dev", password="x")

    def make(self, **kw):
        return services.create_issue(reporter=self.user, title="Broken", **kw)

    def test_new_issue_is_open_and_logs_created_event(self):
        issue = self.make()
        self.assertEqual(issue.status, S.OPEN)
        self.assertEqual(list(issue.events.values_list("kind", flat=True)), ["created"])

    def test_legal_transition_updates_status_and_logs(self):
        issue = self.make()
        event = issue.transition_to(S.IN_PROGRESS, self.user)
        issue.refresh_from_db()
        self.assertEqual(issue.status, S.IN_PROGRESS)
        self.assertEqual((event.old_value, event.new_value), ("open", "in_progress"))

    def test_illegal_transition_raises_and_leaves_status(self):
        issue = self.make()
        issue.transition_to(S.CLOSED, self.user)
        with self.assertRaises(ValidationError):
            issue.transition_to(S.RESOLVED, self.user)
        issue.refresh_from_db()
        self.assertEqual(issue.status, S.CLOSED)

    def test_unknown_status_rejected(self):
        with self.assertRaises(ValidationError):
            self.make().transition_to("archived", self.user)

    def test_full_lifecycle_including_reopen(self):
        issue = self.make()
        for s in (S.IN_PROGRESS, S.RESOLVED, S.OPEN, S.RESOLVED, S.CLOSED, S.OPEN):
            issue.transition_to(s, self.user)
        self.assertEqual(issue.events.filter(kind=IssueEvent.Kind.STATUS).count(), 6)

    def test_every_state_is_reachable_from_open(self):
        # Breadth-first search over the transition graph.
        seen, frontier = {S.OPEN}, [S.OPEN]
        while frontier:
            nxt = []
            for s in frontier:
                for t in Issue.TRANSITIONS[s]:
                    if t not in seen:
                        seen.add(t)
                        nxt.append(t)
            frontier = nxt
        self.assertEqual(seen, set(S.values))

    def test_every_state_can_return_to_open(self):
        for s in S.values:
            if s != S.OPEN:
                self.assertIn(S.OPEN, Issue.TRANSITIONS[s], s)

    def test_allowed_transitions_order_is_stable(self):
        self.assertEqual(self.make().allowed_transitions(), ["in_progress", "resolved", "closed"])

    def test_is_active(self):
        issue = self.make()
        self.assertTrue(issue.is_active)
        issue.transition_to(S.RESOLVED, self.user)
        self.assertFalse(issue.is_active)


class LabelTests(TestCase):
    def test_text_color_contrast(self):
        self.assertEqual(Label(name="a", color="#ffffff").text_color, "#000000")
        self.assertEqual(Label(name="b", color="#000000").text_color, "#ffffff")
        self.assertEqual(Label(name="c", color="#d73a4a").text_color, "#ffffff")

    def test_color_validation(self):
        with self.assertRaises(ValidationError):
            Label(name="bad", color="red").full_clean()
        Label(name="ok", color="#A1b2C3").full_clean()


class HistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("alice", password="x")
        cls.bob = User.objects.create_user("bob", password="x")
        cls.bug = Label.objects.create(name="bug")
        cls.ui = Label.objects.create(name="ui")

    def test_assign_records_usernames(self):
        issue = services.create_issue(reporter=self.alice, title="T")
        services.assign(issue, self.bob, self.alice)
        services.assign(issue, None, self.alice)
        events = issue.events.filter(kind="assignee")
        self.assertEqual([(e.old_value, e.new_value) for e in events], [("", "bob"), ("bob", "")])

    def test_diff_detects_each_field(self):
        issue = services.create_issue(reporter=self.alice, title="Old", labels=[self.bug])
        before = services.Snapshot.of(issue)
        issue.title = "New"
        issue.priority = Issue.Priority.CRITICAL
        issue.assignee = self.bob
        issue.save()
        issue.labels.set([self.bug, self.ui])
        events = services.diff_events(issue, before, services.Snapshot.of(issue), self.alice)
        got = {e.kind: (e.old_value, e.new_value) for e in events}
        self.assertEqual(
            got,
            {
                "title": ("Old", "New"),
                "priority": ("Medium", "Critical"),
                "assignee": ("", "bob"),
                "labels": ("bug", "bug, ui"),
            },
        )

    def test_no_changes_no_events(self):
        issue = services.create_issue(reporter=self.alice, title="Same")
        snap = services.Snapshot.of(issue)
        self.assertEqual(services.diff_events(issue, snap, snap, self.alice), [])

    def test_get_or_create_labels(self):
        labels = services.get_or_create_labels(["bug", " new ", ""])
        self.assertEqual([l.name for l in labels], ["bug", "new"])
        self.assertEqual(Label.objects.count(), 3)
