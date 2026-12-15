import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from imgbatch.cli import human, main


def test_end_to_end(make, tmp_path, capsys):
    make("a.png", (2000, 1000)), make("sub/b.jpg", (300, 300))
    out = tmp_path / "out"
    assert main([str(tmp_path / "in"), "-r", "-o", str(out), "-p", "thumbnail", "-p", "web", "-j", "2"]) == 0
    with Image.open(out / "a-thumbnail.jpg") as image:
        assert (image.size, image.format) == ((200, 200), "JPEG")
    with Image.open(out / "a-web.webp") as image:
        assert (image.size, image.format) == ((1600, 800), "WEBP")
    assert (out / "sub" / "b-web.webp").exists()
    assert "4 written, 0 skipped, 0 failed" in capsys.readouterr().out


def test_flags_override_the_preset(make, tmp_path):
    assert main([str(make("a.png")), "-o", str(tmp_path), "-p", "thumbnail", "-s", "64x32", "-f", "png"]) == 0
    with Image.open(tmp_path / "a.png") as image:
        assert (image.size, image.format) == ((64, 32), "PNG")


def test_convert_only(make, tmp_path):
    assert main([str(make("a.png")), "-o", str(tmp_path), "-f", "webp"]) == 0
    with Image.open(tmp_path / "a.webp") as image:
        assert image.size == (400, 200)


def test_dry_run_writes_nothing(make, tmp_path, capsys):
    out = tmp_path / "out"
    assert main([str(make("a.png")), "-o", str(out), "-s", "10", "--dry-run"]) == 0
    assert not out.exists()
    assert "1 to write, 0 to skip" in capsys.readouterr().out


def test_json_report_and_failure_exit_code(make, tmp_path, capsys):
    make("a.png")
    (tmp_path / "in" / "bad.png").write_bytes(b"nope")
    assert main([str(tmp_path / "in"), "-o", str(tmp_path / "out"), "-s", "10", "--json"]) == 1
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["summary"] == {"done": 1, "skipped": 0, "failed": 1}
    assert report["results"][0]["size"] == [10, 5]
    assert "FAIL" in captured.err


@pytest.mark.parametrize("extra, message", [
    ([], "nothing to do"),
    (["-p", "nope"], "unknown preset"),
    (["-s", "wat"], "invalid size"),
    (["-s", "10", "--name", "../{stem}"], "relative path"),
    (["-s", "10", "-f", "png", "--max-kb", "5"], "lossy"),
])
def test_usage_errors(make, tmp_path, capsys, extra, message):
    assert main([str(make("a.png")), "-o", str(tmp_path / "out"), *extra]) == 2
    assert message in capsys.readouterr().err


def test_empty_folder_and_missing_arguments(tmp_path, capsys):
    assert main([str(tmp_path), "-o", str(tmp_path / "o"), "-s", "10"]) == 2
    assert "no images found" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["-s", "10"])


def test_list_presets(capsys):
    assert main(["--list-presets"]) == 0
    assert "thumbnail" in capsys.readouterr().out


def test_human():
    assert [human(n) for n in (5, 1536, 5 * 1024**2, 3 * 1024**3)] == ["5 B", "1.5 KB", "5.0 MB", "3.0 GB"]


def test_module_entry_point_and_sample_config():
    root = Path(__file__).parents[1]
    done = subprocess.run(
        [sys.executable, "-m", "imgbatch", "--list-presets", "--config", str(root / "samples/presets.toml")],
        env={**os.environ, "PYTHONPATH": str(root / "src")}, capture_output=True, text=True,
    )
    assert done.returncode == 0 and "polaroid" in done.stdout
