from histan.aliases import (
    AliasSuggestion, count_prefixes, make_name, parse_existing_aliases, suggest_aliases,
)
from histan.parser import HistoryEntry


def H(*cmds):
    return [HistoryEntry(c) for c in cmds]


def test_count_prefixes_stops_at_variable_tokens():
    counts = count_prefixes(H("git add src/app.py", "git add -A", "FOO=1 make"))
    assert counts[("git",)] == 2
    assert counts[("git", "add")] == 2
    assert counts[("git", "add", "-A")] == 1
    assert ("git", "add", "src/app.py") not in counts
    assert ("make",) not in counts  # leading assignment segments are skipped


def test_make_name_initials_and_collisions():
    assert make_name(["git", "commit", "-m"], set()) == "gcm"
    assert make_name(["git", "status"], set()) == "gst"      # "gs" is ghostscript
    assert make_name(["kubectl"], set()) == "kb"
    assert make_name(["git", "commit"], {"gc"}) == "gco"
    assert make_name(["a", "b"], {"ab"}) == "ab2"


def test_suggestions_rank_by_savings():
    history = H(*(["docker compose up -d"] * 10 + ["git status"] * 4 + ["ls"] * 50))
    result = suggest_aliases(history)
    assert result[0] == AliasSuggestion("dcud", "docker compose up -d", 10)
    assert result[0].keystrokes_saved == 10 * (20 - 4)
    assert [s.expansion for s in result] == ["docker compose up -d", "git status"]
    assert all(s.expansion != "ls" for s in result)  # too short to be worth it


def test_redundant_prefixes_collapse_but_distinct_ones_survive():
    # "docker compose" is always followed by "up -d": one alias is enough.
    result = suggest_aliases(H(*["docker compose up -d"] * 10))
    assert [s.expansion for s in result] == ["docker compose up -d"]
    # "git commit" is used far more than "git commit --amend": keep both.
    hist = H(*(["git commit"] * 20 + ["git commit --amend"] * 6))
    exp = {s.expansion for s in suggest_aliases(hist)}
    assert {"git commit", "git commit --amend"} <= exp


def test_min_count_and_existing_aliases():
    hist = H(*["git status"] * 5)
    assert suggest_aliases(hist, min_count=6) == []
    existing = parse_existing_aliases("alias gst='git status'\nalias ll='ls -l'\n")
    assert existing == {"gst": "git status", "ll": "ls -l"}
    assert suggest_aliases(hist, existing=existing) == []


def test_names_do_not_shadow_programs():
    hist = H(*["git status"] * 5, "gst --version")
    result = suggest_aliases(hist, known_programs={"gst", "git"})
    assert result[0].name not in {"gst", "gs"}


def test_as_shell_quotes():
    assert AliasSuggestion("gcm", "git commit -m", 3).as_shell() == "alias gcm='git commit -m'"
