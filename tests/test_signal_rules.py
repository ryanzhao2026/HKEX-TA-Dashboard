from core import registry


def test_rule_table_is_intact():
    rules = registry.rules_for()
    ids = [r.id for r in rules]
    assert len(ids) == len(set(ids)) == 14
    assert ids == [
        "buy_td9_ft", "buy_td9", "buy_cd13", "buy_nw", "buy_rsi", "buy_macd", "buy_dpc",
        "sell_td9_ft", "sell_td9", "sell_cd13", "sell_nw", "sell_rsi", "sell_macd", "sell_dpc",
    ]
    for r in rules:
        assert r.side in {"BUY", "SELL"} and isinstance(r.weight, int) and callable(r.mask)


def test_rules_come_from_the_indicator_modules():
    """规则归属：每条规则都在它所属指标的 rules 里声明（不再集中在 config.py）。"""
    owner = {r.id: ind.id for ind in registry.all_indicators() for r in ind.rules}
    assert owner["buy_td9"] == "td" and owner["sell_cd13"] == "td"
    assert owner["buy_nw"] == "nw" and owner["buy_rsi"] == "rsi"
    assert owner["buy_macd"] == "macd" and owner["buy_dpc"] == "dpc"
    assert len(owner) == 14


def test_enabled_subset_keeps_buy_before_sell():
    ids = [r.id for r in registry.rules_for(["dpc", "rsi"])]
    assert ids == ["buy_rsi", "buy_dpc", "sell_rsi", "sell_dpc"]
