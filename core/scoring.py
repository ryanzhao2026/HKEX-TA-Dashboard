"""打分引擎：指标计算 → 周线合并 → 规则打分 → 历史信号统计。

这里只遍历注册表，不认识任何具体指标；新增指标不需要改本文件。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import config
from config import DEFAULT_PARAMS
from core import registry


def _enabled(indicators=None):
    """None → 按 config.ENABLED_INDICATORS 取（None 表示全部）；显式列表原样使用。"""
    if indicators is None:
        return registry.all_indicators(config.ENABLED_INDICATORS)
    return list(indicators)


def apply_indicators(df, params, tf, indicators=None):
    """按注册表顺序在 df 上跑完所有指标（tf = 'daily' | 'weekly'）。"""
    for ind in _enabled(indicators):
        if tf not in ind.timeframes:
            continue
        df = ind.compute(df, registry.resolve_params(ind, params), tf)
    return df


# Screener 表格的 16 列固定，不随指标增减而变（暂不泛型化）。
# 这些列由「核心指标」产出，所以 nw / td / ft / rsi / macd 必须保持启用；
# ENABLED_INDICATORS 主要用来裁剪可选指标（例如 dpc）或临时关掉某个过滤项。
TABLE_COLUMNS = (
    'NW_dy_lower', 'NW_dy_upper', 'NW_wk_lower', 'NW_wk_upper',
    'Setup_Label', 'Countdown', 'TDST_Support', 'TDST_Resistance',
    'FT_Daily', 'FT_Weekly', 'FT_Weekly_Slope', 'RSI', 'MACD_Hist',
)


def _require_table_columns(df):
    missing = [c for c in TABLE_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(
            'Screener 表格缺少列 ' + ', '.join(missing)
            + '：对应指标（nw/td/ft/rsi/macd）必须启用，见 config.ENABLED_INDICATORS'
        )


def score_ticker(df_dy_full, ticker, sector, params=None, indicators=None):
    """Computes all indicators and the confluence score for one ticker.

    Returns (summary_row, merged_frame) or (None, None) when history is too short.
    """
    p = {**DEFAULT_PARAMS, **(params or {})}
    inds = _enabled(indicators)

    df_dy = df_dy_full.copy()
    if len(df_dy) < 60:
        return None, None

    df_wk = df_dy.resample('W-FRI').agg({
        'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last'
    }).dropna()
    if len(df_wk) < 20:
        return None, None

    df_dy = apply_indicators(df_dy, p, 'daily', inds)
    df_wk = apply_indicators(df_wk, p, 'weekly', inds)

    # Merge Weekly onto Daily (backward-only, zero lookahead)
    wk_cols, anchor = registry.weekly_columns(inds)
    if wk_cols:
        df_merged = pd.merge_asof(
            df_dy.reset_index().sort_values('Date'),
            df_wk[wk_cols].reset_index().sort_values('Date'),
            on='Date',
            direction='backward',
        ).set_index('Date').dropna(subset=[anchor])
    else:  # 启用的指标都不产出周线列时，不需要合并
        df_merged = df_dy

    if len(df_merged) < 30:
        return None, None

    for ind in inds:
        df_merged = ind.post_merge(df_merged, registry.resolve_params(ind, p))

    _require_table_columns(df_merged)

    # Compute Confluence Score directly from the registered signal rules
    rules = registry.rules_for([i.id for i in inds])
    score = 0
    hits = []
    for rule in rules:
        if bool(rule.mask(df_merged).iloc[-1]):
            score += rule.weight if rule.side == 'BUY' else -rule.weight
            hits.append(rule.id)

    last_close = float(df_merged['Close'].iloc[-1])
    prev_close = float(df_merged['Close'].iloc[-2])
    chg_pct = (last_close / prev_close - 1.0) * 100.0

    if df_merged['NW_dy_lower'].iloc[-1] < df_merged['NW_wk_lower'].iloc[-1]:
        nw_sig = 'BUY'
    elif df_merged['NW_dy_upper'].iloc[-1] > df_merged['NW_wk_upper'].iloc[-1]:
        nw_sig = 'SELL'
    else:
        nw_sig = '-'

    tdst_sup = df_merged['TDST_Support'].iloc[-1]
    tdst_res = df_merged['TDST_Resistance'].iloc[-1]
    dist_sup = ((last_close - tdst_sup) / tdst_sup * 100.0) if not np.isnan(tdst_sup) else np.nan
    dist_res = ((tdst_res - last_close) / last_close * 100.0) if not np.isnan(tdst_res) else np.nan

    row = {
        'Sector': sector,
        'Ticker': ticker,
        'Close': round(last_close, 3),
        '1D %': round(chg_pct, 2),
        'NW Signal': nw_sig,
        'TD Setup': int(df_merged['Setup_Label'].iloc[-1]),
        'TD CD': int(df_merged['Countdown'].iloc[-1]),
        'TDST Sup %': round(float(dist_sup), 1) if not np.isnan(dist_sup) else None,
        'TDST Res %': round(float(dist_res), 1) if not np.isnan(dist_res) else None,
        'FT Daily': round(float(df_merged['FT_Daily'].iloc[-1]), 1),
        'FT_D': '↑' if df_merged['FT_Daily'].iloc[-1] >= df_merged['FT_Daily'].iloc[-2] else '↓',
        'FT Weekly': round(float(df_merged['FT_Weekly'].iloc[-1]), 1),
        'FT_W': '↑' if df_merged['FT_Weekly_Slope'].iloc[-1] >= 0 else '↓',
        'RSI': round(float(df_merged['RSI'].iloc[-1]), 1),
        'MACD Hist': round(float(df_merged['MACD_Hist'].iloc[-1]), 3),
        'Score': score,
        'Last Date': df_merged.index[-1].strftime('%Y-%m-%d'),
        'Signals': hits,
    }
    return row, df_merged


def run_screener(frames, sector_dict, periods=('1y', '2y', '5y'), params=None, verbose=True):
    """Scores every ticker for each period slice.

    Returns {period: (summary_df, {ticker: merged_df})}.
    """
    p = {**DEFAULT_PARAMS, **(params or {})}
    ticker_to_sector = {t: sec for sec, tickers in sector_dict.items() for t in tickers}
    today = pd.Timestamp.today().normalize()
    years = {'1y': 1, '2y': 2, '5y': 5}

    out = {}
    for period in periods:
        n_years = years.get(period, 5)
        cutoff = today - pd.DateOffset(years=n_years)
        rows, merged_store = [], {}

        for ticker, df_full in frames.items():
            try:
                df_slice = df_full[df_full.index >= cutoff]
                if len(df_slice) < 60:
                    df_slice = df_full  # short listings: use everything available
                row, df_merged = score_ticker(df_slice, ticker, ticker_to_sector[ticker], p)
                if row is None:
                    continue
                rows.append(row)
                merged_store[ticker] = df_merged
            except Exception as exc:  # noqa: BLE001 - one bad ticker must not kill the run
                if verbose:
                    print(f"  - skip {ticker} [{period}]: {type(exc).__name__}: {exc}")
                continue

        df_summary = pd.DataFrame(rows)
        if not df_summary.empty:
            df_summary = df_summary.sort_values(
                by=['Score', 'FT Daily'], ascending=[False, True]
            ).reset_index(drop=True)
        out[period] = (df_summary, merged_store)
        if verbose:
            print(f"  {period}: {len(df_summary)} tickers scored")
    return out


def compute_signal_stats(df, horizon=10, rules=None):
    """Evaluates historical win rate and forward returns for every registered rule."""
    if rules is None:
        rules = registry.rules_for(config.ENABLED_INDICATORS)
    fwd_ret = (df['Close'].shift(-horizon) / df['Close'] - 1.0) * 100.0
    rows = []

    for rule in rules:
        mask = rule.mask(df).fillna(False)
        if rule.dedupe:
            mask = mask & ~mask.shift(1, fill_value=False)

        rets = fwd_ret[mask].dropna()
        n = len(rets)
        if n == 0:
            rows.append({
                'Signal': rule.name, 'Side': rule.side, 'Occurrences': 0,
                'Win Rate %': None, f'Median {horizon}D %': None, f'Mean {horizon}D %': None,
            })
            continue

        win_rate = ((rets > 0).mean() if rule.side == 'BUY' else (rets < 0).mean()) * 100.0

        rows.append({
            'Signal': rule.name,
            'Side': rule.side,
            'Occurrences': int(n),
            'Win Rate %': round(float(win_rate), 1),
            f'Median {horizon}D %': round(float(rets.median()), 2),
            f'Mean {horizon}D %': round(float(rets.mean()), 2),
        })

    return pd.DataFrame(rows)
