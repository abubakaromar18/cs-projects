"""Every notebook must execute top to bottom, and match build_notebooks.py."""

from pathlib import Path

import pytest

nbformat = pytest.importorskip("nbformat")
nbclient = pytest.importorskip("nbclient")
pytest.importorskip("matplotlib")

ROOT = Path(__file__).resolve().parent.parent
NB_DIR = ROOT / "notebooks"
NOTEBOOKS = sorted(NB_DIR.glob("*.ipynb"))


def test_all_notebooks_present():
    import build_notebooks

    assert [p.stem for p in NOTEBOOKS] == sorted(build_notebooks.NOTEBOOKS)


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_notebook_source_in_sync(path):
    """Fails if someone edited the .ipynb directly - run `make notebooks` instead."""
    import build_notebooks

    saved = [c.source for c in nbformat.read(path, as_version=4).cells]
    assert saved == [src for _, src in build_notebooks.NOTEBOOKS[path.stem]]


@pytest.mark.slow
@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_notebook_executes(path, monkeypatch):
    monkeypatch.setenv("NTX_NO_WIDGETS", "1")
    monkeypatch.setenv("MPLBACKEND", "Agg")
    nb = nbformat.read(path, as_version=4)
    nbclient.NotebookClient(nb, timeout=300, kernel_name="python3",
                            resources={"metadata": {"path": str(NB_DIR)}}).execute()
    errors = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs if o.output_type == "error"]
    assert not errors
