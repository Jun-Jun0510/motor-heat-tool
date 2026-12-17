# motor-heat-tool

モータのデータシートの値だけで、**「このトルクをあと何秒出せるか」** を見積もる小さな Python ツールです。

Zenn 記事 [ロボット用モータは熱で止まる：データシートから「あと何秒耐えられるか」を計算する](https://zenn.dev/ziyun510/articles/d72a7beb06958c) のコードをまとめたもので、記事の数値はすべてテストで再現しています。

> **注意**　計算は、データシートの値と教科書レベルの熱モデル（巻線とハウジングの2ノード）による見積もりです。実機では取り付け方、周囲温度、冷却で結果が大きく変わります。最終判断は温度の実測で行ってください。

## できること

- **連続トルク**：最大巻線温度で熱が釣り合うトルク。巻線抵抗の温度上昇を入れて計算します。
- **あと何秒**：今の巻線・ハウジング温度から、あるトルクを上限温度まで何秒保持できるか。
- **2回目は動けるか**：上限まで保持 → 休止 → もう一度同じトルクを出したときの時間。
- **RMS トルク**：繰り返し動作が連続定格に収まるかの判定。
- **抵抗法**：止めた状態で測った巻線抵抗から巻線温度を出す。

依存ライブラリはありません（Python 3.11 以上の標準ライブラリだけで動きます）。

## 使い方

```bash
git clone https://github.com/Jun-Jun0510/motor-heat-tool.git
cd motor-heat-tool
pip install -e ".[test]"   # pytest も入れる場合
```

インストールせずに `python -m motorheat ...` でも動きます。

```console
$ motor-heat info -m maxon_ec45flat_70w_24v
maxon EC 45 flat 70 W 24 V (651614)
  巻線の熱容量 C_w ≈ 6.5 J/K, ハウジング C_h ≈ 49.8 J/K
  125 °C での抵抗 = 0.798 Ω
  連続トルク（周囲 25 °C、抵抗の温度上昇あり）: 149 mNm
  連続トルク（周囲 25 °C、抵抗を 25 °C のまま）: 176 mNm
  データシートの定格トルク: 134 mNm

$ motor-heat hold -m maxon_ec45flat_70w_24v -t 268
268 mNm を 巻線 25 °C / ハウジング 25 °C から保持: 28.5 s
  参考: 1次遅れの簡単な式では 39.2 s

$ motor-heat hold -m maxon_ec45flat_70w_24v -t 402 --tw 105 --th 29
402 mNm を 巻線 105 °C / ハウジング 29 °C から保持: 2.0 s

$ motor-heat rest -m maxon_ec45flat_70w_24v -t 402 --rest 10
1回目（冷えた状態から）: 10.8 s
10 秒休んだあとの巻線温度: 105 °C
2回目に保持できる時間: 2.1 s

$ motor-heat rms -m maxon_ec45flat_70w_24v --cycle 300:0.5 150:1.5 300:0.5 30:2
RMS トルク: 167 mNm
  基準 134 mNm を超える
  （周期が巻線の熱時定数 43.1 s より十分短いときに使える判定です）
```

トルクは mNm、温度は °C です。周囲温度は `--ambient 40` のように変えられます。

Python から使う場合：

```python
from motorheat import load_motor, seconds_until_limit, continuous_torque

m = load_motor("maxon_ec45flat_70w_24v")
print(continuous_torque(m, t_amb_c=40.0))        # 0.1375 Nm
print(seconds_until_limit(m, 0.402, t_w_c=80.0, t_h_c=35.0))  # 今の温度からあと何秒
```

記事に載せた1ファイル版のコードは [`examples/article_snippet.py`](examples/article_snippet.py) にあります。

## 記事の数値（テストで確認しているもの）

例は maxon EC 45 flat 70 W（24 V、品番 651614）です。

| 項目 | 値 |
| --- | --- |
| 連続トルク（周囲 25 °C / 40 °C / 抵抗を 25 °C のまま） | 149 / 138 / 176 mNm |
| 402 mNm（定格の3倍）を冷えた状態から | 10.8 s（1次遅れの式では 13 s） |
| 268 mNm（定格の2倍）を冷えた状態から | 28.5 s（1次遅れの式では 39 s） |
| 130 mNm | 上限に届かない |
| 402 mNm で上限まで → 10 秒休む → 2回目 | 再開時 約 105 °C、約 2.1 s |
| 同じく 60 秒休む → 2回目 | 再開時 約 55 °C、約 7.3 s |
| 記事の4区間サイクルの RMS トルク | 167 mNm |

```bash
pytest
```

## モータを追加する

`motorheat/motors/` に TOML ファイルを置くか、任意の場所の TOML を `-m path/to/motor.toml` で指定します。

```toml
name = "モータの名前"
r25_ohm          = 0.573    # 端子間抵抗 (25 °C) [Ω]
kt_nm_per_a      = 0.0404   # トルク定数 [Nm/A]
rth_wh_k_per_w   = 6.64     # 熱抵抗 巻線-ハウジング [K/W]
rth_ha_k_per_w   = 2.55     # 熱抵抗 ハウジング-周囲 [K/W]
tau_w_s          = 43.1     # 巻線の熱時定数 [s]
tau_m_s          = 127.0    # モータの熱時定数 [s]
t_max_c          = 125.0    # 最大巻線温度 [°C]
rated_torque_nm  = 0.134    # 定格トルク [Nm]（任意）
rated_current_a  = 3.29     # 定格電流 [A]（任意）
```

抵抗とトルク定数は、データシートの約束（端子間か相か、ブロック駆動か正弦波駆動か）をそろえて入れてください。熱容量は `τ_w / R_th2` と `τ_m / R_th1` で近似しています。

## モデルの前提と限界

- 発熱は巻線の銅損 `P = R(T_w)·I²` だけです。停止中や低速の保持を想定していて、回転による鉄損と摩擦損は入れていません。高速で回り続ける関節では、データシートの定格を優先してください。
- 巻線抵抗は銅の温度係数 0.00393 /K で上げています。磁石の温度によるトルク定数の低下は入れていません。
- ハウジングから周囲への熱抵抗は、データシートの取り付け条件のままです。実機の取り付けでは大きく変わります。
- 時間の計算は前進オイラー法（刻み 0.01 s）です。

## ライセンス

[MIT](LICENSE)

データシートの値は maxon の公開資料から引用しています。このリポジトリは maxon とは関係ありません。

---

## English summary

A tiny, dependency-free Python tool that estimates, from datasheet values only, how long a motor can hold a given torque before its winding reaches its temperature limit. It uses a two-node thermal model (winding and housing) with winding-resistance temperature rise, and can also compute continuous torque, the hold time of a second run after a rest, and RMS torque of a duty cycle. The bundled example is the maxon EC 45 flat 70 W (24 V, part 651614); tests reproduce the numbers in the accompanying Zenn article (Japanese). Results are estimates: measure real temperatures before relying on them. MIT licensed. Not affiliated with maxon.
