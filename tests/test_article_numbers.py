"""Zenn記事「ロボット用モータは熱で止まる」に載せた数値を再現するテスト。"""

import math

import pytest

from motorheat import (
    available_motors,
    continuous_torque,
    first_order_seconds,
    load_motor,
    rms_torque,
    second_run,
    seconds_until_limit,
    winding_temp_from_resistance,
)
from motorheat.cli import main


@pytest.fixture(scope="module")
def m():
    return load_motor("maxon_ec45flat_70w_24v")


def test_bundled_motor_listed():
    assert "maxon_ec45flat_70w_24v" in available_motors()


def test_resistance_at_125c(m):
    assert m.resistance(125.0) == pytest.approx(0.798, abs=0.001)


def test_heat_capacities(m):
    assert m.c_w == pytest.approx(6.5, abs=0.05)
    assert m.c_h == pytest.approx(49.8, abs=0.1)


@pytest.mark.parametrize(
    "ambient, rise, expected_mnm",
    [(25.0, True, 149), (40.0, True, 138), (25.0, False, 176)],
)
def test_continuous_torque(m, ambient, rise, expected_mnm):
    assert continuous_torque(m, ambient, rise) * 1e3 == pytest.approx(expected_mnm, abs=0.6)


@pytest.mark.parametrize("torque, expected_s", [(0.402, 10.8), (0.268, 28.5)])
def test_seconds_until_limit_two_node(m, torque, expected_s):
    assert seconds_until_limit(m, torque) == pytest.approx(expected_s, abs=0.05)


def test_below_continuous_never_reaches_limit(m):
    assert math.isinf(seconds_until_limit(m, 0.130))


@pytest.mark.parametrize("torque, expected_s", [(0.402, 13), (0.268, 39)])
def test_first_order_formula(m, torque, expected_s):
    assert first_order_seconds(m, torque) == pytest.approx(expected_s, abs=0.5)


@pytest.mark.parametrize(
    "rest, temp_c, second_s",
    [(10.0, 105, 2.1), (60.0, 55, 7.3)],
)
def test_second_run(m, rest, temp_c, second_s):
    r = second_run(m, 0.402, rest)
    assert r["first_s"] == pytest.approx(10.8, abs=0.05)
    assert r["t_w_restart_c"] == pytest.approx(temp_c, abs=1.0)
    assert r["second_s"] == pytest.approx(second_s, abs=0.1)


def test_rms_cycle():
    cycle = [(300, 0.5), (150, 1.5), (300, 0.5), (30, 2.0)]
    assert rms_torque(cycle) == pytest.approx(167, abs=0.5)
    # 休止を延ばすと 134 mNm 以下に収まる（境目は約 4.6 s）
    assert rms_torque([(300, 0.5), (150, 1.5), (300, 0.5), (30, 4.7)]) <= 134


def test_resistance_method_roundtrip(m):
    assert winding_temp_from_resistance(m.resistance(80.0), m.r25_ohm) == pytest.approx(80.0)


def test_cli_hold(capsys):
    main(["hold", "-m", "maxon_ec45flat_70w_24v", "-t", "402"])
    assert "10.8 s" in capsys.readouterr().out


def test_cli_rest(capsys):
    main(["rest", "-m", "maxon_ec45flat_70w_24v", "-t", "402", "--rest", "10"])
    out = capsys.readouterr().out
    assert "2.1 s" in out
    assert "105 °C" in out
