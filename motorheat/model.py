"""2ノード熱モデル（巻線・ハウジング）と、巻線抵抗の温度上昇。

    発熱 P → [巻線 C_w] --R_th2-- [ハウジング C_h] --R_th1-- 周囲 T_a

単位は SI（Nm, A, Ω, K/W, s, °C）。停止中の保持を想定し、鉄損と摩擦損は入れていない。
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Iterable, Sequence

ALPHA_CU = 0.00393  # 銅の抵抗温度係数 [1/K]（20〜25 °C 付近の値）
T_REF_C = 25.0      # データシートの抵抗の基準温度 [°C]


@dataclass(frozen=True)
class Motor:
    """熱の計算に使うデータシートの値。"""

    name: str
    r25_ohm: float          # 端子間抵抗 (25 °C) [Ω]
    kt_nm_per_a: float      # トルク定数 [Nm/A]
    rth_wh_k_per_w: float   # 熱抵抗 巻線-ハウジング [K/W]
    rth_ha_k_per_w: float   # 熱抵抗 ハウジング-周囲 [K/W]
    tau_w_s: float          # 巻線の熱時定数 [s]
    tau_m_s: float          # モータの熱時定数 [s]
    t_max_c: float          # 最大巻線温度 [°C]
    rated_torque_nm: float | None = None
    rated_current_a: float | None = None

    @property
    def c_w(self) -> float:
        """巻線の熱容量 [J/K]（τ_w / R_th2 による近似）。"""
        return self.tau_w_s / self.rth_wh_k_per_w

    @property
    def c_h(self) -> float:
        """ハウジングの熱容量 [J/K]（τ_m / R_th1 による近似）。"""
        return self.tau_m_s / self.rth_ha_k_per_w

    def resistance(self, t_w_c: float, alpha: float = ALPHA_CU) -> float:
        """巻線温度 t_w_c [°C] での端子間抵抗 [Ω]。"""
        return self.r25_ohm * (1.0 + alpha * (t_w_c - T_REF_C))


# ---------------------------------------------------------------- 読み込み

_MOTOR_DIR = "motors"


def available_motors() -> list[str]:
    """同梱しているモータ定義の名前の一覧。"""
    root = resources.files(__package__).joinpath(_MOTOR_DIR)
    return sorted(p.name.removesuffix(".toml") for p in root.iterdir() if p.name.endswith(".toml"))


def load_motor(name_or_path: str | Path) -> Motor:
    """同梱のモータ名、または TOML ファイルのパスからモータを読み込む。"""
    path = Path(name_or_path)
    if path.suffix == ".toml" and path.exists():
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    else:
        res = resources.files(__package__).joinpath(_MOTOR_DIR, f"{name_or_path}.toml")
        if not res.is_file():
            raise FileNotFoundError(
                f"モータ '{name_or_path}' が見つかりません。同梱: {', '.join(available_motors())}"
            )
        data = tomllib.loads(res.read_text(encoding="utf-8"))
    return Motor(**data)


# ---------------------------------------------------------------- 定常（連続トルク）

def continuous_torque(motor: Motor, t_amb_c: float = 25.0, resistance_rise: bool = True) -> float:
    """最大巻線温度で熱が釣り合う連続トルク [Nm]。

    resistance_rise=False にすると、抵抗を 25 °C のまま計算する（記事の「忘れた場合」）。
    """
    r = motor.resistance(motor.t_max_c) if resistance_rise else motor.r25_ohm
    rth = motor.rth_wh_k_per_w + motor.rth_ha_k_per_w
    i_cont = math.sqrt((motor.t_max_c - t_amb_c) / (rth * r))
    return motor.kt_nm_per_a * i_cont


# ---------------------------------------------------------------- 過渡（あと何秒）

def first_order_seconds(motor: Motor, torque_nm: float, theta_now_k: float = 0.0,
                        t_amb_c: float = 25.0) -> float:
    """巻線だけの1次遅れで見た残り時間 [s]（簡単な式）。

    ハウジングは周囲温度のまま、抵抗は 25 °C のままとみなす。
    theta_now_k は巻線のハウジングに対する今の温度上昇 [K]。
    抵抗の温度上昇を見ないので、時間を長めに見積もる。
    """
    p = motor.r25_ohm * (torque_nm / motor.kt_nm_per_a) ** 2
    theta_inf = p * motor.rth_wh_k_per_w
    theta_lim = motor.t_max_c - t_amb_c
    if theta_now_k >= theta_lim:
        return 0.0
    if theta_inf <= theta_lim:
        return math.inf
    return motor.tau_w_s * math.log((theta_inf - theta_now_k) / (theta_inf - theta_lim))


def _step(motor: Motor, t_w: float, t_h: float, torque_nm: float, t_amb_c: float,
          dt: float) -> tuple[float, float]:
    """2ノード熱モデルを dt だけ前進オイラーで進める。"""
    i = torque_nm / motor.kt_nm_per_a
    p = motor.resistance(t_w) * i * i                 # 銅損 [W]
    q_wh = (t_w - t_h) / motor.rth_wh_k_per_w         # 巻線→ハウジング [W]
    q_ha = (t_h - t_amb_c) / motor.rth_ha_k_per_w     # ハウジング→周囲 [W]
    return t_w + (p - q_wh) / motor.c_w * dt, t_h + (q_wh - q_ha) / motor.c_h * dt


def simulate(motor: Motor, profile: Iterable[tuple[float, float]], t_w_c: float = 25.0,
             t_h_c: float | None = None, t_amb_c: float = 25.0,
             dt: float = 0.01) -> tuple[float, float]:
    """(トルク [Nm], 時間 [s]) の並びを順に流し、最後の (巻線温度, ハウジング温度) を返す。"""
    t_w = t_w_c
    t_h = t_amb_c if t_h_c is None else t_h_c
    for torque, duration in profile:
        for _ in range(round(duration / dt)):
            t_w, t_h = _step(motor, t_w, t_h, torque, t_amb_c, dt)
    return t_w, t_h


def seconds_until_limit(motor: Motor, torque_nm: float, t_w_c: float = 25.0,
                        t_h_c: float | None = None, t_amb_c: float = 25.0,
                        dt: float = 0.01, horizon_s: float = 600.0) -> float:
    """今の温度から、このトルクを何秒保持できるか [s]。

    2ノードモデルと抵抗の温度上昇を入れた計算。horizon_s 内で上限に届かなければ inf。
    """
    t_w = t_w_c
    t_h = t_amb_c if t_h_c is None else t_h_c
    t = 0.0
    while t < horizon_s:
        if t_w >= motor.t_max_c:
            return t
        t_w, t_h = _step(motor, t_w, t_h, torque_nm, t_amb_c, dt)
        t += dt
    return math.inf


def second_run(motor: Motor, torque_nm: float, rest_s: float, t_amb_c: float = 25.0,
               dt: float = 0.01) -> dict[str, float]:
    """冷えた状態から上限まで保持し、rest_s 秒休んでから同じトルクをもう一度出す。

    戻り値: first_s（1回目の時間）, t_w_restart_c / t_h_restart_c（再開時の温度）,
            second_s（2回目に保持できる時間）
    """
    t_w, t_h = t_amb_c, t_amb_c
    first = 0.0
    while t_w < motor.t_max_c:
        t_w, t_h = _step(motor, t_w, t_h, torque_nm, t_amb_c, dt)
        first += dt
        if first > 3600.0:
            return {"first_s": math.inf, "t_w_restart_c": t_w, "t_h_restart_c": t_h,
                    "second_s": math.inf}
    t_w, t_h = simulate(motor, [(0.0, rest_s)], t_w, t_h, t_amb_c, dt)
    second = seconds_until_limit(motor, torque_nm, t_w, t_h, t_amb_c, dt)
    return {"first_s": first, "t_w_restart_c": t_w, "t_h_restart_c": t_h, "second_s": second}


# ---------------------------------------------------------------- 繰り返し動作

def rms_torque(segments: Sequence[tuple[float, float]]) -> float:
    """(トルク, 時間) の並びの RMS トルク。単位はトルクの単位のまま。

    サイクル周期が巻線の熱時定数より十分短いときに使う。
    """
    total = sum(t for _, t in segments)
    if total <= 0:
        raise ValueError("時間の合計が 0 です")
    return math.sqrt(sum(tq * tq * t for tq, t in segments) / total)


# ---------------------------------------------------------------- 抵抗法

def winding_temp_from_resistance(r_measured_ohm: float, r25_ohm: float,
                                 alpha: float = ALPHA_CU) -> float:
    """止めた状態で測った巻線抵抗から、巻線の平均温度 [°C] を出す（抵抗法）。"""
    return T_REF_C + (r_measured_ohm / r25_ohm - 1.0) / alpha
