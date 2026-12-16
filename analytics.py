"""Batch screener engine + historical signal stats.

Ported from the notebook. Two structural changes required for static hosting:

1. Downloads are chunked and retried so a GitHub Actions runner is not
   rate-limited by Yahoo on 100+ tickers.
2. The universe is downloaded once at a long period, then sliced into the
   shorter periods so the site can offer a Period dropdown without re-fetching.
"""

import time

import numpy as np
import pandas as pd
import yfinance as yf

from config import DEFAULT_PARAMS, SIGNAL_RULES
from indicators import apply_daily_indicators, apply_weekly_indicators, dpc_project

CHUNK_SIZE = 25
MAX_RETRIES = 3
DOWNLOAD_PERIOD = '5y'


def _download_chunk(tickers, period):
    last_err = None
    for attempt in range(MAX_RETRIES):
        try:
            raw = yf.download(
                tickers,
                period=period,
                interval='1d',
                group_by='ticker',
                threads=True,
                progress=False,
                auto_adjust=False,
            )
            if raw is not None and len(raw) > 0:
                return raw
            last_err = RuntimeError('empty frame')
        except Exception as exc:  # noqa: BLE001 - network layer, retry then continue
            last_err = exc
        time.sleep(2 * (attempt + 1))
    print(f"  ! chunk failed ({len(tickers)} tickers): {last_err}")
    return None


def download_universe(tickers, period=DOWNLOAD_PERIOD, verbose=True):
    """Downloads daily OHLC once and returns {ticker: DataFrame}."""
    frames = {}
    for start in range(0, len(tickers), CHUNK_SIZE):
        chunk = tickers[start:start + CHUNK_SIZE]
        if verbose:
            print(f"  chunk {start // CHUNK_SIZE + 1}/{(len(tickers) - 1) // CHUNK_SIZE + 1}: {len(chunk)} tickers")
        raw = _download_chunk(chunk, period)
        if raw is None:
            continue

        for ticker in chunk:
            try:
                if len(chunk) > 1:
                    if ticker not in raw.columns.get_level_values(0):
                        continue
                    df = raw[ticker]
                else:
                    df = raw

                df = df.dropna(subset=['Open', 'High', 'Low', 'Close']).copy()
                if len(df) < 60:
                    continue
                if df.index.tz is not None:
                    df.index = df.index.tz_localize(None)
                df.index.name = 'Date'
                frames[ticker] = df
            except Exception:  # noqa: BLE001 - skip malformed ticker
                continue
    return frames


def score_ticker(df_dy_full, ticker, sector, params):
    """Computes all indicators and the confluence score for one ticker.

    Returns (summary_row, merged_frame) or (None, None) when history is too short.
    """
    df_dy = df_dy_full.copy()
    if len(df_dy) < 60:
        return None, None

    df_wk = df_dy.resample('W-FRI').agg({
        'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last'
    }).dropna()
    if len(df_wk) < 20:
        return None, None

    df_dy = apply_daily_indicators(df_dy, params)
    df_wk = apply_weekly_indicators(df_wk, params)

    # Merge Weekly onto Daily (backward-only, zero lookahead)
    wk_cols = ['NW_wk_y', 'NW_wk_upper', 'NW_wk_lower', 'FT_Weekly', 'FT_Weekly_Slope']
    df_merged = pd.merge_asof(
        df_dy.reset_index().sort_values('Date'),
        df_wk[wk_cols].reset_index().sort_values('Date'),
        on='Date',
        direction='backward',
    ).set_index('Date').dropna(subset=['NW_wk_y'])

    if len(df_merged) < 30:
        return None, None

    df_merged['Upper_Diff'] = df_merged['NW_dy_upper'] - df_merged['NW_wk_upper']
    df_merged['Lower_Diff'] = df_merged['NW_dy_lower'] - df_merged['NW_wk_lower']

    # Compute Confluence Score directly from SIGNAL_RULES
    score = 0
    hits = []
    for rule in SIGNAL_RULES:
        if bool(rule['mask'](df_merged).iloc[-1]):
            score += rule['weight'] if rule['side'] == 'BUY' else -rule['weight']
            hits.append(rule['id'])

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


def compute_signal_stats(df, horizon=10):
    """Evaluates historical win rate and forward returns for every rule in SIGNAL_RULES."""
    fwd_ret = (df['Close'].shift(-horizon) / df['Close'] - 1.0) * 100.0
    rows = []

    for rule in SIGNAL_RULES:
        mask = rule['mask'](df).fillna(False)
        if rule.get('dedupe', False):
            mask = mask & ~mask.shift(1, fill_value=False)

        rets = fwd_ret[mask].dropna()
        n = len(rets)
        if n == 0:
            rows.append({
                'Signal': rule['name'], 'Side': rule['side'], 'Occurrences': 0,
                'Win Rate %': None, f'Median {horizon}D %': None, f'Mean {horizon}D %': None,
            })
            continue

        win_rate = ((rets > 0).mean() if rule['side'] == 'BUY' else (rets < 0).mean()) * 100.0

        rows.append({
            'Signal': rule['name'],
            'Side': rule['side'],
            'Occurrences': int(n),
            'Win Rate %': round(float(win_rate), 1),
            f'Median {horizon}D %': round(float(rets.median()), 2),
            f'Mean {horizon}D %': round(float(rets.mean()), 2),
        })

    return pd.DataFrame(rows)


def _num(x, nd=4):
    """JSON-safe float with None for NaN/inf."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(v):
        return None
    return round(v, nd)


def build_chart_payload(df, ticker, bars=200, horizons=(5, 10, 20), proj_len=30):
    """Serialises one ticker's OHLC + indicator series for the static canvas chart."""
    tail = df.tail(bars)
    dates = [d.strftime('%Y-%m-%d') for d in tail.index]

    # Donchian Predictive Channel forecast, anchored on the very last bar.
    last = df.iloc[-1]
    p_up, p_mid, p_lo = dpc_project(
        last['DPC_Upper'], last['DPC_Mid'], last['DPC_Lower'],
        proj_len, last['DPC_MidSlope'], last['DPC_RngSlope'],
    )

    candle = []
    for o, h, l, c in zip(tail['Open'], tail['High'], tail['Low'], tail['Close']):
        candle.append([_num(o, 3), _num(h, 3), _num(l, 3), _num(c, 3)])

    stats = {}
    for hz in horizons:
        stats[str(hz)] = compute_signal_stats(df, horizon=hz).to_dict(orient='records')

    return {
        'ticker': ticker,
        'dates': dates,
        'ohlc': candle,
        'close': [_num(v, 3) for v in tail['Close']],
        'nw_dy_y': [_num(v, 3) for v in tail['NW_dy_y']],
        'nw_dy_upper': [_num(v, 3) for v in tail['NW_dy_upper']],
        'nw_dy_lower': [_num(v, 3) for v in tail['NW_dy_lower']],
        'nw_wk_y': [_num(v, 3) for v in tail['NW_wk_y']],
        'nw_wk_upper': [_num(v, 3) for v in tail['NW_wk_upper']],
        'nw_wk_lower': [_num(v, 3) for v in tail['NW_wk_lower']],
        'dpc_upper': [_num(v, 3) for v in tail['DPC_Upper']],
        'dpc_mid': [_num(v, 3) for v in tail['DPC_Mid']],
        'dpc_lower': [_num(v, 3) for v in tail['DPC_Lower']],
        'dpc_bull': [int(v) for v in tail['DPC_Bull']],
        'dpc_bear': [int(v) for v in tail['DPC_Bear']],
        'dpc_mid_slope': [_num(v, 5) for v in tail['DPC_MidSlope']],
        'dpc_proj_bars': proj_len,
        'dpc_proj': {
            'upper': [_num(v, 3) for v in p_up],
            'mid': [_num(v, 3) for v in p_mid],
            'lower': [_num(v, 3) for v in p_lo],
        },
        'tdst_sup': [_num(v, 3) for v in tail['TDST_Support']],
        'tdst_res': [_num(v, 3) for v in tail['TDST_Resistance']],
        'setup': [int(v) for v in tail['Setup_Label']],
        'countdown': [int(v) for v in tail['Countdown']],
        'upper_diff': [_num(v, 4) for v in tail['Upper_Diff']],
        'lower_diff': [_num(v, 4) for v in tail['Lower_Diff']],
        'ft_daily': [_num(v, 2) for v in tail['FT_Daily']],
        'ft_weekly': [_num(v, 2) for v in tail['FT_Weekly']],
        'ft_weekly_slope': [_num(v, 3) for v in tail['FT_Weekly_Slope']],
        'rsi': [_num(v, 2) for v in tail['RSI']],
        'macd': [_num(v, 4) for v in tail['MACD']],
        'macd_signal': [_num(v, 4) for v in tail['MACD_Signal']],
        'macd_hist': [_num(v, 4) for v in tail['MACD_Hist']],
        'stats': stats,
    }
