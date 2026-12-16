"""Build the static site data for GitHub Pages.

Downloads the universe once, scores it for every period, then writes:
  data/summary.json            - sector metadata, rule list, screener rows per period
  data/charts/<PERIOD>/<T>.json - per-ticker OHLC + indicator series + signal stats

Usage:
  python build.py                  # full universe, 1y/2y/5y
  python build.py --only 9988.HK,0700.HK
  python build.py --periods 2y
"""

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from analytics import build_chart_payload, download_universe, run_screener
from config import DEFAULT_PARAMS, SECTOR_LABELS, SECTOR_UNIVERSE, SIGNAL_RULES

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
CHARTS = DATA / 'charts'
BARS = 240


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--periods', default='1y,2y,5y', help='comma separated period slices to publish')
    ap.add_argument('--only', default='', help='comma separated tickers to limit the run')
    args = ap.parse_args()
    periods = tuple(p.strip() for p in args.periods.split(',') if p.strip())

    universe = SECTOR_UNIVERSE
    if args.only:
        wanted = {t.strip().upper() for t in args.only.split(',') if t.strip()}
        universe = {sec: [t for t in tickers if t.upper() in wanted]
                    for sec, tickers in SECTOR_UNIVERSE.items()}
        universe = {sec: t for sec, t in universe.items() if t}

    all_tickers = [t for tickers in universe.values() for t in tickers]
    print(f"Universe: {len(all_tickers)} tickers across {len(universe)} sectors")

    frames = download_universe(all_tickers)
    if not frames:
        print('ERROR: no data downloaded (upstream Yahoo failure?)', file=sys.stderr)
        return 1

    missing = [t for t in all_tickers if t not in frames]
    if missing:
        print(f"WARN: {len(missing)} tickers returned no data: {', '.join(missing[:12])}")

    results = run_screener(frames, universe, periods=periods)

    if not any(not r[0].empty for r in results.values()):
        print('ERROR: screener produced no rows', file=sys.stderr)
        return 1

    # Rebuild data/ from scratch so stale tickers/periods cannot linger.
    if DATA.exists():
        shutil.rmtree(DATA)
    CHARTS.mkdir(parents=True, exist_ok=True)

    summary = {}
    for period in periods:
        df_summary, merged = results[period]
        if df_summary.empty:
            continue

        chart_dir = CHARTS / period
        chart_dir.mkdir(parents=True, exist_ok=True)

        for ticker, df_merged in merged.items():
            payload = build_chart_payload(df_merged, ticker, bars=BARS,
                                          proj_len=int(DEFAULT_PARAMS['dpc_proj']))
            (chart_dir / f'{ticker}.json').write_text(
                json.dumps(_clean(payload), separators=(',', ':')), encoding='utf-8'
            )

        sectors = []
        for sec in SECTOR_UNIVERSE:
            if sec not in universe:
                continue
            subset = df_summary[df_summary['Sector'] == sec]
            sectors.append({
                'key': sec,
                'label': SECTOR_LABELS.get(sec, sec),
                'count': int(len(subset)),
                'score': int(subset['Score'].sum()) if len(subset) else 0,
            })

        summary[period] = {
            'rows': df_summary.to_dict(orient='records'),
            'sectors': sectors,
            'count': int(len(df_summary)),
        }
        print(f"Wrote {len(df_summary)} rows / {len(merged)} charts for {period}")

    payload = {
        'generated': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'default_period': '2y' if '2y' in summary else next(iter(summary)),
        'periods': list(summary.keys()),
        'bars': BARS,
        'universe_size': len(all_tickers),
        'available': len(frames),
        'missing': missing,
        'params': {k: v for k, v in DEFAULT_PARAMS.items() if k != 'period'},
        'rules': [{'id': r['id'], 'name': r['name'], 'side': r['side'],
                   'weight': r['weight'], 'dedupe': r['dedupe']} for r in SIGNAL_RULES],
        'by_period': summary,
    }

    (DATA / 'summary.json').write_text(
        json.dumps(_clean(payload), ensure_ascii=False, separators=(',', ':')), encoding='utf-8'
    )
    size_mb = (DATA / 'summary.json').stat().st_size / 1e6
    print(f"data/summary.json = {size_mb:.2f} MB, periods = {', '.join(summary)}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
