import pytest

from imgbatch.presets import BUILTIN, Preset, PresetError, load_presets


def test_override_ignores_none():
    web = BUILTIN["web"].override(quality=50, size=None)
    assert (web.quality, web.size, web.format) == (50, "1600", "webp")


@pytest.mark.parametrize("settings", [
    {"size": "huge"}, {"mode": "zoom"}, {"format": "exe"}, {"quality": 0}, {"quality": 101},
    {"quality": True}, {"quality": "high"}, {"background": "blurple"}, {"max_kb": 0},
    {"max_kb": 10, "format": "png"}, {"metadata": "some"}, {"upscale": "yes"}, {"name": "../x"},
    {"size": 1600},
])
def test_validation(settings):
    with pytest.raises(PresetError):
        Preset(**{"name": "p", "size": "100", **settings})


def test_load_from_toml(tmp_path):
    config = tmp_path / "p.toml"
    config.write_text('[presets.tiny]\nsize = "32x32"\nmode = "fill"\n[presets.web]\nsize = "900"\n')
    presets = load_presets(config)
    assert presets["tiny"] == Preset("tiny", "32x32", mode="fill")
    assert presets["web"].size == "900"  # overrides the built-in
    assert "thumbnail" in presets
    assert BUILTIN["web"].size == "1600"


@pytest.mark.parametrize("text, message", [
    ("nonsense", "not valid TOML"),
    ("x = 1", "no \\[presets"),
    ("[presets]\na = 1", "expected a table"),
    ("[presets.a]\nmode = 'fit'", "size is required"),
    ("[presets.a]\nsize = '1'\ncolour = 'red'", "unknown setting colour"),
])
def test_bad_toml(tmp_path, text, message):
    config = tmp_path / "p.toml"
    config.write_text(text)
    with pytest.raises(PresetError, match=message):
        load_presets(config)


def test_missing_config(tmp_path):
    with pytest.raises(PresetError, match="cannot read"):
        load_presets(tmp_path / "none.toml")
