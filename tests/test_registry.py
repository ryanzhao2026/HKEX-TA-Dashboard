"""注册表契约：自动发现、排序、规则展开、以及「新增指标只加一个文件」。"""
import importlib
import sys
from pathlib import Path

import pytest

from config import DEFAULT_PARAMS
from core import registry
from core.export import build_chart_payload
from core.scoring import score_ticker

INDICATORS_DIR = Path(__file__).resolve().parent.parent / "indicators"

BASE_IDS = ["td", "nw", "rsi", "macd", "dpc", "ft"]  # 按 order 排序

PLUGIN_SRC = '''
"""临时插件：只放这一个文件，看它能否自动注册并进入打分/图表。"""
from core.registry import Indicator, Rule, register


@register
class KDJ(Indicator):
    id = "kdj"
    label = "KDJ"
    order = 70
    params = {"kdj_n": 9}
    outputs = ({"key": "k", "col": "K", "nd": 2},
               {"key": "d", "col": "D", "nd": 2},
               {"key": "j", "col": "J", "nd": 2})
    rules = (Rule(id="buy_kdj", name="Buy: KDJ 超卖金叉", side="BUY", weight=2, dedupe=True,
                  mask=lambda d: (d["K"] > d["D"]) & (d["K"].shift() <= d["D"].shift())
                                 & (d["J"] < 20)),)

    def compute(self, df, p, tf):
        if tf != "daily":
            return df
        n = p["kdj_n"]
        low = df["Low"].rolling(n).min()
        high = df["High"].rolling(n).max()
        rsv = (df["Close"] - low) / (high - low).replace(0, float("nan")) * 100.0
        k = rsv.ewm(alpha=1 / 3, adjust=False).mean()
        d = k.ewm(alpha=1 / 3, adjust=False).mean()
        df["K"], df["D"], df["J"] = k, d, 3 * k - 2 * d
        return df
'''


def test_registry_order_and_ids():
    assert [i.id for i in registry.all_indicators()] == BASE_IDS


def test_every_module_in_the_package_is_discovered():
    files = {p.stem for p in INDICATORS_DIR.glob("*.py")
             if p.stem != "__init__" and not p.stem.startswith("_")}
    assert files == {"nw_envelope", "td_sequential", "fisher", "donchian", "rsi", "macd"}
    assert len(registry.all_indicators()) == len(files)


def test_declared_outputs_exist_in_the_payload(daily_ohlcv):
    row, merged = score_ticker(daily_ohlcv, "TEST.HK", "Financials", dict(DEFAULT_PARAMS))
    payload = build_chart_payload(merged, "TEST.HK", bars=240, params=dict(DEFAULT_PARAMS))
    for ind in registry.all_indicators():
        for spec in ind.outputs:
            assert spec["col"] in merged.columns, f"{ind.id} 的列 {spec['col']} 不存在"
            assert spec["key"] in payload, f"{ind.id} 的 payload 键 {spec['key']} 缺失"
    assert "dpc_proj" in payload  # 自定义图形走 Indicator.art


def test_disabling_an_optional_indicator_drops_its_columns_and_rules(daily_ohlcv):
    ids = [i.id for i in registry.all_indicators() if i.id != "dpc"]
    row, merged = score_ticker(daily_ohlcv, "TEST.HK", "Financials", dict(DEFAULT_PARAMS),
                               indicators=registry.all_indicators(ids))
    assert "DPC_Upper" not in merged.columns and "RSI" in merged.columns
    assert all("dpc" not in sid for sid in row["Signals"])
    assert "buy_dpc" not in registry.rule_rows(ids)


def test_disabling_a_core_indicator_fails_loudly(daily_ohlcv):
    ids = [i.id for i in registry.all_indicators() if i.id != "nw"]
    with pytest.raises(KeyError, match="NW_dy_lower"):
        score_ticker(daily_ohlcv, "TEST.HK", "Financials", dict(DEFAULT_PARAMS),
                     indicators=registry.all_indicators(ids))


def test_unknown_indicator_in_enabled_is_loud():
    with pytest.raises(KeyError):
        registry.all_indicators(["nope"])


@pytest.fixture()
def kdj_plugin():
    """往 indicators/ 里丢一个文件，验证「新增指标只加一个文件」。"""
    path = INDICATORS_DIR / "zz_tmp_kdj.py"
    path.write_text(PLUGIN_SRC, encoding="utf-8")
    try:
        importlib.invalidate_caches()
        importlib.import_module("indicators.zz_tmp_kdj")
        yield
    finally:
        path.unlink(missing_ok=True)
        sys.modules.pop("indicators.zz_tmp_kdj", None)
        registry._REGISTRY.pop("kdj", None)


def test_new_indicator_is_one_file(kdj_plugin, daily_ohlcv):
    assert [i.id for i in registry.all_indicators()] == BASE_IDS + ["kdj"]

    rules = registry.rules_for()
    assert [r.id for r in rules][-1] == "sell_dpc"
    assert rules[7].id == "buy_kdj"  # BUY 组末尾、SELL 组之前

    row, merged = score_ticker(daily_ohlcv, "TEST.HK", "Financials", dict(DEFAULT_PARAMS))
    assert "K" in merged.columns and "J" in merged.columns

    payload = build_chart_payload(merged, "TEST.HK", bars=240, params=dict(DEFAULT_PARAMS))
    for key in ("k", "d", "j"):
        assert len(payload[key]) == len(payload["dates"])
    assert any(s["Signal"] == "Buy: KDJ 超卖金叉"
               for s in payload["stats"]["10"])
