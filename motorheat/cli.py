"""コマンドライン。トルクは mNm、温度は °C で入出力する。

    motor-heat list
    motor-heat info  -m maxon_ec45flat_70w_24v [--ambient 40]
    motor-heat hold  -m maxon_ec45flat_70w_24v -t 402 [--tw 25 --th 25 --ambient 25]
    motor-heat rest  -m maxon_ec45flat_70w_24v -t 402 --rest 10
    motor-heat rms   -m maxon_ec45flat_70w_24v --cycle 300:0.5 150:1.5 300:0.5 30:2
"""

from __future__ import annotations

import argparse
import math
import sys

from . import model


def _fmt_s(s: float) -> str:
    return "上限に届かない（連続で出せる）" if math.isinf(s) else f"{s:.1f} s"


def _cmd_list(_: argparse.Namespace) -> None:
    for name in model.available_motors():
        print(name)


def _cmd_info(a: argparse.Namespace) -> None:
    m = model.load_motor(a.motor)
    print(m.name)
    print(f"  巻線の熱容量 C_w ≈ {m.c_w:.1f} J/K, ハウジング C_h ≈ {m.c_h:.1f} J/K")
    print(f"  {m.t_max_c:.0f} °C での抵抗 = {m.resistance(m.t_max_c):.3f} Ω")
    print(f"  連続トルク（周囲 {a.ambient:.0f} °C、抵抗の温度上昇あり）: "
          f"{model.continuous_torque(m, a.ambient) * 1e3:.0f} mNm")
    print(f"  連続トルク（周囲 {a.ambient:.0f} °C、抵抗を 25 °C のまま）: "
          f"{model.continuous_torque(m, a.ambient, resistance_rise=False) * 1e3:.0f} mNm")
    if m.rated_torque_nm is not None:
        print(f"  データシートの定格トルク: {m.rated_torque_nm * 1e3:.0f} mNm")


def _cmd_hold(a: argparse.Namespace) -> None:
    m = model.load_motor(a.motor)
    tq = a.torque * 1e-3
    tw = a.ambient if a.tw is None else a.tw
    th = a.ambient if a.th is None else a.th
    s = model.seconds_until_limit(m, tq, tw, th, a.ambient)
    print(f"{a.torque:.0f} mNm を 巻線 {tw:.0f} °C / ハウジング {th:.0f} °C から保持: {_fmt_s(s)}")
    if a.tw is None and a.th is None:
        s1 = model.first_order_seconds(m, tq, 0.0, a.ambient)
        print(f"  参考: 1次遅れの簡単な式では {_fmt_s(s1)}")


def _cmd_rest(a: argparse.Namespace) -> None:
    m = model.load_motor(a.motor)
    r = model.second_run(m, a.torque * 1e-3, a.rest, a.ambient)
    print(f"1回目（冷えた状態から）: {_fmt_s(r['first_s'])}")
    print(f"{a.rest:g} 秒休んだあとの巻線温度: {r['t_w_restart_c']:.0f} °C")
    print(f"2回目に保持できる時間: {_fmt_s(r['second_s'])}")


def _parse_cycle(items: list[str]) -> list[tuple[float, float]]:
    out = []
    for it in items:
        try:
            tq, t = it.split(":")
            out.append((float(tq), float(t)))
        except ValueError:
            raise SystemExit(f"--cycle は トルク[mNm]:時間[s] の形で書いてください: {it}")
    return out


def _cmd_rms(a: argparse.Namespace) -> None:
    seg = _parse_cycle(a.cycle)
    trms = model.rms_torque(seg)
    print(f"RMS トルク: {trms:.0f} mNm")
    if a.motor:
        m = model.load_motor(a.motor)
        limit = (m.rated_torque_nm if m.rated_torque_nm is not None
                 else model.continuous_torque(m, a.ambient)) * 1e3
        ok = "収まる" if trms <= limit else "超える"
        print(f"  基準 {limit:.0f} mNm を{ok}")
        print(f"  （周期が巻線の熱時定数 {m.tau_w_s:g} s より十分短いときに使える判定です）")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="motor-heat",
                                description="データシートの値から、モータが熱で止まるまでの時間を見積もる")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="同梱のモータ定義を表示").set_defaults(func=_cmd_list)

    def common(sp: argparse.ArgumentParser, motor_required: bool = True) -> None:
        sp.add_argument("-m", "--motor", required=motor_required,
                        help="同梱のモータ名、または TOML ファイルのパス")
        sp.add_argument("--ambient", type=float, default=25.0, help="周囲温度 [°C]（既定 25）")

    sp = sub.add_parser("info", help="連続トルクなど")
    common(sp)
    sp.set_defaults(func=_cmd_info)

    sp = sub.add_parser("hold", help="このトルクをあと何秒保持できるか")
    common(sp)
    sp.add_argument("-t", "--torque", type=float, required=True, help="保持トルク [mNm]")
    sp.add_argument("--tw", type=float, help="今の巻線温度 [°C]（既定は周囲温度）")
    sp.add_argument("--th", type=float, help="今のハウジング温度 [°C]（既定は周囲温度）")
    sp.set_defaults(func=_cmd_hold)

    sp = sub.add_parser("rest", help="上限まで保持→休止→2回目は何秒もつか")
    common(sp)
    sp.add_argument("-t", "--torque", type=float, required=True, help="保持トルク [mNm]")
    sp.add_argument("--rest", type=float, required=True, help="休む時間 [s]")
    sp.set_defaults(func=_cmd_rest)

    sp = sub.add_parser("rms", help="繰り返し動作の RMS トルク")
    common(sp, motor_required=False)
    sp.add_argument("--cycle", nargs="+", required=True, metavar="T:S",
                    help="トルク[mNm]:時間[s] を区間ごとに並べる")
    sp.set_defaults(func=_cmd_rms)

    a = p.parse_args(argv)
    try:
        a.func(a)
    except FileNotFoundError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
