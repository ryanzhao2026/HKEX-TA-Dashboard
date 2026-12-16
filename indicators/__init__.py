"""指标插件包。

导入本包会自动发现并注册本目录下所有指标模块（``pkgutil.iter_modules``）。
**新增指标 = 在本目录新建一个 ``<name>.py``**，不需要改这里或其它任何文件。
以下划线开头的模块（如 ``_template.py``）不会被导入。
"""

from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path

__all__: list[str] = []


def _discover() -> None:
    here = Path(__file__).resolve().parent
    for mod in sorted(pkgutil.iter_modules([str(here)]), key=lambda m: m.name):
        if mod.name.startswith('_'):
            continue
        importlib.import_module(f'{__name__}.{mod.name}')
        __all__.append(mod.name)


_discover()
