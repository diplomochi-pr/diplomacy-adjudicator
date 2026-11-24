# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""2つのライセンスの本文が同じかを確かめる（改行の種類と、行末・前後の空白の違いは無視する）。

    uv run --no-project python tools/check_license.py LICENSE <GNU の公式の本文のファイル>
"""

import sys


def _lines(path):
    with open(path, encoding="utf-8") as f:
        text = f.read().replace("\r\n", "\n").replace("\r", "\n")
    return [line.rstrip() for line in text.strip().split("\n")]


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    a, b = _lines(argv[1]), _lines(argv[2])
    if a == b:
        print(f"一致しました（{len(a)} 行）")
        return 0
    print(f"一致しません（{argv[1]}: {len(a)} 行 / {argv[2]}: {len(b)} 行）")
    shown = 0
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else "<なし>"
        y = b[i] if i < len(b) else "<なし>"
        if x != y:
            print(f"  {i + 1} 行目:\n    1: {x}\n    2: {y}")
            shown += 1
            if shown >= 10:
                print("  （以下省略）")
                break
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
