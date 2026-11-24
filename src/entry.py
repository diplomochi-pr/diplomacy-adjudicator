# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""Cloudflare Worker の入口。窓口は POST /adjudicate の1つだけ。

- 呼び出し側とは、Service Binding（HTTP の形）でつなぐ想定。公開の URL は付けない。
- 接続元の IP アドレス・ヘッダー・本文は、読まない（本文は裁定に使うだけ）し、ログに出さない。
- diplomacy は、最初の呼び出しのときに読み込む（関数の中で読み込む作り）。
"""

import json

from workers import Response, WorkerEntrypoint

import adjudicator


def _json(obj, status):
    return Response(json.dumps(obj, ensure_ascii=False, separators=(",", ":")),
                    status=status,
                    headers={"content-type": "application/json; charset=utf-8"})


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        from urllib.parse import urlparse
        if urlparse(request.url).path != "/adjudicate":
            return _json({"v": adjudicator.API_VERSION, "error": "not_found"}, 404)
        if request.method != "POST":
            return _json({"v": adjudicator.API_VERSION, "error": "method_not_allowed"}, 405)
        body = await request.text()
        source_url = getattr(self.env, "SOURCE_URL", None) or None
        status, obj = adjudicator.handle(str(body), source_url=str(source_url) if source_url else None)
        return _json(obj, status)
