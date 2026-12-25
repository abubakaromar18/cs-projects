# 131 · Bug Tracker (Django)

A small but complete issue tracker in the spirit of GitHub Issues: issues with
a status workflow, priorities, coloured labels, assignees, comments, a full
audit log of every change, filtering/search/pagination, and a JSON API, all
built on plain Django with no third-party packages.

## Features

- **Issues**: title, description, priority (Low → Critical), reporter, assignee and labels.
- **Workflow**: `open → in progress → resolved → closed`, with reopen paths, enforced by a
  transition table. Illegal moves are refused in the UI (HTTP 302 with an error message)
  and in the API (HTTP 409 listing the allowed next states).
- **Labels**: name, hex colour and description; badge text is black or white based on
  the colour's luminance. Only staff can create labels.
- **Assignees**: assign anyone through the edit form, or use "Assign to me" on an unassigned issue.
- **Activity timeline**: comments and change events (status, assignee, priority,
  labels, title) merged in time order on each issue page.
- **Filtering**: free-text search (all terms must match), status (or "active"),
  one or more labels (issues must have *all* of them), assignee (`me`, `none`, a username),
  minimum priority, and five sort orders. Filters stay in place across pages.
- **Permissions**: any signed-in user can read, file issues and comment. Only the reporter,
  the assignee or staff can edit an issue or change its status.
- **JSON API**: list (with the same filters, plus `limit`/`offset`), detail with the event log,
  and a status-transition endpoint.
- **Admin**: Django admin with inline comments and a read-only event log.
- **Demo data**: `seed_demo` creates users, labels and issues with random but repeatable histories.

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Finite state machine** as an adjacency list; BFS test proving every state is reachable | `Issue.TRANSITIONS`, `test_models.py` |
| **Event sourcing–style audit log** via *snapshot and diff* | `services.Snapshot`, `services.diff_events` |
| **Relational modelling**: FK, M2M, `on_delete` semantics (PROTECT vs SET_NULL vs CASCADE), composite indexes | `models.py` |
| **Query composition**: chained filters for AND-over-M2M, `annotate(Count)`, `distinct()` to undo join fan-out, `select_related`/`prefetch_related` to avoid N+1 queries | `filters.py` |
| **Atomic transactions** around multi-row writes | `services.create_issue`, `save_with_history` |
| **Layered architecture**: views parse and render; services hold the logic; permissions are one module | `views.py`, `api.py`, `services.py`, `permissions.py` |
| **REST semantics without a framework**: 400/401/403/404/405/409, pagination envelopes, input clamping | `api.py` |
| **Web security basics**: CSRF tokens, POST-only state changes, auth on every view, auto-escaped templates | templates, `@require_POST` |
| **Accessible colour contrast** using WCAG-style relative luminance | `Label.text_color` |

## Project layout

```
131-bug-tracker/
├── manage.py
├── Makefile / requirements.txt
├── bugtracker/            # project settings, root URLs, WSGI/ASGI
├── templates/             # base layout + login page
└── issues/
    ├── models.py          # Label, Issue (+ workflow), Comment, IssueEvent
    ├── services.py        # create / edit-with-history / assign
    ├── filters.py         # query string → queryset
    ├── permissions.py     # who may edit what
    ├── forms.py
    ├── views.py           # HTML views
    ├── api.py             # JSON API
    ├── admin.py
    ├── management/commands/seed_demo.py
    ├── templates/issues/  # list, detail, form, labels
    └── tests/             # models, filters, views + API (47 tests)
```

## Build, run, test

Requires Python 3.10+.

```bash
cd projects/131-bug-tracker
python3 -m venv .venv && source .venv/bin/activate
make install       # pip install -r requirements.txt
make run           # migrate, seed demo data, start http://127.0.0.1:8000
make test          # run the test suite
```

Sign in as `alice` (staff), `bob` or `carol`, all with password `demo-pass-123`. These
are local demo accounts made by `seed_demo`. To make your own admin account, run
`python manage.py createsuperuser`.

For anything beyond local use, set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0` and
`DJANGO_ALLOWED_HOSTS`.

## Example

Test run:

```
$ make test
Found 47 test(s).
...
Ran 47 tests in 3.9s
OK
```

API (with a logged-in session):

```
GET /issues/api/issues/?status=active&limit=2
{
  "count": 6, "limit": 2, "offset": 0,
  "results": [
    {"id": 5, "title": "Search is slow with more than 10k issues", "status": "open",
     "priority": "critical", "reporter": "alice", "assignee": "alice",
     "labels": ["needs-triage", "ui"], ...},
    ...
  ]
}

POST /issues/api/issues/5/transition/   {"status": "closed"}      → 200
POST /issues/api/issues/5/transition/   {"status": "resolved"}    → 409
{"error": "Cannot move from Closed to Resolved.", "allowed": ["open"]}
```

Useful list URLs:

```
/issues/?status=active&assignee=me
/issues/?label=bug&label=ui&priority=3
/issues/?q=login+crash&sort=comments
```

## Possible extensions

- Projects/milestones so issues are grouped and each project has its own labels.
- Email or in-app notifications for watchers when an issue they follow changes.
- `@mention` parsing and Markdown rendering in comments.
- Full-text search with PostgreSQL `SearchVector` and ranking.
- Token auth and write endpoints for the API (or a port to Django REST Framework).
- A kanban board view with drag-and-drop status changes that use the transition API.
- Burndown charts built from the `IssueEvent` log.
