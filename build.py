"""Build the static site data for GitHub Pages.

只做流程编排：下载 → 遍历指标注册表打分 → 导出 JSON。所有指标细节都在
``indicators/*.py`` 里，新增指标不需要改本文件。

Writes:
  data/summary.json             - sector metadata, rule list, screener rows per period
  data/meta.json                - minimal indicator manifest for the frontend (schema 2)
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

from config import DEFAULT_PARAMS, ENABLED_INDICATORS, SECTOR_LABELS, SECTOR_UNIVERSE
from core import registry
from core.data import download_universe
from core.export import _clean, build_chart_payload
from core.meta import build_meta
from core.scoring import run_screener

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
CHARTS = DATA / 'charts'
BARS = 240


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--periods', default='1y,2y,5y', help='comma separated period slices to publish')
    ap.add_argument('--only', default='', help='comma separated tickers to limit the run')
    args = ap.parse_args()
    periods = tuple(p.strip() for p in args.periods.split(',') if p.strip())

    indicators = registry.all_indicators(ENABLED_INDICATORS)
    print('Indicators: ' + ', '.join(f'{i.id}@{i.order}' for i in indicators))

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
            payload = build_chart_payload(df_merged, ticker, bars=BARS, indicators=indicators)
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
        'params': registry.all_params(DEFAULT_PARAMS),
        'rules': registry.rule_rows([i.id for i in indicators]),
        'indicators': [i.id for i in indicators],
        'by_period': summary,
    }

    (DATA / 'summary.json').write_text(
        json.dumps(_clean(payload), ensure_ascii=False, separators=(',', ':')), encoding='utf-8'
    )
    size_mb = (DATA / 'summary.json').stat().st_size / 1e6
    print(f"data/summary.json = {size_mb:.2f} MB, periods = {', '.join(summary)}")

    # 极简指标清单：前端将来据此生成控件；当前前端不读它，不影响线上显示。
    meta = build_meta(indicators=indicators)
    (DATA / 'meta.json').write_text(
        json.dumps(meta, ensure_ascii=False, separators=(',', ':')), encoding='utf-8'
    )
    print(f"data/meta.json = {len(meta['indicators'])} indicators, schema {meta['schema']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
