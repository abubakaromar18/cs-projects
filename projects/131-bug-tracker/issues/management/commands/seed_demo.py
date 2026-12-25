"""Populate the database with demo users, labels and issues.

    python manage.py seed_demo

Creates users alice (staff), bob and carol, all with the password "demo-pass-123".
These are local demo accounts only.
"""

import random

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from issues import services
from issues.models import Comment, Issue, Label

DEMO_PASSWORD = "demo-pass-123"

LABELS = [
    ("bug", "#d73a4a", "Something isn't working"),
    ("enhancement", "#a2eeef", "New feature or request"),
    ("ui", "#fbca04", "User interface"),
    ("backend", "#0e8a16", "Server-side code"),
    ("needs-triage", "#e4e669", "Not yet reviewed"),
]

TITLES = [
    "Login form accepts empty password",
    "Dark mode toggle resets on reload",
    "Export to CSV drops unicode characters",
    "Add keyboard shortcuts for navigation",
    "Search is slow with more than 10k issues",
    "Timestamps shown in UTC instead of local time",
    "Allow filtering by multiple labels",
    "Crash when uploading a zero-byte attachment",
]


class Command(BaseCommand):
    help = "Create demo users, labels and issues."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")

    @transaction.atomic
    def handle(self, *args, seed, **options):
        rng = random.Random(seed)
        User = get_user_model()
        users = []
        for name, staff in [("alice", True), ("bob", False), ("carol", False)]:
            user, created = User.objects.get_or_create(username=name, defaults={"is_staff": staff})
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users.append(user)

        labels = [
            Label.objects.get_or_create(name=n, defaults={"color": c, "description": d})[0]
            for n, c, d in LABELS
        ]

        for title in TITLES:
            if Issue.objects.filter(title=title).exists():
                continue
            reporter = rng.choice(users)
            issue = services.create_issue(
                reporter=reporter,
                title=title,
                description=f"Steps to reproduce:\n1. ...\n2. ...\n\nReported for demo purposes.",
                priority=rng.choice(Issue.Priority.values),
                assignee=rng.choice(users + [None]),
                labels=rng.sample(labels, k=rng.randint(1, 2)),
            )
            Comment.objects.create(issue=issue, author=rng.choice(users), body="I can reproduce this.")
            # Walk a random legal path through the workflow.
            for _ in range(rng.randint(0, 2)):
                issue.transition_to(rng.choice(issue.allowed_transitions()), reporter)

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {Issue.objects.count()} issues. Sign in as alice / {DEMO_PASSWORD}."
        ))
