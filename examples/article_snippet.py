"""Zenn記事に載せたコードそのまま（依存なし・1ファイル）。

パッケージ版は motorheat/ にあります。こちらは記事と見比べるためのものです。
"""

import math

# maxon EC 45 flat 70 W, 24 V (651614) の公開データシート値
R25    = 0.573    # 端子間抵抗 [Ω] (25 °C)
KT     = 40.4e-3  # トルク定数 [Nm/A]
RTH_WH = 6.64     # 巻線-ハウジング間熱抵抗 [K/W]
RTH_HA = 2.55     # ハウジング-周囲間熱抵抗 [K/W]
TAU_W  = 43.1     # 巻線の熱時定数 [s]
TAU_M  = 127.0    # モータの熱時定数 [s]
T_MAX  = 125.0    # 最大巻線温度 [°C]
ALPHA  = 0.00393  # 銅の抵抗温度係数 [1/K]

C_W = TAU_W / RTH_WH  # 巻線の熱容量 [J/K]（近似）
C_H = TAU_M / RTH_HA  # ハウジングの熱容量 [J/K]（近似）

def resistance(t_w):
    return R25 * (1 + ALPHA * (t_w - 25.0))

def step(t_w, t_h, torque, t_amb, dt):
    """2ノード熱モデルを dt だけ進める（停止中の保持を想定し鉄損は無視）"""
    i = torque / KT
    p = resistance(t_w) * i * i        # 銅損 [W]
    q_wh = (t_w - t_h) / RTH_WH        # 巻線→ハウジング [W]
    q_ha = (t_h - t_amb) / RTH_HA      # ハウジング→周囲 [W]
    return t_w + (p - q_wh) / C_W * dt, t_h + (q_wh - q_ha) / C_H * dt

def seconds_until_limit(torque, t_w, t_h, t_amb=25.0, dt=0.01, horizon=600.0):
    """今の温度から、このトルクを何秒保持できるか"""
    t = 0.0
    while t < horizon:
        if t_w >= T_MAX:
            return t
        t_w, t_h = step(t_w, t_h, torque, t_amb, dt)
        t += dt
    return math.inf  # horizon 内では上限に届かない

if __name__ == "__main__":
    print(f"{seconds_until_limit(0.402, 25.0, 25.0):.1f} s")  # 定格の3倍 → 10.8 s
    print(f"{seconds_until_limit(0.268, 25.0, 25.0):.1f} s")  # 定格の2倍 → 28.5 s
    print(seconds_until_limit(0.130, 25.0, 25.0))             # 連続定格以下 → inf
