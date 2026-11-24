# 裁定Worker やり取りの形（版1）

状態：**承認・固定（版1）**／作成：2026-11-22／承認：2026-11-23
この文書は、裁定Worker（標準ルールのディプロマシーの裁定だけを行うプログラム）と、それを呼び出す側（以下「呼び出し側」）の間で交わすデータの形を決める。**承認後は、版を上げずに変更しないこと。**

## 1. 決まり
1. 裁定Workerがするのは、**標準ルールの裁定だけ**。終了年・勝利・待機の補い・そのほか独自の判定は、すべて呼び出し側が、返ってきた結果をもとに計算する。
2. 窓口は `POST /adjudicate` の1つだけ。裁定の途中で呼び出し側に問い合わせない。
3. 裁定Workerは何も保存しない。毎回、要求に入った局面だけから裁定する。同じ要求には、いつも同じ返事を返す（乱数を使わない）。
4. データはディプロマシーのルールの言葉で書く。裁定エンジンの内部の構造は出さない。
5. 呼び出し側は、裁定エンジンを直接使わない。裁定エンジンに触るのは裁定Workerだけ。
6. 呼び出しは HTTP（JSON）で行う。Cloudflare の Service Binding を使う場合も、HTTP（fetch）の形で使う。

裁定エンジン：diplomacy 1.1.2（GNU AGPL v3 以降、本体は無改変）。地図は標準（standard）、ルールはエンジンの既定。

## 2. 値の表記
すべて裁定エンジンの表記をそのまま使う（試合のログと同じ）。

| 対象 | 表記 |
|---|---|
| 国名 | `AUSTRIA` `ENGLAND` `FRANCE` `GERMANY` `ITALY` `RUSSIA` `TURKEY` |
| フェイズ | `S1901M`（春・移動）、`F1901R`（秋・退却）、`W1901A`（冬・兵力調整）。試合が終わったら `COMPLETED` |
| 軍 | `A PAR`、`F BRE`。岸付きは `F STP/SC`、`F STP/NC`、`F SPA/SC` など |
| 地域・補給都市 | 3文字の略号（`PAR`、`STP`）。補給都市は岸の指定なし |
| 移動・待機 | `A PAR - BUR`、`F ANK H` |
| 支援 | `A MAR S A PAR - BUR`（移動の支援）、`A SMY S F ANK`（待機の支援） |
| 輸送 | `F ION C A TUS - GRE`（艦隊）、`A TUS - NAP VIA`（輸送を使う陸軍） |
| 岸を指定した移動 | `F LYO - SPA/SC` |
| 退却・解散 | `A BUR R BEL`、`F RUM D` |
| 増設・解散（冬） | `A PAR B`、`F STP/NC B`、`F YOR D`、放棄は `WAIVE` |
| 成否 | `[]`（成功）、`bounce`、`void`、`cut`、`dislodged`、`no convoy`、`disband` |

国ごとの一覧（`units` など）では、要素のない国は省いてよい（省いた国は空とみなす）。

## 3. 局面（state）
裁定に要る情報をすべて含む、ある時点の盤面。

```json
{
  "phase": "F1901R",
  "units":   {"FRANCE": ["A BUR", "F MAO"], "GERMANY": ["A MUN"]},
  "centers": {"FRANCE": ["BRE", "MAR", "PAR"], "GERMANY": ["BER", "KIE", "MUN"]},
  "control": {"FRANCE": ["BRE", "BUR", "MAR", "MAO", "PAR"], "GERMANY": ["BER", "KIE", "MUN"]},
  "dislodged": {"GERMANY": {"A RUH": ["KIE", "HOL"]}},
  "adjust": {},
  "civil_disorder": []
}
```

| 項目 | 意味 |
|---|---|
| `phase` | これから命令を出すフェイズ |
| `units` | 国ごとの軍。押し出された軍は入れない（`dislodged` に入る） |
| `centers` | 補給都市の持ち主。中立の補給都市は入れない |
| `control` | 各地域を支配している国（最後に占領した国）。補給都市でない地域も含む |
| `dislodged` | 退却フェイズだけ。押し出された軍と、退却できる先。ほかのフェイズでは `{}` |
| `adjust` | 兵力調整フェイズだけ。国ごとの増減数 `count`（増設は正、解散は負）と、増設できる都市 `homes`。例 `{"FRANCE": {"count": 1, "homes": ["PAR"]}}`。ほかのフェイズでは `{}` |
| `civil_disorder` | 内乱の状態にある国の配列（裁定エンジンの扱いのまま） |

- 呼び出し側は、局面の中身を書き換えない。返事の `next_state` をそのまま保存し、次の要求の `state` に入れる。
- `state` を省くと、標準の初期局面（`S1901M`）を使う。

## 4. 要求：`POST /adjudicate`
```json
{
  "v": 1,
  "state": { "...": "3. の局面" },
  "orders": {"GERMANY": ["A RUH R KIE"], "FRANCE": []}
}
```
| 項目 | 必須 | 意味 |
|---|---|---|
| `v` | 必須 | この文書の版。`1` |
| `state` | 任意 | 裁定する局面。省くと初期局面 |
| `orders` | 任意 | `state.phase` で各国が出す命令。省くと裁定せず、局面と正しい命令の一覧だけを返す |

- 命令のない国・軍の扱いは、裁定エンジンの既定に従う（移動フェイズでは命令のない軍は動かない、退却の命令のない軍は解散、など）。待機を補う必要があるなら、呼び出し側が補ってから送る。
- 本文の大きさの上限：256KB。

## 5. 返事（成功：`200`）
```json
{
  "v": 1,
  "engine": "diplomacy 1.1.2",
  "adjudicator_version": "1.0.0",
  "processed": {
    "phase": "F1901R",
    "orders_used": {"GERMANY": ["A RUH R KIE"]},
    "results": {"A RUH": []},
    "centers_count": {"FRANCE": 5, "GERMANY": 3}
  },
  "next_state": { "...": "3. の局面" },
  "next_info": {
    "orderable": {"FRANCE": ["PAR", "MAR"]},
    "possible_orders": {"FRANCE": {"PAR": ["A PAR H", "A PAR - BUR"]}}
  },
  "game_done": false,
  "source": {"url": "（公開したソースの場所）", "license": "AGPL-3.0-or-later"}
}
```
| 項目 | 意味 |
|---|---|
| `processed` | `orders` を送ったときだけ。裁定したフェイズの結果 |
| `processed.orders_used` | 裁定エンジンが受け付けた命令。形の正しくない命令や、不正な増設・解散は消える |
| `processed.results` | 軍ごとの成否。空配列は成功。エンジンが返す `""` は取り除く。不正な増設・解散は、命令が消えたうえで `["void"]` として残る（キーが実在しない軍を指すことがある） |
| `processed.centers_count` | 裁定の直後の補給都市の数（エンジンの値）。秋の移動の後に退却があると、持ち主の更新は退却の後になるため、更新前の数になる。**呼び出し側は、補給都市の持ち主と数を、必ず `next_state.centers` から取ること**（この値は参考） |
| `next_state` | 次に命令を出すフェイズの局面。対象国のいない退却・兵力調整フェイズは、エンジンが飛ばす |
| `next_info.orderable` | 国ごとの、命令を出せる場所 |
| `next_info.possible_orders` | 国ごと・場所ごとの、正しい命令の一覧。呼び出し側の入力の検査に使う |
| `game_done` | 裁定エンジンが試合を終えたと判断したか（エンジンの情報として返すだけ。試合を終える判断は呼び出し側が持つ） |
| `source` | 裁定Workerのソースの場所とライセンス |

## 6. 失敗
| 状態 | 場合 | 本文 |
|---|---|---|
| `400` | JSON として読めない、必須の項目がない、形が違う、`v` が違う | `{"v":1,"error":"bad_request","detail":"…"}` |
| `409` | `state.phase` が `COMPLETED` なのに `orders` がある | `{"v":1,"error":"game_completed"}` |
| `413` | 本文が上限を超えた | `{"v":1,"error":"too_large"}` |
| `500` | 裁定エンジンの中で予期しない失敗 | `{"v":1,"error":"engine_error"}` |

- `detail` には、どの項目が違うかだけを書く。受け取った値は書き返さない。
- 裁定Workerは、受け取った本文をログに出さない。

## 7. 確かめたこと（2026-11-22、手元の実行）
- 試合の記録1つ（26フェイズ）で、毎フェイズ「前のフェイズの `next_state` だけから作り直して裁定する」流れが、記録と全フェイズ一致した。`control` と `civil_disorder` を含めると、作り直した直後の内部の状態も、続けて裁定した場合と完全に一致した。
- 局面の大きさは約0.9KB（`control` を除く）。
