"""Universe, global parameters and indicator switches.

Ported verbatim from the Colab notebook so that the CI screener and any local
run produce identical numbers.
"""

SECTOR_UNIVERSE = {
    'Consumer Discretionary': [
        '1211.HK', '0175.HK', '2015.HK', '9868.HK', '9988.HK', '9992.HK', '9618.HK',
        '1929.HK', '2020.HK', '0300.HK', '6181.HK', '2331.HK', '2313.HK', '6690.HK',
        '3690.HK', '9961.HK', '0027.HK', '1928.HK', '6862.HK', '9987.HK', '9901.HK'
    ],
    'Consumer Staples': [
        '6618.HK', '0241.HK', '0288.HK', '0291.HK', '9633.HK', '2319.HK', '0322.HK',
        '1876.HK', '1044.HK'
    ],
    'Energy': ['0883.HK', '0857.HK', '0386.HK', '1088.HK'],
    'Financials': [
        '0939.HK', '0005.HK', '3988.HK', '1398.HK', '2388.HK', '3968.HK', '1288.HK',
        '3328.HK', '1658.HK', '0388.HK', '1299.HK', '2318.HK', '2628.HK', '2328.HK'
    ],
    'Health Care': [
        '1099.HK', '2269.HK', '9926.HK', '1801.HK', '6160.HK', '2359.HK', '1093.HK',
        '1177.HK', '3692.HK'
    ],
    'Industrials': [
        '3750.HK', '0669.HK', '2338.HK', '0001.HK', '0267.HK', '0868.HK', '1519.HK',
        '2057.HK', '0316.HK', '0066.HK', '2618.HK'
    ],
    'Information Technology': [
        '0981.HK', '1347.HK', '0968.HK', '9660.HK', '0992.HK', '1810.HK', '2382.HK',
        '0285.HK'
    ],
    'Materials': ['2899.HK', '1378.HK', '3993.HK', '2600.HK'],
    'Real Estate': [
        '0823.HK', '1109.HK', '0016.HK', '2423.HK', '0688.HK', '1113.HK', '0012.HK',
        '1209.HK', '0960.HK', '1997.HK', '0101.HK'
    ],
    'Utilities': ['2688.HK', '0002.HK', '0006.HK', '0003.HK', '0836.HK', '1038.HK'],
}

# Chinese display names for sector tabs (falls back to the English key).
SECTOR_LABELS = {
    'Consumer Discretionary': '非必需消费',
    'Consumer Staples': '必需消费',
    'Energy': '能源',
    'Financials': '金融',
    'Health Care': '医疗保健',
    'Industrials': '工业',
    'Information Technology': '资讯科技',
    'Materials': '原材料',
    'Real Estate': '地产',
    'Utilities': '公用事业',
}

DEFAULT_PARAMS = {
    'period': '2y',
    'h_dy': 8.0,
    'mult_dy': 3.0,
    'h_wk': 8.0,
    'mult_wk': 3.0,
    'ft_window': 8,
    'ft_lr_window': 5,
    'ft_alpha': 0.5,
    # Donchian Predictive Channel (Zeiierman) - replaces the former BOLL bands
    'dpc_length': 20,       # Donchian lookback / cooldown
    'dpc_proj': 30,         # bars projected into the future
    'dpc_ma_type': 'SMA',   # SMA / EMA / WMA / HMA
    'dpc_ma_len': 100,      # signal filter MA length
    'dpc_filter': True,     # require close above/below the MA
    'rsi_window': 14,
    'macd_fast': 12,
    'macd_slow': 26,
    'macd_signal': 9,
}

# 启用的指标 id 列表：None = 注册表里的全部指标（默认）。
# 想按需裁剪构建时间 / JSON 体积时才写成显式列表，例如 ['td', 'nw', 'dpc']。
# 新增指标只要在 indicators/ 下建一个文件即可，不需要改这里。
ENABLED_INDICATORS = None

# 信号规则不再写在本文件：每条规则由它所属的指标模块（indicators/*.py）以
# Rule(id=..., name=..., side=..., weight=..., dedupe=..., mask=...) 的形式声明，
# 由 core.registry.rules_for() 统一展开（先全部 BUY 再全部 SELL，同侧按指标 order）。
# 上面的 DEFAULT_PARAMS 依然是“覆盖层”：模块自带默认参数，这里同名键优先。
