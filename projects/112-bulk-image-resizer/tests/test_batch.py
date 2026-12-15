import os
from pathlib import Path

import pytest

from imgbatch.batch import PlanError, check_template, discover, plan, run
from imgbatch.presets import Preset

SMALL = Preset("small", "50")
WEBP = Preset("webp", "50", format="webp")


def names(items):
    return [item.path.name for item in items]


def test_discover(make, tmp_path):
    make("b.png"), make("a.JPG"), make("sub/c.png"), make(".hidden.png"), make(".cache/d.png")
    root = tmp_path / "in"
    (root / "notes.txt").write_text("hi")
    out = tmp_path / "out"
    assert names(discover([root], False, out)) == ["a.JPG", "b.png"]
    found = discover([root, root / "b.png"], True, out)  # b.png is not repeated
    assert names(found) == ["a.JPG", "b.png", "c.png"]
    assert found[2].folder == Path("sub")


def test_discover_ignores_nested_output(make, tmp_path):
    make("a.png"), make("out/a.png")
    root = tmp_path / "in"
    assert len(discover([root], True, root / "out")) == 1


def test_discover_missing(tmp_path):
    with pytest.raises(PlanError, match="no such file"):
        discover([tmp_path / "nope"], False, tmp_path)


def test_plan_mirrors_folders_and_resolves_clashes(make, tmp_path):
    make("a.jpg"), make("a.png"), make("sub/a.png")
    out = tmp_path / "out"
    jobs = plan(discover([tmp_path / "in"], True, out), [WEBP], out)
    assert [str(j.target.relative_to(out)) for j in jobs] == [
        "a.webp", "a-2.webp", os.path.join("sub", "a.webp")]


def test_plan_several_presets_and_template(make, tmp_path):
    sources = discover([make("a.jpg")], False, tmp_path)
    assert [j.target.name for j in plan(sources, [SMALL, WEBP], tmp_path)] == ["a-small.jpg", "a-webp.webp"]
    jobs = plan(sources, [SMALL, WEBP], tmp_path, "{preset}/{index:03}.{ext}")
    assert jobs[0].target == tmp_path / "small" / "001.jpg"


def test_plan_refuses_to_overwrite_a_source(make, tmp_path):
    make("a.png")
    root = tmp_path / "in"
    with pytest.raises(PlanError, match="source images"):
        plan(discover([root], False, root), [SMALL], root, existing="overwrite")


@pytest.mark.parametrize("template", ["", "../{stem}", "/tmp/{stem}", "{nope}", "{stem", "C:/x", "{}"])
def test_bad_templates(template):
    with pytest.raises(PlanError):
        check_template(template)


def test_bad_format_spec_is_reported(make, tmp_path):
    with pytest.raises(PlanError):
        plan(discover([make("a.png")], False, tmp_path), [SMALL], tmp_path, "{stem:03d}.png")


def test_existing_policies(make, tmp_path):
    source, out = make("a.png"), tmp_path / "out"
    out.mkdir()
    (out / "a.png").write_bytes(b"old")
    sources = discover([source], False, out)

    def skipped(policy):
        return plan(sources, [SMALL], out, existing=policy)[0].skip

    assert skipped("skip") and not skipped("overwrite")
    os.utime(source, (1000, 1000)), os.utime(out / "a.png", (2000, 2000))
    assert skipped("update")
    os.utime(source, (3000, 3000))
    assert not skipped("update")


@pytest.mark.parametrize("workers", [1, 3])
def test_one_bad_file_does_not_stop_the_batch(make, tmp_path, workers):
    for i in range(5):
        make(f"{i}.png")
    (tmp_path / "in" / "bad.png").write_bytes(b"not an image")
    truncated = make("cut.jpg")
    truncated.write_bytes(truncated.read_bytes()[:700])
    out = tmp_path / "out"
    results = list(run(plan(discover([tmp_path / "in"], False, out), [SMALL], out), workers))
    status = {r.job.source.name: r.status for r in results}
    assert status.pop("bad.png") == status.pop("cut.jpg") == "failed"
    assert set(status.values()) == {"done"} and len(status) == 5
    assert sorted(os.listdir(out)) == [f"{i}.png" for i in range(5)]
