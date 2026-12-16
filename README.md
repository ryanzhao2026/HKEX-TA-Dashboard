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

- 计算仍在 Python 里做，`indicators.py` / `analytics.py` 的公式与 notebook **逐行一致**；
- 前端换成一个零依赖的 `<canvas>` 渲染器，替代 `plotting.py` + `dashboard.py` 的 `mplfinance` 图；
- 选股表、板块 Tab、筛选器、指标开关、历史信号统计全部保留。

## 目录

```
HKEX-TA-Dashboard/
├── config.py                 # 股票池、参数、统一 SIGNAL_RULES（原文照搬）
├── indicators.py             # NW 包络 / TD Sequential / Fisher Transform / 唐奇安预测通道 DPC / RSI / MACD
├── analytics.py              # 批量下载 + 打分 + 历史信号统计 + JSON 序列化
├── build.py                  # 生成 data/summary.json 与 data/charts/<周期>/<代码>.json
├── index.html                # 页面骨架
├── style.css                 # 暗色主题
├── app.js                    # 选股表 / 筛选 / Canvas 图表 / 信号统计
├── requirements.txt
└── .github/workflows/deploy.yml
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

## 汇总打分（SIGNAL_RULES）

14 条规则共用同一份 `SIGNAL_RULES`，同时驱动「当前 Score」和「历史信号统计」，避免两套逻辑漂移。
买入记正分、卖出记负分，权重 1–3。`dedupe=True` 的规则在历史统计里只计连续信号簇的第一根。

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
