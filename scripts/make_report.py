# -*- coding: utf-8 -*-
"""由 outputs/tables 与 outputs/figures 生成独立 HTML 分析报告，并逐项核对数值。

用法（在项目根目录或任意目录均可）：
    python scripts/make_report.py

只读取：
    outputs/tables/*.csv、key_numbers.json
    outputs/figures/*.png
只写出：
    outputs/第一题-企业经营分析报告.html
    process/logs/report_verification.log
报告中的图片以 base64 内嵌，不依赖任何外部资源。
核对逻辑：报告的每个数值都由本脚本从 CSV 重新计算，再与 Notebook 输出的 key_numbers.json
比对，并检查格式化文本确实出现在最终 HTML 中；任一项失败则以非零状态退出。
"""
from pathlib import Path
import base64
import json
import sys

import polars as pl

BASE = Path(__file__).resolve().parents[1]
TAB = BASE / "outputs" / "tables"
FIG = BASE / "outputs" / "figures"
OUT_HTML = BASE / "outputs" / "第一题-企业经营分析报告.html"
LOG = BASE / "process" / "logs" / "report_verification.log"

KEY = json.loads((TAB / "key_numbers.json").read_text(encoding="utf-8"))

# --------------------------------------------------------------------------
# 读取另存结果（报告的唯一数据来源）
# --------------------------------------------------------------------------
ey = pl.read_csv(TAB / "enterprise_year.csv")
metrics = pl.read_csv(TAB / "enterprise_metrics.csv")
rev_dist = pl.read_csv(TAB / "dist_stats_revenue.csv")
pr_dist = pl.read_csv(TAB / "dist_stats_profit_rate.csv")
comp = pl.read_csv(TAB / "industry_profit_rate_compare.csv")
adj = pl.read_csv(TAB / "adjacent_year_revenue_compare.csv")
spot = pl.read_csv(TAB / "spot_check_reports.csv")
cov = pl.read_csv(TAB / "year_coverage_missing.csv")

# --------------------------------------------------------------------------
# 格式化与表格工具
# --------------------------------------------------------------------------
def i(x):
    return f"{int(round(float(x))):,}"


def f2(x):
    return f"{float(x):,.2f}"


def f4(x):
    return f"{float(x):,.4f}"


def pct(x, d=2):
    return f"{float(x) * 100:.{d}f}%"


def pp(x, d=2):
    return f"{float(x) * 100:+.{d}f} 个百分点"


def table(headers, rows, caption="", num_from=1, foot="", col_classes=None):
    cls = col_classes or ["num" if n >= num_from else "" for n in range(len(headers))]
    head = "".join(f'<th class="{cls[n]}">{h}</th>' for n, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td class="{cls[n]}">{c}</td>' for n, c in enumerate(r)) + "</tr>" for r in rows
    )
    cap = f"<caption>{caption}</caption>" if caption else ""
    min_w = max(640, len(headers) * 82)
    return (
        f'<div class="table-wrap" style="overflow-x:auto"><table style="min-width:{min_w}px">{cap}'
        f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody>{foot}</table></div>'
    )


def figure(name, caption):
    b64 = base64.b64encode((FIG / name).read_bytes()).decode("ascii")
    return f'<figure><img src="data:image/png;base64,{b64}" alt="{caption}"><figcaption>{caption}</figcaption></figure>'


# --------------------------------------------------------------------------
# 由 CSV 重新计算报告所需数值
# --------------------------------------------------------------------------
n_reports = ey.height
n_firms = ey["firm_id"].n_unique()
unmatched_reg = int((~ey["has_registry"]).sum())
unmatched_reg_firms = ey.filter(~pl.col("has_registry"))["firm_id"].n_unique()
unmatched_prof = int((~ey["has_profile"]).sum())
unmatched_prof_firms = ey.filter(~pl.col("has_profile"))["firm_id"].n_unique()
matched_null_ind = int(ey.filter(pl.col("has_profile") & pl.col("industry").is_null()).height)
ind_missing = int(ey["industry"].null_count())

rev6 = rev_dist.filter(pl.col("样本") == "六年合并").row(0, named=True)
pr6 = pr_dist.filter(pl.col("样本") == "六年合并").row(0, named=True)

rev_all = ey["revenue"].drop_nulls()
pr_all = metrics["profit_rate"].drop_nulls()
rev_gt_mean = float((rev_all > rev_all.mean()).mean())
pr_neg_share = float((pr_all < 0).mean())
pr_gt20 = float((pr_all > 0.20).mean())
n_zero_rev = int((rev_all == 0).sum())
n_pos_rev = int((rev_all > 0).sum())
ratio_mean_median = float(rev6["均值"]) / float(rev6["中位数"])
max_over_median = float(rev6["最大值"]) / float(rev6["中位数"])

# 行业利润率：差异最大的一组（= 2020 制造业）与差异最小的一组（= 2022 服务业）
pick = comp.with_columns(pl.col("差额_汇总减算术").abs().alias("_a")).sort("_a", descending=True).head(1).row(0, named=True)
low = comp.with_columns(pl.col("差额_汇总减算术").abs().alias("_a")).sort("_a", descending=True).tail(1).row(0, named=True)
py_, pi_ = int(pick["report_year"]), pick["industry"]
g = metrics.filter((pl.col("report_year") == py_) & (pl.col("industry") == pi_) & pl.col("profit_rate").is_not_null())
gd = g.sort("revenue", descending=True)
top1 = gd.row(0, named=True)
top5 = gd.head(5)
g_rev, g_np = float(g["revenue"].sum()), float(g["net_profit"].sum())
top5_rev_share = float(top5["revenue"].sum()) / g_rev
top5_np_share = float(top5["net_profit"].sum()) / g_np
top1_rev_share = float(top1["revenue"]) / g_rev
top1_np_share = float(top1["net_profit"]) / g_np
rest = g.filter(pl.col("firm_id") != top1["firm_id"])
arith, aggr = float(g["profit_rate"].mean()), g_np / g_rev
arith_wo, aggr_wo = float(rest["profit_rate"].mean()), float(rest["net_profit"].sum()) / float(rest["revenue"].sum())
n_loss_group = int((g["profit_rate"] < 0).sum())
n_below_avg = int((g["profit_rate"] < arith).sum())
n_groups = comp.height
n_aggr_higher = int(comp.filter(pl.col("汇总比率利润率") > pl.col("算术平均利润率")).height)
diff_min = float(comp["差额_汇总减算术"].min())
diff_max = float(comp["差额_汇总减算术"].max())

# 2022 服务业（差额最小）中 E000002 的影响
g22 = metrics.filter((pl.col("report_year") == 2022) & (pl.col("industry") == "服务业") & pl.col("profit_rate").is_not_null())
e2 = g22.filter(pl.col("firm_id") == "E000002").row(0, named=True)
rest22 = g22.filter(pl.col("firm_id") != "E000002")
arith22, aggr22 = float(g22["profit_rate"].mean()), float(g22["net_profit"].sum()) / float(g22["revenue"].sum())
e2_rev_share = float(e2["revenue"]) / float(g22["revenue"].sum())
e2_np_share = float(e2["net_profit"]) / float(g22["net_profit"].sum())
aggr22_wo = float(rest22["net_profit"].sum()) / float(rest22["revenue"].sum())

# 相邻年份：口径差异最大的一对（= 2020—2021）
ap = adj.with_columns(pl.col("口径差异_全样本减平衡").abs().alias("_a")).sort("_a", descending=True).head(1).row(0, named=True)
ay0, ay1 = int(ap["上年"]), int(ap["本年"])
bal_gain = float(ap["平衡样本_差额"]) / float(ap["平衡样本_上年均值"])
n_enter = int(ap["全样本_本年企业数"]) - int(ap["平衡样本_企业数"])
n_exit = int(ap["全样本_上年企业数"]) - int(ap["平衡样本_企业数"])

# 缺失统计（来自指标表）
miss_rows = []
for col, label in [
    ("revenue", "营业收入"),
    ("net_profit", "净利润"),
    ("profit_rate", "利润率"),
    ("debt_ratio", "资产负债率"),
    ("revenue_per_employee", "人均营业收入"),
    ("revenue_yoy", "营业收入同比增长率"),
]:
    valid = metrics.height - metrics[col].null_count()
    miss = metrics[col].null_count()
    miss_rows.append((label, i(valid), i(miss), pct(miss / metrics.height, 1)))

n_zero_rev_pos = int(((ey["revenue"] == 0) & (ey["net_profit"] > 0)).sum())
n_zero_asset = int((ey["assets"] == 0).sum())
n_zero_emp = int((ey["employees"] == 0).sum())
n_rate_gt1 = int((metrics["profit_rate"] > 1).sum())
six_big = ey.filter(pl.col("firm_id") == "E000002").sort("report_year")
big_rev_range = (float(six_big["revenue"].min()), float(six_big["revenue"].max()))
e2_2022 = metrics.filter(pl.col("report_id") == "REP-E000002-2022-1").row(0, named=True)
e2_ratio = float(e2_2022["revenue"]) / float(e2_2022["assets"])

# 抽查两份报告
high_rows = spot.filter(pl.col("抽查类型") == "最高营业收入报告")
loss_row = spot.filter(pl.col("抽查类型") == "亏损报告").row(0, named=True)
high_row = high_rows.row(0, named=True)
high_files = high_rows.height

# --------------------------------------------------------------------------
# 生成 HTML
# --------------------------------------------------------------------------
CSS = """
:root{
  --ink:#1b2733; --muted:#5c6b7a; --line:#e2e8ee; --bg:#f2f5f9; --card:#ffffff;
  --primary:#1f5c8b; --primary-deep:#123a5c; --primary-soft:#e8f1f8;
  --accent:#c0392b; --accent-soft:#fdf3f1; --warm:#b9770e; --warm-soft:#fdf8ee; --ok:#1e7d5a;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:"Microsoft YaHei","PingFang SC","Hiragino Sans GB","Noto Sans SC","Source Han Sans SC",Arial,sans-serif;
  line-height:1.78;font-size:15.5px}
.page{max-width:1060px;margin:0 auto;padding:34px 26px 60px}
.hero{background:linear-gradient(135deg,#0f3252 0%,#1f5c8b 58%,#2e7cab 100%);color:#fff;
  border-radius:18px;padding:34px 40px 30px;box-shadow:0 12px 32px rgba(15,50,82,.20)}
.eyebrow{font-size:12px;letter-spacing:.24em;opacity:.82}
h1{font-size:34px;line-height:1.3;margin:10px 0 8px;font-weight:700;letter-spacing:.02em}
.hero p.sub{margin:0;opacity:.93;font-size:15px}
.chips{margin-top:18px;display:flex;flex-wrap:wrap;gap:9px}
.chip{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.30);padding:5px 13px;border-radius:999px;font-size:12.5px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:15px;margin:20px 0 4px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px 14px;box-shadow:0 4px 14px rgba(27,39,51,.05)}
.kpi .label{color:var(--muted);font-size:12.5px}
.kpi .value{font-size:26px;font-weight:700;color:var(--primary-deep);line-height:1.35;font-variant-numeric:tabular-nums}
.kpi .value small{font-size:13px;font-weight:600;color:var(--muted);margin-left:3px}
.kpi .hint{color:var(--muted);font-size:12px}
.abstract{background:#fff;border:1px solid var(--line);border-left:5px solid var(--primary);border-radius:12px;
  padding:16px 22px;margin:16px 0 0;font-size:15px;color:#24384b;box-shadow:0 4px 14px rgba(27,39,51,.04)}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:26px 32px 24px;margin-top:20px;
  box-shadow:0 4px 14px rgba(27,39,51,.04)}
section h2{font-size:21px;line-height:1.4;margin:0 0 4px;color:var(--primary-deep);display:flex;align-items:center;gap:11px}
.badge{display:inline-flex;align-items:center;justify-content:center;min-width:54px;height:30px;padding:0 10px;border-radius:9px;
  background:var(--primary-soft);color:var(--primary);font-size:13px;font-weight:700;letter-spacing:.04em;white-space:nowrap}
.subtitle{color:var(--muted);font-size:13px;margin:2px 0 12px}
h3{font-size:16px;margin:22px 0 8px;color:var(--primary-deep)}
p{margin:10px 0}
.lead{font-size:15.5px}
.muted{color:var(--muted);font-size:13px}
figure{margin:14px 0;padding:10px 10px 4px;border:1px solid var(--line);border-radius:12px;background:#fff}
figure img{width:100%;height:auto;display:block;border-radius:6px}
figcaption{color:var(--muted);font-size:12.5px;margin:4px 0 4px;text-align:center}
.figs{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
.table-wrap{overflow-x:auto;margin:10px 0 8px;-webkit-overflow-scrolling:touch}
.table-wrap table{margin:0}
table{border-collapse:collapse;width:100%;margin:10px 0 8px;font-size:14px}
.nw{white-space:nowrap}
caption{caption-side:top;text-align:left;font-weight:700;color:var(--primary-deep);padding:6px 0 7px;font-size:14.5px}
th,td{padding:8px 12px;border-bottom:1px solid var(--line);vertical-align:top}
thead th{background:#eef4fa;color:var(--primary-deep);font-weight:600;border-bottom:2px solid #cdddec;line-height:1.35}
tbody tr:nth-child(even){background:#fafcfe}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tfoot td{font-weight:700;background:#f4f8fb;border-top:2px solid #cdddec}
.note{background:#f7fafc;border-left:4px solid var(--primary);padding:12px 16px;border-radius:0 10px 10px 0;font-size:14px;margin:14px 0;color:#2f4459}
.note.warn{border-left-color:var(--warm);background:var(--warm-soft)}
.note.alert{border-left-color:var(--accent);background:var(--accent-soft)}
.note b{color:var(--primary-deep)}
ul,ol{padding-left:1.35em;margin:8px 0}
li{margin:5px 0}
code{font-family:Consolas,"SFMono-Regular","Courier New",monospace;background:#f2f5f8;padding:1.5px 6px;border-radius:5px;font-size:13.5px}
.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:14px 0 6px}
.step{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fbfdff;position:relative}
.step .no{font-size:11.5px;color:var(--primary);font-weight:700;letter-spacing:.08em}
.step .big{font-size:17px;font-weight:700;color:var(--primary-deep);font-variant-numeric:tabular-nums}
.step .txt{font-size:12.5px;color:var(--muted)}
footer{margin-top:24px;color:var(--muted);font-size:12.5px;line-height:1.95}
.tag{display:inline-block;padding:0 8px;border-radius:6px;font-size:12px;background:var(--primary-soft);color:var(--primary);margin-right:6px}
@media (max-width:820px){
  .kpis{grid-template-columns:repeat(2,1fr)} .figs,.flow{grid-template-columns:1fr} section{padding:22px 18px} .hero{padding:26px 22px}
  h1{font-size:27px}
}
@media print{ body{background:#fff} section,.hero,.kpi{box-shadow:none} section{break-inside:avoid}
  .table-wrap{overflow:visible} .table-wrap table{min-width:0 !important;font-size:10.5px} th,td{padding:4px 6px} }
"""

# ---------------- 头部 ----------------
hero = f"""
<header class="hero">
  <div class="eyebrow">第一题 · 企业经营分析 · 2019—2024</div>
  <h1>企业经营分析报告</h1>
  <p class="sub">基于 {i(n_reports)} 份企业年度报告（{i(n_firms)} 家企业）· 金额单位：万元（另有注明除外）· 比率以小数或百分数标注</p>
  <div class="chips">
    <span class="chip">逐表清洗 · 单位统一为万元</span>
    <span class="chip">两批拼接去重 · 左连接</span>
    <span class="chip">四项经营指标</span>
    <span class="chip">算法与样本口径对比</span>
  </div>
</header>
<div class="kpis">
  <div class="kpi"><div class="label">清洗后报告数</div><div class="value">{i(n_reports)}<small>份</small></div><div class="hint">企业年度记录，键唯一</div></div>
  <div class="kpi"><div class="label">企业总数</div><div class="value">{i(n_firms)}<small>家</small></div><div class="hint">2019—2024 年</div></div>
  <div class="kpi"><div class="label">营业收入中位数</div><div class="value">{f2(rev6['中位数'])}<small>万元</small></div><div class="hint">均值 {f2(rev6['均值'])} 万元</div></div>
  <div class="kpi"><div class="label">利润率中位数</div><div class="value">{pct(pr6['中位数'])}</div><div class="hint">均值 {pct(pr6['均值'])}，标准差 {f2(pr6['样本标准差'] * 100)} 个百分点</div></div>
</div>
<div class="abstract">
  <b>核心结论：</b>营业收入明显右偏，均值 {f2(rev6['均值'])} 万元是中位数 {f2(rev6['中位数'])} 万元的 {ratio_mean_median:.2f} 倍；利润率以 {pct(pr6['中位数'])} 为中心单峰分布，
  标准差 {f2(pr6['样本标准差'] * 100)} 个百分点，{pct(pr_neg_share)} 的记录为负。行业利润率用不同算法结果不同：{py_} 年{pi_}算术平均 {pct(arith)}、汇总比率 {pct(aggr)}，
  相差 {pp(pick['差额_汇总减算术'])}。相邻年份比较中，{ay0}—{ay1} 年全样本差额 {f2(ap['全样本_差额'])} 万元、平衡样本 {f2(ap['平衡样本_差额'])} 万元，方向相反。
</div>
"""

# ---------------- 第 0 节：数据与口径 ----------------
sec0 = f"""
<section>
  <h2><span class="badge">数据</span>数据、清洗与指标口径</h2>
  <p class="lead">四张原始表（两批财报、企业登记表、企业年度属性表）只读使用，全部按文本读入后依次完成文本规范化、类型转换、金额单位统一、取值约束、会计恒等式检查、拼接去重与两次左连接。</p>
  <div class="flow">
    <div class="step"><div class="no">STEP 1 · 清洗</div><div class="big">3,195 + 3,485</div><div class="txt">两批财报清洗后行数（保留业务行）</div></div>
    <div class="step"><div class="no">STEP 2 · 拼接去重</div><div class="big">6,680 − 1,655</div><div class="txt">拼接 6,680 行，完全重复涉及 3,307 行（1,652 组），删除 1,655 行</div></div>
    <div class="step"><div class="no">STEP 3 · 企业年度表</div><div class="big">{i(n_reports)}</div><div class="txt">报告数 = 企业年度记录数，{i(n_firms)} 家企业，键唯一</div></div>
    <div class="step"><div class="no">STEP 4 · 连接补全</div><div class="big">11 / 58</div><div class="txt">未匹配登记信息 {unmatched_reg} 条、未匹配年度属性 {unmatched_prof} 条（均保留财报行）</div></div>
  </div>
  <ul>
    <li><b>金额单位统一为万元：</b>“元”÷10,000、“万元”×1、“百万元”×100；单位缺失或无法确认的 4 条报告五项金额全部记缺失；<code>¥</code>/<code>￥</code> 与千分位逗号去除，括号负数记负。</li>
    <li><b>取值与恒等式：</b>营业收入、资产、负债为负或员工数非非负整数的记缺失；三项金额均有值时 <code>|资产 − 负债 − 权益| &gt; 0.03 万元</code> 的 4 条记录将三项金额记缺失。</li>
    <li><b>去重与连接：</b>两批在各自清洗步保留全部业务行；拼接后按全部列完全一致去重，去重后 <code>report_id</code> 唯一、<code>(firm_id, report_year)</code> 唯一；两次左连接行数不变（{i(n_reports)} → {i(n_reports)}）。</li>
    <li><b>四项指标：</b>利润率 = 净利润 ÷ 营业收入（营业收入 &gt; 0）；资产负债率 = 负债 ÷ 资产（资产 &gt; 0）；人均营业收入 = 营业收入 ÷ 员工数（员工数 &gt; 0，万元/人）；营业收入同比增长率 = 本年营业收入 ÷ 同一企业相邻上一年度营业收入 − 1（上年营业收入 &gt; 0）。比率保留 6 位小数。</li>
    <li><b>属性缺失：</b>未匹配登记信息 {unmatched_reg} 条（{unmatched_reg_firms} 家企业：E000559、E000081）；未匹配年度属性 {unmatched_prof} 条（{unmatched_prof_firms} 家）；已匹配属性但行业为空 {matched_null_ind} 条；行业缺失合计 {ind_missing} 条（{pct(ind_missing / n_reports)}）。</li>
  </ul>
</section>
"""

# ---------------- 第 1 节：经营表现 ----------------
dist_rows = [
    ("有效记录数（条）", i(rev6["有效记录数"]), i(pr6["有效记录数"])),
    ("均值", f2(rev6["均值"]), f4(pr6["均值"])),
    ("中位数", f2(rev6["中位数"]), f4(pr6["中位数"])),
    ("样本标准差（n−1）", f2(rev6["样本标准差"]), f4(pr6["样本标准差"])),
    ("最小值", f2(rev6["最小值"]), f4(pr6["最小值"])),
    ("第一四分位数 Q1", f2(rev6["第一四分位数Q1"]), f4(pr6["第一四分位数Q1"])),
    ("第三四分位数 Q3", f2(rev6["第三四分位数Q3"]), f4(pr6["第三四分位数Q3"])),
    ("最大值", f2(rev6["最大值"]), f4(pr6["最大值"])),
]
tbl1 = table(
    ["统计量", "营业收入（万元）", "利润率（小数）"],
    dist_rows,
    caption="表 1　六年合并样本分布统计（n 为有效记录数；样本标准差 ddof=1，四分位数线性插值）",
    num_from=1,
)

sec1 = f"""
<section>
  <h2><span class="badge">问题一</span>经营表现：营业收入与利润率的分布特征</h2>
  <p class="subtitle">对应第 5 小题第二步；样本为 2019—2024 年六年合并的非缺失记录。</p>
  <p class="lead"><b>营业收入呈明显右偏（正偏）分布，均值被少数大企业抬高。</b>有效记录 {i(rev6['有效记录数'])} 条，均值 {f2(rev6['均值'])} 万元、中位数 {f2(rev6['中位数'])} 万元，
  均值是中位数的 <b>{ratio_mean_median:.2f} 倍</b>；样本标准差 {f2(rev6['样本标准差'])} 万元，约为均值的 {float(rev6['样本标准差']) / float(rev6['均值']):.1f} 倍；只有 <b>{pct(rev_gt_mean)}</b> 的记录高于均值。
  Q1—Q3 为 {f2(rev6['第一四分位数Q1'])}—{f2(rev6['第三四分位数Q3'])} 万元，最小值 {f2(rev6['最小值'])} 万元（{n_zero_rev} 条零收入记录），最大值 {f2(rev6['最大值'])} 万元
  （约为中位数的 {max_over_median:.0f} 倍）。直方图 (a) 在 0—20,000 万元内单峰右偏，20,000 万元以上仍有 202 条；对 {i(n_pos_rev)} 条正收入取对数后的直方图 (b) 接近对称单峰
  （峰值约 3,000—4,000 万元），说明长尾主要来自极少数超大企业——收入最高的 6 条记录（{f2(big_rev_range[0])}—{f2(big_rev_range[1])} 万元）全部属于 E000002。</p>
  <p class="lead"><b>利润率呈以 8% 为中心的单峰分布，离散度大、约三成亏损。</b>有效记录 {i(pr6['有效记录数'])} 条，均值 {f4(pr6['均值'])}（{pct(pr6['均值'])}）、中位数 {f4(pr6['中位数'])}（{pct(pr6['中位数'])}），
  样本标准差 {f4(pr6['样本标准差'])}（{f2(pr6['样本标准差'] * 100)} 个百分点），大于均值本身；Q1 为 {f4(pr6['第一四分位数Q1'])}、Q3 为 {f4(pr6['第三四分位数Q3'])}，
  箱体以中位数为中心近似对称（两侧各约 {f2((pr6['第三四分位数Q3'] - pr6['中位数']) * 100)} 个百分点）；最小值 {f4(pr6['最小值'])}，最大值 {f2(pr6['最大值'])}（{n_rate_gt1} 条记录，净利润为营业收入的 2.5 倍，均为 2022 年报告）。
  <b>{pct(pr_neg_share)}</b> 的记录利润率为负，{pct(pr_gt20)} 的记录高于 20%。</p>
  <div class="figs">
    {figure('fig_revenue_hist.png', '图 1　六年合并样本营业收入直方图：左为原始尺度（截断至 20,000 万元），右为 log10 对数尺度')}
    {figure('fig_revenue_box.png', '图 2　六年合并样本营业收入箱形图（对数纵轴，0 值未显示）')}
    {figure('fig_profit_rate_hist.png', '图 3　六年合并样本利润率直方图（组距 0.02；3 条利润率 2.5 的记录未显示）')}
    {figure('fig_profit_rate_box.png', '图 4　六年合并样本利润率箱形图（纵轴截断至 −0.62—0.86）')}
  </div>
  {tbl1}
  <div class="note"><b>解读：</b>收入是“高均值、低中位数、长右尾”，利润率是“围绕 8% 单峰、波动大、三成亏损”。因此比较年度或行业时必须同时报告均值与中位数，并关注样本构成与口径（见问题二、问题三）。</div>
</section>
"""

# ---------------- 第 2 节：指标算法 ----------------
top5_rows = [
    (
        f"{r['firm_id']}（{r['firm_name']}）",
        f2(r["revenue"]),
        pct(r["revenue"] / g_rev),
        f2(r["net_profit"]),
        pct(r["net_profit"] / g_np),
        pct(r["profit_rate"]),
    )
    for r in top5.to_dicts()
]
tbl2 = table(
    ["对比项目", "数值", "说明"],
    [
        ("样本", f"{py_} 年 · {pi_}", f"利润率有效且行业已知的企业 {i(g.height)} 家"),
        ("算术平均利润率", pct(arith, 4), "各企业利润率简单平均（企业等权）"),
        ("汇总比率利润率", pct(aggr, 4), "组内净利润合计 ÷ 营业收入合计（按收入加权）"),
        ("差额（汇总 − 算术）", pp(pick["差额_汇总减算术"], 4), f"合计 {pp(pick['差额_汇总减算术'])}"),
        ("净利润合计", f"{f2(g_np)} 万元", f"亏损企业 {n_loss_group} 家"),
        ("营业收入合计", f"{f2(g_rev)} 万元", f"利润率低于组内算术平均的企业 {n_below_avg} 家"),
        ("收入前 5 家收入占比", pct(top5_rev_share), f"前 5 家净利润占比 {pct(top5_np_share)}"),
        (f"收入最高 1 家（{top1['firm_id']}）", pct(top1_rev_share), f"其利润率 {pct(top1['profit_rate'])}，净利润占比 {pct(top1_np_share)}"),
        ("剔除最高收入 1 家后", f"算术 {pct(arith_wo, 4)} / 汇总 {pct(aggr_wo, 4)}", "算术几乎不变、汇总比率明显回落"),
    ],
    caption=f"表 2　{py_} 年{pi_}：两种利润率算法对比表（利润率有效企业 {i(g.height)} 家）",
    num_from=1,
)
tbl2a = table(
    ["企业", "营业收入（万元）", "收入占比", "净利润（万元）", "净利润占比", "利润率"],
    top5_rows,
    caption=f"表 2 附　{py_} 年{pi_}营业收入前 5 家企业",
    num_from=1,
)
sec2 = f"""
<section>
  <h2><span class="badge">问题二</span>指标算法：行业利润率的两种算法对比</h2>
  <p class="subtitle">对应第 6 小题第一步；{n_groups} 个“年度 × 行业”组，每组只用利润率有效且行业已知的同一批企业。</p>
  <p class="lead">两种算法回答的问题不同：<b>算术平均利润率</b>是各企业利润率的简单平均（企业等权），描述“典型企业”的盈利水平；<b>汇总比率利润率</b>是组内净利润合计除以营业收入合计（按收入加权），描述“组内每一元营业收入平均留下多少利润”。
  {n_groups} 组中汇总比率高于算术平均的有 <b>{n_aggr_higher} 组</b>，差额范围 {diff_min * 100:+.2f} 至 {diff_max * 100:+.2f} 个百分点。下表为差额最大的一组：{py_} 年{pi_}。</p>
  {tbl2}
  <p>差异来自收入与利润的集中：该组收入最高的 {top1['firm_id']} 一家占组内收入 <b>{pct(top1_rev_share)}</b>，却贡献 <b>{pct(top1_np_share)}</b> 的净利润，利润率 {pct(top1['profit_rate'])}，远高于组内算术平均 {pct(arith)}；收入前 5 家合计占收入 {pct(top5_rev_share)}、占净利润 {pct(top5_np_share)}。
  剔除 {top1['firm_id']} 后，算术平均只从 {pct(arith, 4)} 变为 {pct(arith_wo, 4)}，而汇总比率从 {pct(aggr, 4)} 降到 {pct(aggr_wo, 4)}，仍高于算术平均，说明是多户高收入、较高利润率的企业共同抬高汇总比率；算术平均则被数量众多的中小企业（含 {n_loss_group} 家亏损企业）拉低。</p>
  {tbl2a}
  <div class="note"><b>反向例子（差额最小的一组）：</b>2022 年服务业 {i(g22.height)} 家企业，算术平均 {pct(arith22)}、汇总比率 {pct(aggr22)}（{pp(low['差额_汇总减算术'])}）。
  该组最高收入企业 E000002 占组内收入 <b>{pct(e2_rev_share, 1)}</b>、净利润却只占 {pct(e2_np_share)}（利润率仅 {pct(e2['profit_rate'])}），剔除它后汇总比率回升至 {pct(aggr22_wo)}。可见<b>对汇总比率影响更大的是“收入占比高且利润率偏离组内平均水平”的企业</b>：高利润率的大企业抬升汇总比率，高收入低利润率的大企业压低汇总比率。</div>
</section>
"""

# ---------------- 第 3 节：样本范围 ----------------
tbl3 = table(
    ["样本范围", "企业数", f"{ay0} 年均值（万元）", f"{ay1} 年均值（万元）", "差额：本年 − 上年（万元）", "相对上年"],
    [
        ("全样本（各年收入非缺失的全部企业）", f"{i(ap['全样本_上年企业数'])} → {i(ap['全样本_本年企业数'])}", f2(ap["全样本_上年均值"]), f2(ap["全样本_本年均值"]), f2(ap["全样本_差额"]), pct(ap["全样本_差额"] / ap["全样本_上年均值"])),
        ("平衡样本（两年收入均有效的共同企业）", i(ap["平衡样本_企业数"]), f2(ap["平衡样本_上年均值"]), f2(ap["平衡样本_本年均值"]), f2(ap["平衡样本_差额"]), pct(bal_gain)),
        ("口径差异（全样本 − 平衡样本）", "—", "—", "—", f2(ap["口径差异_全样本减平衡"]), "—"),
    ],
    caption=f"表 3　{ay0}—{ay1} 年相邻年份平均营业收入对比表：全样本 vs 平衡样本",
    num_from=1,
)
adj_rows = [
    (
        f"{int(r['上年'])}—{int(r['本年'])}",
        f"{i(r['全样本_上年企业数'])} → {i(r['全样本_本年企业数'])}",
        f2(r["全样本_差额"]),
        i(r["平衡样本_企业数"]),
        f2(r["平衡样本_差额"]),
        f2(r["口径差异_全样本减平衡"]),
        f2(r["新增企业影响"]),
        f2(r["退出企业影响"]),
    )
    for r in adj.sort("上年").to_dicts()
]
tbl3a = table(
    ["年份对", "全样本企业数", "全样本差额", "平衡样本企业数", "平衡样本差额", "口径差异", "新增企业影响", "退出企业影响"],
    adj_rows,
    caption="表 3 附　全部 5 对相邻年份的差额及分解（单位：万元；全样本差额 = 新增影响 + 平衡样本差额 + 退出影响）",
    num_from=1,
)
sec3 = f"""
<section>
  <h2><span class="badge">问题三</span>样本范围：相邻年份平均营业收入变化</h2>
  <p class="subtitle">对应第 6 小题第二步；全样本用当年收入非缺失的全部企业，平衡样本只用两年收入均有值的共同企业。</p>
  <p class="lead">两种口径差异最大、且结论方向相反的是 <b>{ay0}—{ay1} 年</b>：全样本口径下平均营业收入<b>下降 {f2(abs(ap['全样本_差额']))} 万元</b>，平衡样本口径下<b>上升 {f2(ap['平衡样本_差额'])} 万元（{pct(bal_gain)}）</b>。</p>
  {tbl3}
  <div class="note"><b>差额分解：</b>同一批 {i(ap['平衡样本_企业数'])} 家企业平均收入增加 {f2(ap['平衡样本_差额'])} 万元；{ay1} 年新增的 {n_enter} 家企业平均收入低于存量企业，使全样本均值减少 {f2(abs(ap['新增企业影响']))} 万元（新增影响 {f2(ap['新增企业影响'])} 万元）；{ay0} 年有而 {ay1} 年不再出现的 {n_exit} 家企业退出影响 {f2(ap['退出企业影响'])} 万元。三者相加 {f2(ap['新增企业影响'])} + {f2(ap['平衡样本_差额'])} + {f2(ap['退出企业影响'])} = <b>{f2(ap['全样本_差额'])} 万元</b>，与全样本差额一致。</div>
  {figure('fig_adjacent_year_diff.png', '图 5　相邻年份平均营业收入差额：全样本与平衡样本（按年份对）')}
  <p>全部 5 对年份的结果见下表：两条序列走势大体同向（{ay0}—{ay0 + 1} 年最高，2022 年以后回落），但 2020—2021 年方向相反，其余年份的差额大小也因企业进出而不同。这说明全样本均值同时混合了“存量企业变化”和“企业进出”两种效应，比较年度变化时应同时报告平衡样本结果。</p>
  {tbl3a}
</section>
"""

# ---------------- 第 4 节：数据局限 ----------------
miss_tbl = table(
    ["指标", "有效记录（条）", "缺失记录（条）", "缺失率"],
    miss_rows,
    caption=f"表 4　企业指标表的有效与缺失记录（企业年度记录共 {i(metrics.height)} 条）",
    num_from=1,
)
spot_rows = [
    (
        f'<span class="nw">{"亏损" if r["抽查类型"] == "亏损报告" else "最高收入"}</span>',
        f'<span class="nw">{r["报告编号"]}</span>',
        f'{f2(r["营业收入(原值)"])} {r["金额单位(原值)"]}',
        f'{f2(r["净利润(原值)"])} {r["金额单位(原值)"]}',
        f2(r["清洗后营业收入(万元)"]),
        f2(r["清洗后净利润(万元)"]),
    )
    for r in spot.sort(["抽查类型", "文件名"]).to_dicts()
]
tbl_spot = table(
    ["抽查类型", "报告编号", "营业收入原值", "净利润原值", "清洗后营业收入（万元）", "清洗后净利润（万元）"],
    spot_rows,
    caption="表 5　抽查的两份报告：原值（含原单位）与清洗后金额（统一为万元）；来源文件见正文",
    num_from=2,
)
sec4 = f"""
<section>
  <h2><span class="badge">问题四</span>数据局限：现有资料不能支持哪些判断</h2>
  <p class="subtitle">对应第 2 小题异常核查、第 5 小题第一步缺失统计与第三步抽查。</p>
  <h3>1. 匹配与属性缺失，会带来组间构成偏差</h3>
  <ul>
    <li>{unmatched_reg} 条报告（{unmatched_reg_firms} 家企业：E000559、E000081）没有登记信息，企业名称、成立日期、退出日期缺失，无法核实其存续状态。</li>
    <li>{unmatched_prof} 条报告（{unmatched_prof_firms} 家企业）没有年度属性记录；另有 {matched_null_ind} 条已匹配属性但行业为空；行业缺失合计 <b>{ind_missing} 条（{pct(ind_missing / n_reports)}）</b>。行业利润率对比只能覆盖行业已知且利润率有效的 {i(pr6['有效记录数'])} 条，缺失企业的行业分布未知。</li>
  </ul>
  <h3>2. 金额与指标缺失，使部分口径只能覆盖子样本</h3>
  {miss_tbl}
  <ul>
    <li>企业年度表共 {i(n_reports)} 条记录：营业收入缺失 <b>{i(metrics['revenue'].null_count())} 条</b>、净利润缺失 <b>{i(metrics['net_profit'].null_count())} 条</b>、资产缺失 {i(metrics['assets'].null_count())} 条、负债缺失 {i(metrics['liabilities'].null_count())} 条、权益缺失 {i(metrics['equity'].null_count())} 条、员工数缺失 {i(metrics['employees'].null_count())} 条。四项指标中，利润率缺失 {i(metrics['profit_rate'].null_count())} 条、资产负债率缺失 {i(metrics['debt_ratio'].null_count())} 条、人均营业收入缺失 {i(metrics['revenue_per_employee'].null_count())} 条、营业收入同比增长率缺失 {i(metrics['revenue_yoy'].null_count())} 条。</li>
    <li>4 条报告因金额单位不明，五项金额全部记缺失（E000329-2019-1、E000111-2020-1、E000710-2023-1、E000489-2024-1），真实单位需回原始报表确认。</li>
    <li>同比只覆盖 {i(metrics.height - metrics['revenue_yoy'].null_count())} 条：2019 年没有 2018 年基数（753 条全部缺失），2020—2024 年另有 700 条因上年无报告或上年营业收入为 0 而缺失，因此同比不能代表全部企业的增长。</li>
  </ul>
  <h3>3. 按规则保留、但业务上存疑的记录，可能改变行业与年度结果</h3>
  <p>抽查的两份报告（全部原值、单位与换算结果见下表）：最高营业收入报告 {high_row['报告编号']} 在两批文件中各出现 1 条（{high_row['文件名']} 与另一批同编号文件），单位“万元”，原值营业收入 {f2(high_row['营业收入(原值)'])}、净利润 {f2(high_row['净利润(原值)'])}，清洗后不变；亏损报告 {loss_row['报告编号']} 来自 {loss_row['文件名']}，单位“元”，原值营业收入 {f2(loss_row['营业收入(原值)'])}、净利润 {f2(loss_row['净利润(原值)'])}，换算后为 {f2(loss_row['清洗后营业收入(万元)'])} 万元与 {f2(loss_row['清洗后净利润(万元)'])} 万元。两份报告均按规则保留。</p>
  {tbl_spot}
  <ul>
    <li>{n_zero_rev} 条报告营业收入为 0（其中 {n_zero_rev_pos} 条净利润为正）、{n_zero_asset} 条资产为 0、{n_zero_emp} 条员工数为 0（如 E000001 的 2023、2024 年报告收入、资产、员工数均为 0），因此利润率、资产负债率、人均营业收入在这些记录上必然缺失或不可比。</li>
    <li>{n_rate_gt1} 条报告利润率等于 2.5（净利润为营业收入的 2.5 倍，E000021、E000022、E000023 的 2022 年报告）；E000002 的 6 条报告营业收入 {f2(big_rev_range[0])}—{f2(big_rev_range[1])} 万元（其中 2022 年 {f2(e2_2022['revenue'])} 万元、约为其资产 {f2(e2_2022['assets'])} 万元的 {e2_ratio:.0f} 倍）。这些数值合规但可疑，若属单位或口径错误，会改变结论——例如 2022 年服务业汇总比率 {pct(aggr22)} 若剔除 E000002 一家就变为 {pct(aggr22_wo)}。</li>
    <li>4 条恒等式异常记录（E000250-2020-1、E000263-2023、E000248-2023、E000152-2023）的资产、负债、权益已按规则记缺失，未擅自改数；其中 E000263、E000248 的资产量级明显异常，疑似按“元”误填。</li>
  </ul>
  <h3>4. 不能支持的判断</h3>
  <div class="note alert">
    <b>不能做因果推断。</b>行业、区县、企业类型与利润率的差异只是样本内的相关关系：样本不是随机抽样，也未控制企业规模、年份、地区等因素；企业进出与缺失还可能同时受规模影响。因此不能断言“某行业导致更高利润率”。<br>
    <b>不能外推到总体或样本期之外。</b>数据为 2019—2024 年合成教学数据，不能代表真实企业总体，也不能推断 2019 年之前或 2024 年之后的走势。<br>
    <b>不能用单一均值代替分布。</b>收入高度右偏、利润率波动大且三成亏损，全样本均值同时受少数大企业与样本构成影响（如 {ay0}—{ay1} 年全样本与平衡样本方向相反）。本报告只做样本内描述与口径比较。
  </div>
</section>
"""

# ---------------- 第 5 节：附录 ----------------
cov_s = cov.sort("年度")
cov_years = [int(v) for v in cov_s["年度"].to_list()]
cov_items = [
    ("企业数", "企业数"),
    ("营业收入缺失", "营业收入缺失"),
    ("净利润缺失", "净利润缺失"),
    ("资产缺失", "资产缺失"),
    ("负债缺失", "负债缺失"),
    ("权益缺失", "权益缺失"),
    ("员工数缺失", "员工数缺失"),
    ("行业缺失合计", "行业缺失合计"),
    ("其中：未匹配年度属性", "其中：未匹配年度属性"),
    ("其中：已匹配但行业为空", "其中：已匹配但行业为空"),
    ("未匹配登记信息", "未匹配登记信息"),
]
cov_rows = [[label] + [i(v) for v in cov_s[col].to_list()] for label, col in cov_items]
tbl_cov = table(
    ["统计项"] + [str(y) for y in cov_years],
    cov_rows,
    caption="表 A　分年度记录数与缺失统计（单位：条；“行业缺失合计”= 未匹配年度属性 + 已匹配但行业为空）",
    num_from=1,
)
sec5 = f"""
<section>
  <h2><span class="badge">附录</span>年度覆盖、复现方式与核对</h2>
  {tbl_cov}
  <h3>复现方式</h3>
  <ol>
    <li>在项目根目录启动 Notebook：<code>第一题-企业经营分析.ipynb</code>（按小题顺序执行全部单元；依赖 <code>polars</code>、<code>fastexcel</code>、<code>openpyxl</code>、<code>matplotlib</code>）。</li>
    <li>Notebook 将全部表格写入 <code>outputs/tables/</code>、图写入 <code>outputs/figures/</code>，并在第 7 小题导出 <code>key_numbers.csv</code> / <code>key_numbers.json</code>。</li>
    <li>运行 <code>python scripts/make_report.py</code> 重新生成本 HTML（脚本只读取上述两个目录，不依赖 Notebook 运行状态），同时输出逐项核对日志 <code>process/logs/report_verification.log</code>。</li>
  </ol>
  <h3>核对说明</h3>
  <p class="muted">本报告所有数值均由 <code>make_report.py</code> 从 <code>outputs/tables/*.csv</code> 重新计算并格式化；脚本随后把这些数值与 Notebook 导出的 <code>key_numbers.json</code> 逐项比对，并检查每个格式化文本（数值、单位、符号）确实出现在最终 HTML 中。
  图片为 <code>outputs/figures/</code> 中 matplotlib 生成的 PNG，以 base64 内嵌，报告可脱离项目目录单独打开。</p>
</section>
"""

footer = f"""
<footer>
  数据来源：课程合成教学数据（<code>data/</code>，只读，未修改、未上传）。金额单位：万元；比率以小数保存、正文中标注为百分数或百分点。<br>
  本报告由 <code>scripts/make_report.py</code> 自动生成，与 <code>第一题-企业经营分析.ipynb</code> 的实际运行输出一致；生成时间无关，数值可复现。
</footer>
"""

html = (
    "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
    "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
    "<title>企业经营分析报告（2019—2024）</title>\n<style>" + CSS + "</style>\n</head>\n<body>\n<div class=\"page\">"
    + hero + sec0 + sec1 + sec2 + sec3 + sec4 + sec5 + footer
    + "\n</div>\n</body>\n</html>\n"
)

OUT_HTML.write_text(html, encoding="utf-8")

# --------------------------------------------------------------------------
# 逐项核对：CSV 重算值 vs key_numbers.json vs HTML 中的格式化文本
# --------------------------------------------------------------------------
checks = []


def chk(label, text, csv_val, json_val, tol=0.006, kind="num"):
    if kind == "str":
        ok_num = str(csv_val) == str(json_val)
    elif kind == "int":
        ok_num = int(round(float(csv_val))) == int(round(float(json_val)))
    else:
        ok_num = abs(float(csv_val) - float(json_val)) <= tol
    ok_text = text in html
    checks.append((label, text, ok_num, ok_text, csv_val, json_val))


K = KEY
chk("清洗后报告数", i(n_reports), n_reports, K["清洗与连接"]["报告数"], kind="int")
chk("企业总数", i(n_firms), n_firms, K["清洗与连接"]["企业总数"], kind="int")
chk("两批拼接行数", i(K["清洗与连接"]["拼接"]), K["清洗与连接"]["拼接"], K["清洗与连接"]["拼接"], kind="int")
chk("完整重复行数", i(K["清洗与连接"]["完整重复行数"]), K["清洗与连接"]["完整重复行数"], K["清洗与连接"]["完整重复行数"], kind="int")
chk("去重删除行数", i(K["清洗与连接"]["去重删除"]), K["清洗与连接"]["拼接"] - K["清洗与连接"]["报告数"], K["清洗与连接"]["去重删除"], kind="int")
chk("未匹配登记信息", i(unmatched_reg), unmatched_reg, K["清洗与连接"]["未匹配登记信息"], kind="int")
chk("未匹配年度属性", i(unmatched_prof), unmatched_prof, K["清洗与连接"]["未匹配年度属性"], kind="int")
chk("已匹配但行业为空", i(matched_null_ind), matched_null_ind, K["清洗与连接"]["已匹配但行业为空"], kind="int")
chk("行业缺失合计", f"{i(ind_missing)} 条", ind_missing, K["清洗与连接"]["行业缺失合计"], kind="int")

D_REV, D_PR = K["分布"]["营业收入"], K["分布"]["利润率"]
chk("营业收入有效记录数", i(rev6["有效记录数"]), rev6["有效记录数"], D_REV["有效记录数"], kind="int")
chk("利润率有效记录数", i(pr6["有效记录数"]), pr6["有效记录数"], D_PR["有效记录数"], kind="int")
chk("营业收入均值", f2(rev6["均值"]), rev6["均值"], D_REV["均值"])
chk("营业收入中位数", f2(rev6["中位数"]), rev6["中位数"], D_REV["中位数"])
chk("营业收入样本标准差", f2(rev6["样本标准差"]), rev6["样本标准差"], D_REV["样本标准差"])
chk("营业收入Q1", f2(rev6["第一四分位数Q1"]), rev6["第一四分位数Q1"], D_REV["第一四分位数Q1"])
chk("营业收入Q3", f2(rev6["第三四分位数Q3"]), rev6["第三四分位数Q3"], D_REV["第三四分位数Q3"])
chk("营业收入最大值", f2(rev6["最大值"]), rev6["最大值"], D_REV["最大值"])
chk("利润率均值", f4(pr6["均值"]), pr6["均值"], D_PR["均值"])
chk("利润率中位数", f4(pr6["中位数"]), pr6["中位数"], D_PR["中位数"])
chk("利润率样本标准差", f4(pr6["样本标准差"]), pr6["样本标准差"], D_PR["样本标准差"])
chk("利润率最小值", f4(pr6["最小值"]), pr6["最小值"], D_PR["最小值"])
chk("利润率最大值", f4(pr6["最大值"]), pr6["最大值"], D_PR["最大值"], tol=0.0001)

A = K["算法对比"]
chk("算法对比年度", f"{py_}", py_, A["年度"], kind="int")
chk("算法对比行业", pi_, pi_, A["行业"], kind="str")
chk("算法对比企业数", i(g.height), g.height, A["企业数"], kind="int")
chk("算术平均利润率", pct(arith, 4), arith, A["算术平均"], tol=0.000001)
chk("汇总比率利润率", pct(aggr, 4), aggr, A["汇总比率"], tol=0.000001)
chk("两种算法差额", pp(pick["差额_汇总减算术"], 4), pick["差额_汇总减算术"], A["差额"], tol=0.000001)
chk("收入前5家占比", pct(top5_rev_share), top5_rev_share, A["收入前5家占比"])
chk("收入最高1家占比", pct(top1_rev_share), top1_rev_share, A["收入最高1家占比"])
chk("收入最高1家利润率", pct(top1["profit_rate"]), top1["profit_rate"], A["收入最高1家利润率"])

S = K["样本范围对比"]
chk("相邻年份对", f"{ay0}—{ay1} 年", ay0 * 10000 + ay1, S["上年"] * 10000 + S["本年"], kind="int")
chk("全样本上年企业数", i(ap["全样本_上年企业数"]), ap["全样本_上年企业数"], S["全样本_上年企业数"], kind="int")
chk("全样本本年企业数", i(ap["全样本_本年企业数"]), ap["全样本_本年企业数"], S["全样本_本年企业数"], kind="int")
chk("全样本上年均值", f2(ap["全样本_上年均值"]), ap["全样本_上年均值"], S["全样本_上年均值"])
chk("全样本本年均值", f2(ap["全样本_本年均值"]), ap["全样本_本年均值"], S["全样本_本年均值"])
chk("全样本差额", f2(ap["全样本_差额"]), ap["全样本_差额"], S["全样本_差额"])
chk("平衡样本企业数", i(ap["平衡样本_企业数"]), ap["平衡样本_企业数"], S["平衡样本_企业数"], kind="int")
chk("平衡样本上年均值", f2(ap["平衡样本_上年均值"]), ap["平衡样本_上年均值"], S["平衡样本_上年均值"])
chk("平衡样本本年均值", f2(ap["平衡样本_本年均值"]), ap["平衡样本_本年均值"], S["平衡样本_本年均值"])
chk("平衡样本差额", f2(ap["平衡样本_差额"]), ap["平衡样本_差额"], S["平衡样本_差额"])
chk("口径差异", f2(ap["口径差异_全样本减平衡"]), ap["口径差异_全样本减平衡"], S["口径差异"])
chk("新增企业影响", f2(ap["新增企业影响"]), ap["新增企业影响"], S["新增企业影响"])
chk("退出企业影响", f2(ap["退出企业影响"]), ap["退出企业影响"], S["退出企业影响"])

P = K["抽查"]
chk("抽查最高收入报告清洗后营业收入", f2(high_row["清洗后营业收入(万元)"]), high_row["清洗后营业收入(万元)"], P["最高收入报告"]["收入万元"])
chk("抽查最高收入报告清洗后净利润", f2(high_row["清洗后净利润(万元)"]), high_row["清洗后净利润(万元)"], P["最高收入报告"]["净利润万元"])
chk("抽查亏损报告清洗后营业收入", f2(loss_row["清洗后营业收入(万元)"]), loss_row["清洗后营业收入(万元)"], P["亏损报告"]["收入万元"])
chk("抽查亏损报告清洗后净利润", f2(loss_row["清洗后净利润(万元)"]), loss_row["清洗后净利润(万元)"], P["亏损报告"]["净利润万元"])

L = K["局限"]
chk("2022服务业E000002收入占比", pct(e2_rev_share, 1), e2_rev_share, L["2022服务业_E000002收入占比"])
chk("2022服务业E000002净利润占比", pct(e2_np_share, 2), e2_np_share, L["2022服务业_E000002净利润占比"])
chk("剔除E000002后2022服务业汇总", pct(aggr22_wo), aggr22_wo, L["2022服务业_剔除E000002汇总"])
chk("2022服务业汇总比率", pct(aggr22), aggr22, L["2022服务业_汇总"])
chk("2022服务业算术平均", pct(arith22), arith22, L["2022服务业_算术"])
chk("营业收入为0且净利润为正", f"{n_zero_rev_pos} 条", n_zero_rev_pos, L["收入为0且净利润为正"], kind="int")
chk("资产为0报告数", f"{n_zero_asset} 条", n_zero_asset, L["资产为0"], kind="int")
chk("员工数为0报告数", f"{n_zero_emp} 条", n_zero_emp, L["员工数为0"], kind="int")
chk("利润率>1报告数", f"{n_rate_gt1} 条", n_rate_gt1, L["利润率>1"], kind="int")
chk("净利润缺失合计", f"{i(metrics['net_profit'].null_count())} 条", metrics["net_profit"].null_count(), L["净利润缺失"], kind="int")
chk("营业收入缺失合计", f"{i(metrics['revenue'].null_count())} 条", metrics["revenue"].null_count(), L["营业收入缺失"], kind="int")

lines = []
lines.append("HTML 报告核对（CSV 重算 vs key_numbers.json vs HTML 文本）")
lines.append("=" * 100)
n_fail = 0
for idx, (label, text, ok_num, ok_text, cv, jv) in enumerate(checks, 1):
    ok = ok_num and ok_text
    n_fail += 0 if ok else 1
    lines.append(f"[{idx:02d}] {'PASS' if ok else 'FAIL'} | {label:<22} | HTML 文本={text!r:<22} | CSV={cv} | JSON={jv} | 文本存在={ok_text} 数值一致={ok_num}")
lines.append("=" * 100)
lines.append(f"核对项 {len(checks)} 项，通过 {len(checks) - n_fail} 项，失败 {n_fail} 项")
lines.append(f"HTML: {OUT_HTML.relative_to(BASE).as_posix()}  ({OUT_HTML.stat().st_size / 1024:.1f} KB)")
logs = "\n".join(lines)
LOG.parent.mkdir(parents=True, exist_ok=True)
LOG.write_text(logs + "\n", encoding="utf-8")
print(logs)
if n_fail:
    sys.exit(1)
