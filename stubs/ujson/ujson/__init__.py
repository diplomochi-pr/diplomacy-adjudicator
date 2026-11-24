# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""ujson の代役（diplomacy-adjudicator 用）。Python 標準の json に取り次ぐ。

ujson の既定に合わせて、区切りは詰めた形（, と :）、"/" は "\\/" と書く。
読み戻した値は、本物の ujson と同じになる。ujson にだけある引数は受け取って無視する。
"""

import json as _json

__version__ = "6.1.0+stub"
IS_STUB = True

JSONDecodeError = _json.JSONDecodeError

_UJSON_ONLY = ("escape_forward_slashes", "encode_html_chars", "reject_bytes",
               "precise_float", "allow_nan_ujson")


def dumps(obj, *args, **kwargs):
    escape_slash = kwargs.pop("escape_forward_slashes", True)
    for k in _UJSON_ONLY:
        kwargs.pop(k, None)
    kwargs.setdefault("separators", (",", ":"))
    kwargs.setdefault("ensure_ascii", True)
    text = _json.dumps(obj, *args, **kwargs)
    if escape_slash:
        text = text.replace("/", "\\/")
    return text


encode = dumps


def loads(s, *args, **kwargs):
    for k in _UJSON_ONLY:
        kwargs.pop(k, None)
    if isinstance(s, (bytes, bytearray)):
        s = s.decode("utf-8")
    return _json.loads(s, *args, **kwargs)


decode = loads


def dump(obj, fp, *args, **kwargs):
    fp.write(dumps(obj, *args, **kwargs))


def load(fp, *args, **kwargs):
    return loads(fp.read(), *args, **kwargs)
