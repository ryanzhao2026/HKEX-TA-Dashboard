"""锁死重构前后的端到端输出：screener 行、规则清单、图表 payload。

golden 文件本身**没有随重构改动**——重构第 2 步（registry + 指标模块）之后
这 3 个快照仍然逐字段一致，才能证明行为未变。
"""
import json

from config import DEFAULT_PARAMS
from core import registry
from core.export import _clean, build_chart_payload
from core.scoring import score_ticker

from golden import check_golden


def _run(daily):
    params = dict(DEFAULT_PARAMS)
    row, merged = score_ticker(daily, "TEST.HK", "Financials", params)
    payload = build_chart_payload(merged, "TEST.HK", bars=240, params=params)
    # 走一遍 build.py 的清洗 + JSON 往返，确保 == 线上 data/ 文件里的内容
    clean = json.loads(json.dumps(_clean(payload), ensure_ascii=False))
    return row, clean


def test_screener_row_golden(daily_ohlcv):
    row, _ = _run(daily_ohlcv)
    got = json.loads(json.dumps(_clean(row), ensure_ascii=False))
    check_golden("screener_row_TEST.HK.json", got)


def test_chart_payload_golden(daily_ohlcv):
    _, payload = _run(daily_ohlcv)
    check_golden("chart_TEST.HK.json", payload)


def test_rule_ids_and_order_golden():
    got = [{"id": r.id, "name": r.name, "side": r.side,
            "weight": r.weight, "dedupe": bool(r.dedupe)} for r in registry.rules_for()]
    check_golden("signal_rules.json", got)
