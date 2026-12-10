import pytest

from pomodoro.schedule import Config, Phase, next_phase, plan

W, S, L = Phase.WORK, Phase.SHORT_BREAK, Phase.LONG_BREAK


def test_classic_four_block_cycle_skips_final_break():
    assert list(plan(Config(), 4)) == [W, S, W, S, W, S, W]


def test_long_break_after_every_fourth_block():
    assert list(plan(Config(), 5)) == [W, S, W, S, W, S, W, L, W]


def test_keep_final_break():
    assert list(plan(Config(long_every=2), 2, skip_final_break=False)) == [W, S, W, L]


def test_long_every_one_means_only_long_breaks():
    assert list(plan(Config(long_every=1), 3)) == [W, L, W, L, W]


def test_zero_blocks_yields_nothing():
    assert list(plan(Config(), 0)) == []


def test_next_phase_from_break_is_work():
    assert next_phase(S, 1, Config()) is W
    assert next_phase(L, 4, Config()) is W


def test_seconds_conversion():
    cfg = Config(work=0.5, short_break=1, long_break=2)
    assert cfg.seconds(W) == 30
    assert cfg.seconds(S) == 60
    assert cfg.seconds(L) == 120


@pytest.mark.parametrize("kwargs", [{"work": 0}, {"short_break": -1}, {"long_every": 0}])
def test_invalid_config(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)
