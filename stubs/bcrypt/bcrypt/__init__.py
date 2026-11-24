# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""bcrypt の代役（diplomacy-adjudicator 用）。本物の bcrypt ではない。

diplomacy.utils.common が読み込むが、パスワードの処理にしか使わない（裁定では呼ばない）。
黙って違う動きをしないよう、呼ばれたらエラーにする。
"""

__version__ = "5.0.0+stub"
IS_STUB = True


def _unavailable(*args, **kwargs):
    raise RuntimeError("bcrypt は代役です（裁定Workerではパスワードを扱いません）")


gensalt = hashpw = checkpw = kdf = _unavailable
