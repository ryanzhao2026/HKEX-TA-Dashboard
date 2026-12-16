"""JSON 序列化：图表 payload 与 NaN/Inf 清洗。"""

from __future__ import annotations

import numpy as np
import pandas as pd

import config
from config import DEFAULT_PARAMS
from core import registry
from core.scoring import compute_signal_stats


def _num(x, nd=4):
    """JSON-safe float with None for NaN/inf."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(v):
        return None
    return round(v, nd)


def _clean(obj):
    """Recursively replace NaN/Inf/NaT with None so json.dump emits valid JSON."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, float):
        return obj if obj == obj and obj not in (float('inf'), float('-inf')) else None
    if obj is pd.NaT:
        return None
    if hasattr(obj, 'item'):  # numpy scalar -> python scalar
        try:
            return _clean(obj.item())
        except Exception:  # noqa: BLE001
            return None
    return obj


def _series(values, spec):
    """按 outputs 声明序列化一列（int 计数 or 保留 nd 位小数）。"""
    if spec.get('cast') == 'int':
        return [int(v) for v in values]
    return [_num(v, spec.get('nd', 4)) for v in values]


def _enabled(indicators=None):
    if indicators is None:
        return registry.all_indicators(config.ENABLED_INDICATORS)
    return list(indicators)


def build_chart_payload(df, ticker, bars=200, horizons=(5, 10, 20), params=None,
                        indicators=None):
    """Serialises one ticker's OHLC + indicator series for the static canvas chart.

    序列来自各指标模块声明的 ``outputs``；自定义图形由 ``Indicator.art`` 追加。
    """
    inds = _enabled(indicators)
    p = {**DEFAULT_PARAMS, **(params or {})}

    tail = df.tail(bars)
    dates = [d.strftime('%Y-%m-%d') for d in tail.index]

    candle = []
    for o, h, l, c in zip(tail['Open'], tail['High'], tail['Low'], tail['Close']):
        candle.append([_num(o, 3), _num(h, 3), _num(l, 3), _num(c, 3)])

    payload = {
        'ticker': ticker,
        'dates': dates,
        'ohlc': candle,
        'close': [_num(v, 3) for v in tail['Close']],
    }

    for ind in inds:
        for spec in ind.outputs:
            payload[spec['key']] = _series(tail[spec['col']], spec)
        ind.art(df, payload, {**p, **registry.resolve_params(ind, p)})

    stats = {}
    for hz in horizons:
        stats[str(hz)] = compute_signal_stats(df, horizon=hz).to_dict(orient='records')
    payload['stats'] = stats
    return payload
