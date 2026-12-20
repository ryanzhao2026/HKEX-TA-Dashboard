# HKEX TA Dashboard · 港股技术面仪表盘

把原本跑在 Jupyter / Colab 里的 `ipywidgets` 选股仪表盘改成**纯静态站点**，托管在 GitHub Pages。

线上地址（部署后）：`https://ryanzhao2026.github.io/HKEX-TA-Dashboard/`

## 为什么改架构

GitHub Pages 只能托管静态文件，跑不了 Python，也跑不了 `ipywidgets` / `mplfinance`。
所以沿用「CI 算数、浏览器画图」的分工：

```
GitHub Actions  ──python build.py──▶  data/*.json  ──▶  GitHub Pages（静态）
   yfinance 抓日线     指标 + 打分        JSON 快照        index.html + app.js 画图
```

- 计算仍在 Python 里做，`indicators/*.py` 的公式与 notebook **逐行一致**；
- 前端换成一个零依赖的 `<canvas>` 渲染器，替代 `plotting.py` + `dashboard.py` 的 `mplfinance` 图；
- 选股表、板块 Tab、筛选器、指标开关、历史信号统计全部保留。

## 目录

```
HKEX-TA-Dashboard/
├── config.py                 # 股票池、全局参数（DEFAULT_PARAMS 作为指标参数的覆盖层）、ENABLED_INDICATORS
├── core/
│   ├── registry.py           # 指标注册表：Indicator / Rule / @register / rules_for
│   ├── data.py               # 下载、重试、清洗（唯一 import yfinance 的地方）
│   ├── scoring.py            # 指标计算 → 周线合并 → 按规则打分 → 历史信号统计
│   └── export.py             # 图表 payload、NaN/Inf 清洗
│   └── meta.py               # data/meta.json：给前端的极简指标清单（schema 2）
├── indicators/               # 每个指标一个文件，自描述（参数 / 输出 / 规则 / UI）
│   ├── nw_envelope.py        # NW 包络
│   ├── td_sequential.py      # TD Sequential
│   ├── fisher.py             # Fisher Transform
│   ├── donchian.py           # 唐奇安预测通道 DPC
│   ├── rsi.py
│   └── macd.py
├── tests/                    # pytest：每个指标 + golden 快照（改指标前先跑）
├── build.py                  # 只做流程编排：下载 → 遍历注册表打分 → 导出 JSON
├── index.html / style.css / app.js   # 页面与 Canvas 图表
├── requirements.txt / requirements-dev.txt
└── .github/workflows/{deploy.yml, ci.yml}
```

## 指标

| 指标 | 说明 |
| --- | --- |
| NW 包络 | Nadaraya-Watson 高斯核加权均值 ± MAE×倍数；日线用 `h=8, mult=3`，周线同参 |
| 周线口径 | 日线 `resample('W-FRI')` 聚合，用 `merge_asof(direction='backward')` 贴回日线，无未来函数 |
| TD Sequential | Setup 1–9、Perfected 判定、TDST 支撑/阻力、Countdown 1–13（含 TDST 失效规则） |
| Fisher Transform | 两轮随机化 + 线性回归端点 + EMA，日线与周线各一条 |
| 唐奇安预测通道 DPC | 移植自 Zeiierman《Donchian Predictive Channel》(Pine v6)：20 日高低点通道 + 线性回归斜率向前投影 30 根 K 线；信号为通道内侧回抽（`high` 回落上轨且 `close > mid` 看跌，镜像看涨），可选 SMA100 过滤，`len` 根冷却 |
| RSI | Wilder 14 |
| MACD | 12 / 26 / 9 |

## 汇总打分（信号规则）

14 条规则不再集中写在 `config.py`，而是由**各自所属的指标模块**声明（`Rule(id=..., name=...,
side=..., weight=..., dedupe=..., mask=lambda d: ...)`），由 `core.registry.rules_for()` 统一展开：
**先全部 BUY 再全部 SELL，同侧按指标 `order` + 声明顺序**，顺序与重构前一致（有 golden 锁定）。
同一份规则同时驱动「当前 Score」和「历史信号统计」，避免两套逻辑漂移。
买入记正分、卖出记负分，权重 1–3。`dedupe=True` 的规则在历史统计里只计连续信号簇的第一根。

## data/meta.json（极简指标清单，schema 2）

`build.py` 另外写一份 `data/meta.json`：只有「有哪些指标、label、主图/子图、默认是否勾选、
专用渲染器、筛选项」这几项，够前端将来据此自动生成控件。**当前前端还不读它**，对线上显示没有影响；
颜色/线宽/坐标轴域等细节仍留在各指标模块的 `ui` 里，等前端真按 meta 渲染时再往
`core/meta.py` 的 `build_meta()` 加字段并把 `META_SCHEMA` 加一。

## 新增一个指标（插件式）

只要在 `indicators/` 下新建一个文件，**不需要改 build.py / scoring / export / 其它指标**：

```python
# indicators/kdj.py
from core.registry import Indicator, Rule, register

@register
class KDJ(Indicator):
    id = "kdj"                # 同时是 payload / 前端控件的键
    label = "KDJ"
    order = 70                # 决定计算、打分、图表的顺序
    timeframes = ("daily",)
    params = {"kdj_n": 9}     # 模块默认值；config.DEFAULT_PARAMS 同名键优先
    outputs = ({"key": "k", "col": "K", "nd": 2}, ...)   # 写进 chart payload 的序列
    rules = (Rule(id="buy_kdj", name="Buy: KDJ 超卖金叉", side="BUY", weight=2, dedupe=True,
                  mask=lambda d: (d["K"] > d["D"]) & (d["J"] < 20)),)

    def compute(self, df, p, tf):     # tf = "daily" | "weekly"
        df["K"], df["D"], df["J"] = ...
        return df
```

- `indicators/__init__.py` 用 `pkgutil.iter_modules` 自动发现，下划线开头的文件不导入；
- 规则、payload 序列、前端控件（`ui`）都从该文件派生，`rules_for()` 会做 id 唯一性 / side / weight 校验；
- 属于周线口径的列声明 `weekly_cols` / `weekly_anchor`，会自动并入 `merge_asof` 的合并列；
- 自定义图形走 `art(df, payload, p)`（DPC 的预测锥就是这样加的）；
- 注意：选股表的 16 列是固定表格（`core.scoring.TABLE_COLUMNS`），依赖 `nw / td / ft / rsi / macd`
  这些**核心指标**；`config.ENABLED_INDICATORS`（默认 `None` = 全部）主要用来裁剪可选指标；
- `tests/test_registry.py` 里有一个「只丢一个文件」的临时插件用例，可照着写自己的测试。

## 界面

- **周期**：1 年 / 2 年 / 5 年（一次下载、切片计算，切换不额外请求）
- **板块 Tab**：10 个板块 + 全部，Tab 上显示该板块成分股 Score 合计
- **筛选**：可操作（|Score| ≥ 2）/ NW 突破 / TD 8-9 或 CD 12-13 / FT 超买超卖 / RSI 超买超卖
- **点任意一行**：下方画出该股仪表盘 —— 蜡烛图 + 日/周 NW 包络 + 唐奇安预测通道（历史通道 + 右端虚线预测锥）
  + TD 的 9/13 标注 + TDST 虚线，子图可勾选 NW 振荡、FT、RSI、MACD
- **信号统计**：按 5 / 10 / 20 日远期收益给出每条规则的出现次数、胜率、中位与均值

## 本地运行

```bash
pip install -r requirements.txt
python build.py                     # 生成 data/（首次约 2-4 分钟）
python -m http.server 8000          # 必须走 HTTP，file:// 下 fetch 会被拦
# 打开 http://localhost:8000
```

先跑测试（不联网，约 1 秒）：

```bash
pip install -r requirements-dev.txt
python -m pytest -q                 # 38 passed
UPDATE_GOLDEN=1 python -m pytest -q # 仅在有意改变指标输出时刷新 golden 基线
```

只算几个票调参：

```bash
python build.py --only 9988.HK,0700.HK --periods 2y
```

> Yahoo 对云主机 / 数据中心 IP 限流很严，沙箱里常返回 429。
> 本项目的前提就是**取数放在 GitHub Actions 里跑**，本地抓取失败属预期现象。

## 自动化

`.github/workflows/deploy.yml`：

- 触发：`push` 到 main、工作日 10:10 UTC（港股收盘后）、手动 `workflow_dispatch`
- 步骤：装依赖 → `build.py` → 数据无变化则跳过提交，否则提交并推送 → 部署 Pages
- 单个品种失败不中断整体；全部失败时脚本返回非零退出码，CI 会红

首次部署需在 **Settings → Pages → Source** 选择 **GitHub Actions**。

## 已知限制

- 港股代码在 Yahoo 上的覆盖：部分小票、次新股历史不足，会被 `len < 60` 过滤掉
- 周线按自然周（周五收盘）切分，与你所用软件若按交易日计数会有细微差别
- MACD 的 EMA 从序列首根递推，未做前 26 根丢弃预热，与部分软件口径略有差异
- NW 包络用整段序列的 MAE 作为通道宽度，属于事后统计量，不做重绘
- DPC 的预测锥只在最后一根 K 线上用两个回归斜率外推，是机械外推而非概率预测；参数（`dpc_length=20`、`dpc_proj=30`、`dpc_ma_type=SMA`、`dpc_ma_len=100`、`dpc_filter=True`）在 `config.py` 的 `DEFAULT_PARAMS` 里
- 页面为日线及以上周期，分时数据不在范围内

## 免责声明

本项目仅用于技术演示与图表研究，数据来自公开渠道，可能存在缺失、延迟或错误。
**不构成任何投资建议**，不推荐任何具体金融产品的买卖、持有或择时。使用者需自行独立判断并承担全部风险。
