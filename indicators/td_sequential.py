"""TD Sequential（DeMark）：Setup 1-9、Countdown 1-13 与 TDST 支撑/阻力。"""

from __future__ import annotations

import numpy as np

from core.registry import Indicator, Rule, register


def add_td_sequential(df):
    n = len(df)
    close = df['Close'].to_numpy()
    high = df['High'].to_numpy()
    low = df['Low'].to_numpy()

    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]
    true_high = np.maximum(high, prev_close)
    true_low = np.minimum(low, prev_close)

    setup_label = np.zeros(n, dtype=np.int8)
    countdown = np.zeros(n, dtype=np.int8)
    tdst_support = np.full(n, np.nan)
    tdst_resistance = np.full(n, np.nan)
    perfected = np.zeros(n, dtype=np.int8)

    setup_type = setup_count = countdown_type = countdown_count = 0
    cur_support = cur_resistance = np.nan

    for i in range(4, n):
        c, c4 = close[i], close[i - 4]

        # 1. Setup Phase
        if c > c4:
            setup_count = setup_count + 1 if setup_type == 1 else 1
            setup_type = 1
        elif c < c4:
            setup_count = setup_count + 1 if setup_type == -1 else 1
            setup_type = -1
        else:
            setup_count = setup_type = 0

        if 1 <= setup_count <= 9:
            setup_label[i] = setup_count if setup_type == 1 else -setup_count

        if setup_count == 9:
            if setup_type == 1:  # Sell Setup
                if max(high[i - 1], high[i]) >= max(high[i - 3], high[i - 2]):
                    perfected[i] = 1
                cur_support = np.min(true_low[i - 8:i + 1])
                countdown_type, countdown_count = 1, 0
            elif setup_type == -1:  # Buy Setup
                if min(low[i - 1], low[i]) <= min(low[i - 3], low[i - 2]):
                    perfected[i] = -1
                cur_resistance = np.max(true_high[i - 8:i + 1])
                countdown_type, countdown_count = -1, 0

        # TDST Breakout & Countdown Invalidation
        if not np.isnan(cur_support) and c < cur_support:
            cur_support = np.nan
            if countdown_type == -1:
                countdown_type = countdown_count = 0

        if not np.isnan(cur_resistance) and c > cur_resistance:
            cur_resistance = np.nan
            if countdown_type == 1:
                countdown_type = countdown_count = 0

        tdst_support[i] = cur_support
        tdst_resistance[i] = cur_resistance

        # 2. Countdown Phase
        if countdown_type != 0 and i >= 2:
            if countdown_type == 1 and c >= high[i - 2]:
                countdown_count += 1
                countdown[i] = countdown_count
            elif countdown_type == -1 and c <= low[i - 2]:
                countdown_count += 1
                countdown[i] = -countdown_count

            if countdown_count == 13:
                countdown_type = countdown_count = 0

    df['Setup_Label'] = setup_label
    df['Countdown'] = countdown
    df['TDST_Support'] = tdst_support
    df['TDST_Resistance'] = tdst_resistance
    df['Perfected'] = perfected
    return df


@register
class TDSequential(Indicator):
    id = 'td'
    label = 'TD Sequential'
    order = 10
    timeframes = ('daily',)
    params = {}
    outputs = (
        {'key': 'tdst_sup', 'col': 'TDST_Support', 'nd': 3},
        {'key': 'tdst_res', 'col': 'TDST_Resistance', 'nd': 3},
        {'key': 'setup', 'col': 'Setup_Label', 'cast': 'int'},
        {'key': 'countdown', 'col': 'Countdown', 'cast': 'int'},
    )
    rules = (
        Rule(id='buy_td9_ft', name='Buy: Perfected TD 9 + FT(D/W) < 20', side='BUY', weight=3,
             dedupe=False,
             mask=lambda d: (d['Perfected'] == -1) & (d['FT_Daily'] < 20) & (d['FT_Weekly'] < 20)),
        Rule(id='buy_td9', name='Buy: TD Setup 9 (All)', side='BUY', weight=2,
             dedupe=False, mask=lambda d: d['Setup_Label'] == -9),
        Rule(id='buy_cd13', name='Buy: TD Countdown 13', side='BUY', weight=3,
             dedupe=True, mask=lambda d: d['Countdown'] == -13),
        Rule(id='sell_td9_ft', name='Sell: Perfected TD 9 + FT(D/W) > 80', side='SELL', weight=3,
             dedupe=False,
             mask=lambda d: (d['Perfected'] == 1) & (d['FT_Daily'] > 80) & (d['FT_Weekly'] > 80)),
        Rule(id='sell_td9', name='Sell: TD Setup 9 (All)', side='SELL', weight=2,
             dedupe=False, mask=lambda d: d['Setup_Label'] == 9),
        Rule(id='sell_cd13', name='Sell: TD Countdown 13', side='SELL', weight=3,
             dedupe=True, mask=lambda d: d['Countdown'] == 13),
    )
    ui = {
        'panel': 'main',
        'default': False,
        'renderer': 'td',
        'series': [
            {'payload_key': 'setup', 'type': 'marker'},
            {'payload_key': 'countdown', 'type': 'marker'},
            {'payload_key': 'tdst_sup', 'type': 'line', 'color': '#f59e0b', 'width': 1, 'dash': True},
            {'payload_key': 'tdst_res', 'type': 'line', 'color': '#f59e0b', 'width': 1, 'dash': True},
        ],
        'filters': [('td', 'TD 9 / CD13 计数')],
    }

    def compute(self, df, p, tf):
        return add_td_sequential(df)
