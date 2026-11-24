# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""試合の盤面と命令の記録（board ファイル）を使い、裁定を1フェイズずつ本番と同じ流れで呼んで、
記録と比べる。

    # PC の Python で、裁定の部品を直接呼ぶ
    uv run python tools/verify_board.py <board ファイル>
    # 手元で動かしている Worker（pywrangler dev）の POST /adjudicate を呼ぶ
    uv run python tools/verify_board.py <board ファイル> --url http://127.0.0.1:8787

board ファイルの形（"format": "board_only_v1"）：
  {"phases": [{"phase": ..., "start": {"units", "centers"},
               "result": {"orders", "results", "centers_count"}}, ...],
   "end": {"units", "centers"}（任意）}

流れ：最初は state なしで呼び、返事の next_state を、次の要求の state にそのまま入れる。
試合の記録から作ったファイルは、このリポジトリのフォルダの外に置くこと。
画面には、一致したか・件数・時間だけを出す。
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def _norm_lists(d):
    return {str(k): sorted(str(x) for x in v) for k, v in (d or {}).items() if v}


def _diff(expected, actual):
    out = []
    for k in sorted(set(expected) | set(actual)):
        if expected.get(k) != actual.get(k):
            out.append({"key": k, "record": expected.get(k), "adjudicator": actual.get(k)})
    return out


def _caller(url):
    if url:
        def call(req):
            data = json.dumps(req).encode("utf-8")
            r = urllib.request.Request(url.rstrip("/") + "/adjudicate", data=data, method="POST",
                                       headers={"content-type": "application/json"})
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(r, timeout=120) as res:
                    status, text = res.status, res.read().decode("utf-8")
            except urllib.error.HTTPError as e:
                status, text = e.code, e.read().decode("utf-8")
            return status, json.loads(text), (time.perf_counter() - t0) * 1000
        return call, None

    sys.path.insert(0, os.path.join(ROOT, "src"))
    import adjudicator  # noqa: E402

    def call(req):
        t0 = time.perf_counter()
        status, obj = adjudicator.handle(json.dumps(req))
        return status, obj, (time.perf_counter() - t0) * 1000
    return call, adjudicator


def _state_check(adjudicator, ref, state):
    """手元の部品を直接呼ぶときだけ：局面から作り直した直後の内部の状態を、
    続けて裁定した参照の試合と比べ、ずれた項目の名前を返す。"""
    Game = adjudicator.load_engine()
    parsed = adjudicator._check_state(state)
    game = adjudicator.rebuild(Game, parsed)

    def norm(st):
        out = {}
        for k, v in st.items():
            if k in ("timestamp", "zobrist_hash", "note"):
                continue
            if isinstance(v, dict):
                v = {str(a): (sorted(str(x) for x in b) if isinstance(b, (list, tuple))
                              else ({str(c): sorted(str(x) for x in d) if isinstance(d, (list, tuple)) else d
                                     for c, d in b.items()} if isinstance(b, dict) else b))
                     for a, b in v.items()
                     if not (isinstance(b, (list, dict, tuple)) and not b)}
            out[k] = v
        return out
    a, b = norm(game.get_state()), norm(ref.get_state())
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    url = None
    if "--url" in argv:
        url = argv[argv.index("--url") + 1]
        args = [a for a in args if a != url]
    if len(args) != 1:
        print(__doc__)
        return 2
    path = os.path.abspath(args[0])
    if path.startswith(ROOT + os.sep):
        print("止めました：board ファイルは、このリポジトリのフォルダの外に置いてください")
        return 2
    with open(path, encoding="utf-8") as f:
        board = json.load(f)
    if board.get("format") != "board_only_v1":
        print("board ファイルの形ではありません")
        return 2

    call, adj = _caller(url)
    ref = adj.load_engine()() if adj else None

    report = {"mode": "http " + url if url else "in-process", "phases": 0, "mismatch": 0,
              "known_void": 0, "orders_used_diff": 0, "state_diff_phases": 0,
              "ms": [], "problems": []}

    status, resp, ms = call({"v": 1})
    if status != 200:
        print("最初の呼び出しが失敗しました:", status, json.dumps(resp, ensure_ascii=False))
        return 1
    state = resp["next_state"]

    for ph in board["phases"]:
        name = ph["phase"]
        problems = []
        if state["phase"] != name:
            report["problems"].append({"phase": name, "what": "phase_name",
                                       "adjudicator": state["phase"]})
            report["mismatch"] += 1
            break
        start = ph.get("start")
        if start:
            for field in ("units", "centers"):
                d = _diff(_norm_lists(start.get(field)), _norm_lists(state.get(field)))
                if d:
                    problems.append({"what": "start_" + field, "diff": d})
        if adj is not None:
            keys = _state_check(adj, ref, state)
            if keys:
                report["state_diff_phases"] += 1
                problems.append({"what": "internal_state", "keys": keys})
        result = ph.get("result")
        if not result:
            break

        orders = {p: list(o) for p, o in result.get("orders", {}).items()}
        status, resp, ms = call({"v": 1, "state": state, "orders": orders})
        report["ms"].append(round(ms, 1))
        if status != 200:
            report["problems"].append({"phase": name, "what": "http_" + str(status),
                                       "error": resp.get("error"), "detail": resp.get("detail")})
            report["mismatch"] += 1
            break
        if ref is not None:
            for p, o in orders.items():
                ref.set_orders(p, o)
            ref.process()
        report["phases"] += 1
        pr = resp["processed"]

        log_res = {str(k): sorted(str(x) for x in v if x != "")
                   for k, v in result.get("results", {}).items()}
        got_res = {k: sorted(v) for k, v in pr["results"].items()}
        for d in _diff(log_res, got_res):
            if d["record"] == ["void"] and d["adjudicator"] is None:
                report["known_void"] += 1
            else:
                problems.append({"what": "results", "diff": [d]})
        d = _diff({k: v for k, v in result.get("centers_count", {}).items() if v},
                  pr["centers_count"])
        if d:
            problems.append({"what": "centers_count", "diff": d})
        # 参考：記録の orders（裁定に使った命令）と、裁定Workerが受け付けた命令
        if _norm_lists(result.get("orders")) != _norm_lists(pr["orders_used"]):
            report["orders_used_diff"] += 1

        state = resp["next_state"]
        if problems:
            report["mismatch"] += 1
            report["problems"].append({"phase": name, "problems": problems})

    end = board.get("end")
    if end and not report["problems"]:
        for field in ("units", "centers"):
            d = _diff(_norm_lists(end.get(field)), _norm_lists(state.get(field)))
            if d:
                report["mismatch"] += 1
                report["problems"].append({"phase": "end", "what": "end_" + field, "diff": d})

    ok = report["mismatch"] == 0
    msl = report.pop("ms")
    print("== 照合の結果 ==", report["mode"])
    print("  すべて一致:", "はい" if ok else "いいえ")
    print("  裁定したフェイズ:", report["phases"], " 食い違い:", report["mismatch"])
    print("  説明のつく差（命令のない void）:", report["known_void"])
    print("  受け付けた命令が記録と違ったフェイズ（参考）:", report["orders_used_diff"])
    if adj is not None:
        print("  作り直した直後の内部の状態がずれたフェイズ:", report["state_diff_phases"])
    if msl:
        print("  1回の呼び出し(ms): 平均", round(sum(msl) / len(msl), 1), " 最大", max(msl))
    if adj is not None:
        print("  diplomacy の読み込み:", adj.engine_load_info())
    out = os.path.join(os.path.dirname(path), "report_verify.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("  詳しい報告:", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
