"""行情下载：唯一依赖 yfinance 的模块（测试与纯计算模块不导入它）。"""

from __future__ import annotations

import time

import yfinance as yf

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
