"""``data/meta.json``：给前端的**极简**指标说明书（schema 2）。

只回答四个问题：有哪些指标、叫什么、画在主图还是子图、默认开不开、带哪些筛选项。
序列颜色/线宽/坐标轴域等细节暂不发布（它们仍在各指标模块的 ``ui`` 里），
等前端真正按 meta 渲染时再在 ``ui`` → ``build_meta`` 里补字段即可，schema 号随之递增。

``schema`` 字段的意义：前端读 meta 时先看版本号，不认识的版本可以安全降级到现有写死界面。
"""

from __future__ import annotations

from core import registry

# 1 = 无 meta.json（历史行为）；2 = 本文件定义的极简指标清单
META_SCHEMA = 2

# 未声明 ui.panel 时的默认值
DEFAULT_PANEL = 'sub'


def build_meta(enabled=None, indicators=None) -> dict:
    """按注册表顺序导出指标清单。

    ``indicators`` 可以是已经解析好的 Indicator 列表（build.py 传的是这个），
    否则按 ``enabled``（= config.ENABLED_INDICATORS）从注册表取。
    """
    inds = list(indicators) if indicators is not None else registry.all_indicators(enabled)

    items = []
    for ind in inds:
        ui = ind.ui or {}
        items.append({
            'id': ind.id,
            'label': ind.label,
            'panel': ui.get('panel', DEFAULT_PANEL),
            'default': bool(ui.get('default', True)),
            # 只有需要专用渲染器的指标（td 的 9/13 标注、dpc 的预测锥）才不是 'generic'
            'renderer': ui.get('renderer', 'generic'),
            'filters': [{'id': fid, 'label': flabel} for fid, flabel in ui.get('filters', ())],
        })

    return {'schema': META_SCHEMA, 'indicators': items}
