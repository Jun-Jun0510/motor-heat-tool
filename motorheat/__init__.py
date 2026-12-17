"""データシートの値から、モータが熱で止まるまでの時間を見積もる小さなツール。

Zenn記事「ロボット用モータは熱で止まる」のコードをまとめたものです。
計算はすべて見積もりです。実機では温度を実測して確かめてください。
"""

from .model import (
    ALPHA_CU,
    Motor,
    available_motors,
    continuous_torque,
    first_order_seconds,
    load_motor,
    rms_torque,
    second_run,
    seconds_until_limit,
    simulate,
    winding_temp_from_resistance,
)

__all__ = [
    "ALPHA_CU",
    "Motor",
    "available_motors",
    "continuous_torque",
    "first_order_seconds",
    "load_motor",
    "rms_torque",
    "second_run",
    "seconds_until_limit",
    "simulate",
    "winding_temp_from_resistance",
]

__version__ = "0.1.0"
