# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""tornado の代役（diplomacy-adjudicator 用）。本物の tornado ではない。

diplomacy は入口（__init__.py）でネット対戦用の部品を読み込み、そこで tornado が
読み込まれる。裁定（diplomacy.engine）は tornado を使わないため、読み込みだけを
通す空の部品を返す。tornado の機能を実際に呼んだ場合の動作は保証しない
（裁定Workerでは、ネット対戦用の部品は呼ばない）。
"""

import sys
import types
import importlib.abc
import importlib.machinery

version = "6.6.1+stub"
version_info = (6, 6, 1, 0)
IS_STUB = True


class _StubMeta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _make(name)


class _Stub(Exception, metaclass=_StubMeta):
    """クラスとしても、例外としても、呼び出しても使える空の部品。"""

    def __init__(self, *args, **kwargs):
        Exception.__init__(self, *args)

    def __call__(self, *args, **kwargs):
        return self

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _make(name)()


def _make(name):
    return _StubMeta(name, (_Stub,), {"__module__": "tornado"})


def _identity_decorator(func=None, *args, **kwargs):
    # @gen.coroutine などの飾りは、関数をそのまま返す
    if callable(func):
        return func
    return lambda f: f


_DECORATORS = {"coroutine", "engine"}


def _module_getattr(modname):
    def __getattr__(name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in _DECORATORS:
            return _identity_decorator
        return _make(name)
    return __getattr__


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """tornado.<何でも> の読み込みに、空の部品の入れ物を返す。"""

    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("tornado."):
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        mod = types.ModuleType(spec.name)
        mod.__path__ = []
        mod.__getattr__ = _module_getattr(spec.name)
        return mod

    def exec_module(self, module):
        pass


if not any(isinstance(f, _Finder) for f in sys.meta_path):
    sys.meta_path.insert(0, _Finder())

def __getattr__(name):
    # tornado 直下の名前（gen・web・ioloop など）は、部品の入れ物（モジュール）として返す。
    # 「from tornado import gen」が、入れ物ではなく空の部品を受け取らないようにするため。
    if name.startswith("__"):
        raise AttributeError(name)
    import importlib
    return importlib.import_module("tornado." + name)
