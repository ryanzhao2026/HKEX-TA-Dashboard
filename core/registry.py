"""指标注册表：所有指标的统一契约。

新增一个指标只需要在 ``indicators/`` 下新建一个 ``.py`` 文件：

    from core.registry import Indicator, Rule, register

    @register
    class KDJ(Indicator):
        id = 'kdj'
        label = 'KDJ'
        order = 70                     # 决定计算/打分/图表顺序
        timeframes = ('daily',)
        params = {'kdj_n': 9}
        outputs = ({'key': 'k', 'col': 'K', 'nd': 2}, ...)
        rules = (Rule(id='buy_kdj', name='Buy: KDJ 金叉', side='BUY',
                      weight=2, dedupe=True, mask=lambda d: ...),)
        ui = {...}                     # 供 data/meta.json 生成前端控件

        def compute(self, df, p, tf):  # 返回加好列的新 df
            ...

``build.py`` / ``core.scoring`` / ``core.export`` 都只遍历注册表，
不需要为新指标改动任何其它文件。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Sequence

import pandas as pd

TIMEFRAMES = ('daily', 'weekly')
SIDES = ('BUY', 'SELL')


@dataclass(frozen=True)
class Rule:
    """一条信号规则：既是 Screener 的打分项，也是历史信号统计的统计项。

    ``mask(df)`` 接收「日线 + 周线」合并后的 DataFrame（含所有指标列），
    返回逐行布尔 Series。
    """

    id: str
    name: str
    side: str
    weight: int
    mask: Callable[[pd.DataFrame], pd.Series]
    dedupe: bool = False


class Indicator:
    """指标基类。子类只需声明元数据并实现 :meth:`compute`。"""

    id: str = ''
    label: str = ''
    order: int = 100
    # 参与计算的 timeframe（'daily' → 日线 df，'weekly' → 周线 df）
    timeframes: Sequence[str] = ('daily',)
    # 模块自带的默认参数；config.DEFAULT_PARAMS 中的同名键会覆盖它
    params: dict[str, Any] = {}
    # 图表/前端需要的序列：[{'key': payload 键, 'col': DataFrame 列, 'nd': 小数位, 'cast': 'int'}]
    outputs: Sequence[dict] = ()
    # 周线要合并进日线的列（按指标顺序拼接），以及主锚点（决定 dropna）
    weekly_cols: Sequence[str] = ()
    weekly_anchor: str | None = None
    # 信号规则：顺序 = 同一指标内的声明顺序
    rules: Sequence[Rule] = ()
    # 前端描述（panel / series / filters / renderer ...），写入 data/meta.json
    ui: dict = {}

    def compute(self, df: pd.DataFrame, p: dict, tf: str) -> pd.DataFrame:
        """在 ``df`` 上添加本指标的列并返回。``p`` 是已解析好的参数字典。"""
        raise NotImplementedError

    def post_merge(self, df: pd.DataFrame, p: dict) -> pd.DataFrame:
        """日线/周线合并之后的派生列钩子（如 NW 的 Upper_Diff / Lower_Diff）。"""
        return df

    def art(self, df: pd.DataFrame, payload: dict, p: dict) -> dict:
        """payload 里的自定义图形数据钩子（如 DPC 的预测锥）。"""
        return payload


# ---------------------------------------------------------------------------
# 注册表
# ---------------------------------------------------------------------------

_REGISTRY: dict[str, Indicator] = {}
_LOADED = False


def _ensure_loaded() -> None:
    """首次访问注册表时导入 indicators 包（触发 pkgutil 自动发现）。"""
    global _LOADED
    if not _LOADED:
        _LOADED = True  # 先置位，避免包内模块反向调用时递归导入
        import indicators  # noqa: F401  pylint: disable=unused-import


def register(cls):
    """类装饰器：实例化指标类并登记到全局注册表。"""
    ind = cls()
    if not ind.id:
        raise ValueError(f'{cls.__name__} 缺少 id')
    if not ind.label:
        raise ValueError(f'{cls.__name__} 缺少 label')
    if ind.id in _REGISTRY:
        raise ValueError(f'重复的指标 id：{ind.id}')
    for tf in ind.timeframes:
        if tf not in TIMEFRAMES:
            raise ValueError(f'{ind.id} 的 timeframe 非法：{tf}')
    for i, rule in enumerate(ind.rules):
        if rule.side not in SIDES:
            raise ValueError(f'{ind.id} 的规则 {rule.id} side 非法：{rule.side}')
        if not isinstance(rule.weight, int):
            raise ValueError(f'{ind.id} 的规则 {rule.id} weight 必须是 int')
    for spec in ind.outputs:
        if 'key' not in spec or 'col' not in spec:
            raise ValueError(f'{ind.id} 的 outputs 条目缺少 key/col')
    _REGISTRY[ind.id] = ind
    return cls


def get(indicator_id: str) -> Indicator:
    _ensure_loaded()
    if indicator_id not in _REGISTRY:
        raise KeyError(f'未注册的指标：{indicator_id}')
    return _REGISTRY[indicator_id]


def all_indicators(enabled: Iterable[str] | None = None) -> list[Indicator]:
    """按 ``order`` 排序返回已注册指标；``enabled`` 为 None 时返回全部。"""
    _ensure_loaded()
    inds = sorted(_REGISTRY.values(), key=lambda i: (i.order, i.id))
    if enabled is not None:
        wanted = list(enabled)
        missing = [x for x in wanted if x not in _REGISTRY]
        if missing:
            raise KeyError(f'config.ENABLED_INDICATORS 里有未注册的指标：{missing}')
        keep = set(wanted)
        inds = [i for i in inds if i.id in keep]
    return inds


def resolve_params(ind: Indicator, overrides: dict | None = None) -> dict:
    """模块默认值 ← config.DEFAULT_PARAMS 覆盖（只取该模块声明过的键）。"""
    p = dict(ind.params)
    if overrides:
        for k in p:
            if k in overrides:
                p[k] = overrides[k]
    return p


def all_params(overrides: dict | None = None) -> dict:
    """所有指标的合并参数表（config 优先，键顺序以 config 为准）。"""
    out = {k: v for k, v in (overrides or {}).items() if k != 'period'}
    for ind in all_indicators():
        for k, v in ind.params.items():
            out.setdefault(k, v)
    return out


def weekly_columns(indicators: Sequence[Indicator] | None = None):
    """(要合并进日线的周线列, 锚点列)。按指标顺序拼接，锚点取第一个声明者。"""
    inds = list(indicators) if indicators is not None else all_indicators()
    cols: list[str] = []
    anchor = None
    for ind in inds:
        cols.extend(ind.weekly_cols)
        if anchor is None and ind.weekly_anchor:
            anchor = ind.weekly_anchor
    if anchor is None and cols:  # 没声明锚点就退化成第一列
        anchor = cols[0]
    return cols, anchor


def rules_for(enabled: Iterable[str] | None = None) -> list[Rule]:
    """展开注册表里的规则：先全部 BUY 再全部 SELL，同侧按指标 order + 声明顺序。"""
    pairs = []
    for ind in all_indicators(enabled):
        for i, rule in enumerate(ind.rules):
            pairs.append(((0 if rule.side == 'BUY' else 1), ind.order, i, rule))
    pairs.sort(key=lambda t: t[:3])
    rules = [t[3] for t in pairs]

    ids = [r.id for r in rules]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f'规则 id 重复：{dupes}')
    return rules


def rule_rows(enabled: Iterable[str] | None = None) -> list[dict]:
    """summary.json 里发布的规则清单（不含 lambda）。"""
    return [{'id': r.id, 'name': r.name, 'side': r.side,
             'weight': r.weight, 'dedupe': bool(r.dedupe)} for r in rules_for(enabled)]
