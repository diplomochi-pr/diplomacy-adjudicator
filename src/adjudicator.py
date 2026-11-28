# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""標準ルールのディプロマシーの裁定（やり取りの形 版1）。

この部品は Cloudflare に依存しない。Worker の入口（entry.py）と、手元の照合の道具
（tools/verify_board.py）の両方から、同じものを使う。

- 何も保存しない。毎回、要求の局面（state）だけから裁定エンジンの状態を作り直す。
- 裁定エンジン：diplomacy 1.1.2（無改変）。地図は standard、ルールはエンジンの既定。
- 受け取った値は、ログにも、エラーの返事にも書き返さない。
"""

import json
import re
import time

API_VERSION = 1
ADJUDICATOR_VERSION = "1.0.1"
ENGINE_NAME = "diplomacy 1.1.2"
LICENSE = "AGPL-3.0-or-later"
MAX_BODY_BYTES = 256 * 1024

POWERS = ("AUSTRIA", "ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY")

# 形の検査（中身がルール上正しいかは、裁定エンジンが判断する）
_ORDER_RE = re.compile(r"^[A-Z0-9 /\-]{1,100}$")          # 使ってよい文字だけ
_PHASE_RE = re.compile(r"^(?:[SFW][0-9]{4}[MRA]|COMPLETED)$")
_LOC_RE = re.compile(r"^[A-Z]{3}(?:/[A-Z]{2})?$")
_UNIT_RE = re.compile(r"^[AF] [A-Z]{3}(?:/[A-Z]{2})?$")
_MAX_LIST = 80        # 1つの一覧に入る要素の上限（標準の地図で十分な大きさ）
_MAX_ORDERS = 40      # 1国の命令の数の上限


class BadRequest(Exception):
    """要求の形が違う。detail には、どの項目かだけを入れる（値は入れない）。"""

    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


# ---------------------------------------------------------------------------
# 裁定エンジンの読み込み
# ---------------------------------------------------------------------------

_engine = {"Game": None, "import_ms": None, "loaded_at": None}


def load_engine(when="call"):
    """diplomacy を読み込む。2回目からは読み込み済みのものを返す。
    when：読み込んだ時点の印（"startup" または "call"）。測定のために残す。"""
    if _engine["Game"] is None:
        t0 = time.perf_counter()
        from diplomacy import Game  # noqa: WPS433（読み込みの時点を選べるよう、ここで読む）
        _engine["Game"] = Game
        _engine["import_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        _engine["loaded_at"] = when
    return _engine["Game"]


def engine_load_info():
    return {"import_ms": _engine["import_ms"], "loaded_at": _engine["loaded_at"]}


# ---------------------------------------------------------------------------
# 形の検査
# ---------------------------------------------------------------------------

def _check_power(p, field):
    if p not in POWERS:
        raise BadRequest(field + ": 国名が違います")
    return p


def _check_list(v, regex, field, max_len=_MAX_LIST):
    if not isinstance(v, list) or len(v) > max_len:
        raise BadRequest(field + ": 配列ではないか、長すぎます")
    out = []
    for x in v:
        if not isinstance(x, str) or not regex.match(x):
            raise BadRequest(field + ": 形の違う要素があります")
        out.append(x)
    return out


def _check_power_lists(v, regex, field):
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise BadRequest(field + ": 形が違います")
    return {_check_power(p, field): _check_list(items, regex, field) for p, items in v.items()}


def _check_dislodged(v):
    field = "state.dislodged"
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise BadRequest(field + ": 形が違います")
    out = {}
    for p, units in v.items():
        _check_power(p, field)
        if not isinstance(units, dict) or len(units) > _MAX_LIST:
            raise BadRequest(field + ": 形が違います")
        out[p] = {}
        for u, locs in units.items():
            if not isinstance(u, str) or not _UNIT_RE.match(u):
                raise BadRequest(field + ": 形の違う軍があります")
            out[p][u] = _check_list(locs, _LOC_RE, field)
    return out


def _check_adjust(v):
    field = "state.adjust"
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise BadRequest(field + ": 形が違います")
    out = {}
    for p, a in v.items():
        _check_power(p, field)
        if not isinstance(a, dict):
            raise BadRequest(field + ": 形が違います")
        count = a.get("count")
        if not isinstance(count, int) or isinstance(count, bool) or not -34 <= count <= 34:
            raise BadRequest(field + ": count が違います")
        out[p] = {"count": count, "homes": _check_list(a.get("homes", []), _LOC_RE, field)}
    return out


def _check_state(v):
    if not isinstance(v, dict):
        raise BadRequest("state: 形が違います")
    phase = v.get("phase")
    if not isinstance(phase, str) or not _PHASE_RE.match(phase):
        raise BadRequest("state.phase: 形が違います")
    cd = v.get("civil_disorder", [])
    if not isinstance(cd, list) or any(p not in POWERS for p in cd):
        raise BadRequest("state.civil_disorder: 形が違います")
    return {
        "phase": phase,
        "units": _check_power_lists(v.get("units"), _UNIT_RE, "state.units"),
        "centers": _check_power_lists(v.get("centers"), _LOC_RE, "state.centers"),
        "control": _check_power_lists(v.get("control"), _LOC_RE, "state.control"),
        "dislodged": _check_dislodged(v.get("dislodged")),
        "adjust": _check_adjust(v.get("adjust")),
        "civil_disorder": sorted(set(cd)),
    }


def _check_orders(v):
    if not isinstance(v, dict):
        raise BadRequest("orders: 形が違います")
    out = {}
    for p, orders in v.items():
        _check_power(p, "orders")
        out[p] = _check_list(orders, _ORDER_RE, "orders", max_len=_MAX_ORDERS)
    return out


def parse_request(body_text):
    """要求の本文を検査して (state か None, orders か None) を返す。"""
    try:
        req = json.loads(body_text)
    except ValueError:
        raise BadRequest("JSON として読めません")
    if not isinstance(req, dict):
        raise BadRequest("形が違います")
    if req.get("v") != API_VERSION:
        raise BadRequest("v: 版が違います")
    state = _check_state(req["state"]) if req.get("state") is not None else None
    orders = _check_orders(req["orders"]) if req.get("orders") is not None else None
    return state, orders


# ---------------------------------------------------------------------------
# 局面と、裁定エンジンの状態の変換
# ---------------------------------------------------------------------------

def _sorted_lists(d):
    return {p: sorted(str(x) for x in items) for p, items in (d or {}).items() if items}


def rule_state(game):
    """裁定エンジンの状態から、ルールの言葉の局面を作る。"""
    st = game.get_state()
    units = {p: sorted(str(u) for u in us if not str(u).startswith("*"))
             for p, us in game.get_units().items()}
    dislodged = {}
    for p, d in (st.get("retreats") or {}).items():
        if d:
            dislodged[p] = {str(u): sorted(str(x) for x in locs) for u, locs in d.items()}
    adjust = {}
    for p, b in (st.get("builds") or {}).items():
        if isinstance(b, dict) and b.get("count"):
            adjust[p] = {"count": int(b["count"]),
                         "homes": sorted(str(x) for x in (b.get("homes") or []))}
    cd = st.get("civil_disorder") or {}
    return {
        "phase": game.get_current_phase(),
        "units": {p: u for p, u in units.items() if u},
        "centers": _sorted_lists(game.get_centers()),
        "control": _sorted_lists(st.get("influence")),
        "dislodged": dislodged,
        "adjust": adjust,
        "civil_disorder": sorted(p for p, flag in cd.items() if flag),
    }


def rebuild(Game, state):
    """ルールの言葉の局面から、裁定エンジンの状態を作り直す。"""
    game = Game()
    st = game.get_state()
    powers = list(st["units"].keys())
    st["name"] = state["phase"]
    st["units"] = {p: list(state["units"].get(p, []))
                   + ["*" + u for u in state["dislodged"].get(p, {})] for p in powers}
    st["centers"] = {p: list(state["centers"].get(p, [])) for p in powers}
    st["influence"] = {p: list(state["control"].get(p, [])) for p in powers}
    st["retreats"] = {p: {u: list(l) for u, l in state["dislodged"].get(p, {}).items()}
                      for p in powers}
    fresh_builds = st.get("builds") or {}
    st["builds"] = {p: state["adjust"].get(p, fresh_builds.get(p, {"count": 0, "homes": []}))
                    for p in powers}
    fresh_cd = st.get("civil_disorder") or {}
    st["civil_disorder"] = {
        p: type(fresh_cd.get(p, 0))(p in state["civil_disorder"]) for p in powers}
    game.set_state(st)
    # 退却のフェイズでは、押し出された軍の控え（game.dislodged）も戻す。
    # set_state はこれを戻さないが、エンジンは退却の処理の最後に、この控えに残った軍
    # （退却しなかった軍）の結果へ "disband" を書く。控えの値（攻めてきた側の場所）は
    # 移動のフェイズでしか使われないので、None にする。
    if state["phase"].endswith("R"):
        game.dislodged = {u: None for p in powers for u in state["dislodged"].get(p, {})}
    return game


# ---------------------------------------------------------------------------
# 裁定
# ---------------------------------------------------------------------------

def _game_done(game):
    v = getattr(game, "is_game_done", None)
    if callable(v):
        v = v()
    if v is None:
        v = game.get_current_phase() == "COMPLETED"
    return bool(v)


def _next_info(game):
    if game.get_current_phase() == "COMPLETED":
        return {"orderable": {}, "possible_orders": {}}
    possible = game.get_all_possible_orders()
    orderable, per_power = {}, {}
    for p in POWERS:
        locs = sorted(str(x) for x in (game.get_orderable_locations(p) or []))
        if locs:
            orderable[p] = locs
            per_power[p] = {loc: sorted(str(o) for o in possible.get(loc, [])) for loc in locs}
    return {"orderable": orderable, "possible_orders": per_power}


def adjudicate(state, orders, source_url=None):
    """検査済みの state・orders で裁定し、返事（dict）を作る。"""
    Game = load_engine("call")
    game = Game() if state is None else rebuild(Game, state)

    resp = {"v": API_VERSION, "engine": ENGINE_NAME,
            "adjudicator_version": ADJUDICATOR_VERSION}

    if orders is not None:
        phase = game.get_current_phase()
        for p, os_ in orders.items():
            game.set_orders(p, list(os_))
        used = game.get_orders()
        orders_used = {p: [str(o) for o in (used.get(p) or [])] for p in POWERS
                       if used.get(p)}
        game.process()
        history = game.get_phase_history()
        raw = history[-1].results if history else {}
        results = {str(u): [str(x) for x in r if str(x) != ""] for u, r in raw.items()}
        resp["processed"] = {
            "phase": phase,
            "orders_used": orders_used,
            "results": results,
            "centers_count": {p: len(c) for p, c in game.get_centers().items() if c},
        }

    resp["next_state"] = rule_state(game)
    resp["next_info"] = _next_info(game)
    resp["game_done"] = _game_done(game)
    resp["source"] = {"url": source_url or None, "license": LICENSE}
    return resp


def handle(body_text, source_url=None):
    """本文（文字列）を受け取り、(HTTP の状態, 返事の dict) を返す。"""
    if len(body_text.encode("utf-8")) > MAX_BODY_BYTES:
        return 413, {"v": API_VERSION, "error": "too_large"}
    try:
        state, orders = parse_request(body_text)
    except BadRequest as e:
        return 400, {"v": API_VERSION, "error": "bad_request", "detail": e.detail}
    if orders is not None and state is not None and state["phase"] == "COMPLETED":
        return 409, {"v": API_VERSION, "error": "game_completed"}
    try:
        return 200, adjudicate(state, orders, source_url)
    except Exception as e:  # 裁定エンジンの中の予期しない失敗
        # 受け取った値は出さない。種類だけをログに残す。
        print(json.dumps({"adjudicator_error": type(e).__name__}))
        return 500, {"v": API_VERSION, "error": "engine_error"}
