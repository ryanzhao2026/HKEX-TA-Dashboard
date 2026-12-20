"""build.py 编排冒烟：不联网，用合成行情跑通「下载 → 打分 → 写 JSON」。"""
import json
import sys

import build


def _frames(daily_ohlcv):
    return {"TEST.HK": daily_ohlcv, "TEST2.HK": daily_ohlcv * 1.01}


def test_build_writes_summary_and_charts(monkeypatch, tmp_path, daily_ohlcv):
    monkeypatch.setattr(build, "DATA", tmp_path / "data")
    monkeypatch.setattr(build, "CHARTS", tmp_path / "data" / "charts")
    monkeypatch.setattr(build, "download_universe", lambda tickers, **kw: _frames(daily_ohlcv))
    monkeypatch.setattr(build, "SECTOR_UNIVERSE", {"Financials": ["TEST.HK", "TEST2.HK"]})
    monkeypatch.setattr(sys, "argv", ["build.py", "--periods", "2y", "--only", "TEST.HK,TEST2.HK"])

    assert build.main() == 0

    summary = json.loads((tmp_path / "data" / "summary.json").read_text(encoding="utf-8"))
    assert summary["periods"] == ["2y"] and summary["bars"] == 240
    assert summary["indicators"] == ["td", "nw", "rsi", "macd", "dpc", "ft"]
    assert [r["id"] for r in summary["rules"]][0] == "buy_td9_ft"
    assert len(summary["rules"]) == 14
    assert set(summary["params"]) >= {
        "h_dy", "mult_dy", "h_wk", "mult_wk", "ft_window", "ft_lr_window", "ft_alpha",
        "dpc_length", "dpc_proj", "dpc_ma_type", "dpc_ma_len", "dpc_filter",
        "rsi_window", "macd_fast", "macd_slow", "macd_signal",
    }
    assert summary["by_period"]["2y"]["count"] == 2

    meta = json.loads((tmp_path / "data" / "meta.json").read_text(encoding="utf-8"))
    assert meta["schema"] == 2
    assert [i["id"] for i in meta["indicators"]] == summary["indicators"]

    chart = json.loads((tmp_path / "data" / "charts" / "2y" / "TEST.HK.json").read_text(encoding="utf-8"))
    for key in ("dates", "ohlc", "close", "dpc_upper", "dpc_proj", "nw_dy_y", "rsi",
                "macd_hist", "setup", "tdst_sup", "ft_daily", "upper_diff", "stats"):
        assert key in chart, key
    # 合成行情落在 2y 窗口内只有 ~167 根，切片后不足 bars=240，按实际长度对齐即可
    n = len(chart["dates"])
    assert n == len(chart["close"]) == len(chart["ohlc"]) == len(chart["rsi"]) and 100 < n <= 240
    assert chart["dpc_proj_bars"] == 30 and len(chart["dpc_proj"]["upper"]) == 31
    assert "buy_dpc" in [r["id"] for r in summary["rules"]]
