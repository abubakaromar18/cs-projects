import pytest
from PIL import Image


@pytest.fixture
def make(tmp_path):
    """Factory writing a small test image below tmp_path/in."""

    def factory(name, size=(400, 200), color="red", mode="RGB", **save):
        path = tmp_path / "in" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new(mode, size, color).save(path, **save)
        return path

    return factory
