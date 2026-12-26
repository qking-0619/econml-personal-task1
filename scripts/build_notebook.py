# -*- coding: utf-8 -*-
"""由题面备份重建 Notebook：填入各小题代码与文字作答，不写入任何运行输出。

用法：python scripts/build_notebook.py
输入：process/archive/题面原件备份.ipynb
输出：第一题-企业经营分析.ipynb（未执行版本，随后用 nbconvert --execute 从头运行）
"""
from pathlib import Path
import nbformat as nbf

BASE = Path(__file__).resolve().parents[1]
SRC = BASE / "process" / "archive" / "题面原件备份.ipynb"
DST = BASE / "第一题-企业经营分析.ipynb"

orig = nbf.read(SRC, as_version=4)
O = orig.cells


def md(text):
    return nbf.v4.new_markdown_cell(text.strip("\n"))


def code(text):
    return nbf.v4.new_code_cell(text.strip("\n"))


# =====================================================================
# 代码单元
# =====================================================================

SETUP = r'''
from pathlib import Path
import json
import subprocess
import sys
import unicodedata

import numpy as np
import polars as pl
import matplotlib.pyplot as plt

col = pl.col
DATA = Path("data")
OUTPUT = Path("outputs")
OUTPUT.mkdir(exist_ok=True)
assert DATA.is_dir(), "请从本 Notebook 所在目录启动"
AMOUNTS = ["revenue", "net_profit", "assets", "liabilities", "equity"]
BLANK_TEXT = ["", "--", "na", "n/a", "null"]
pl.Config.set_tbl_rows(14)
pl.Config.set_tbl_cols(20)

# 结果目录：表格与图分开存放，HTML 报告脚本只读取这两个目录
TABLES = OUTPUT / "tables"
FIGS = OUTPUT / "figures"
TABLES.mkdir(exist_ok=True)
FIGS.mkdir(exist_ok=True)

# matplotlib 中文字体与统一绘图风格（浅色主题）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans SC", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 110
plt.rcParams["savefig.dpi"] = 160
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.3

print("数据目录存在:", DATA.is_dir(), "| 输出目录:", OUTPUT.as_posix())
'''

HELPERS = r'''
# ===== 第 2—3 小题共用的文本、数值解析与重复检查函数 =====

def normalize_text(df, cols):
    """全角字符转半角（NFKC）并去掉首尾空白；原本为空的单元保持缺失。"""
    exprs = []
    for c in cols:
        exprs.append(
            pl.when(pl.col(c).is_null())
            .then(pl.lit(None, dtype=pl.String))
            .otherwise(
                pl.col(c).map_elements(
                    lambda v: None if v is None else unicodedata.normalize("NFKC", v).strip(),
                    return_dtype=pl.String,
                )
            )
            .alias(c)
        )
    return df.with_columns(exprs)


def blank_to_null(df, cols, blanks=BLANK_TEXT):
    """空白文本及 --、NA、N/A、null（不区分大小写）一律按缺失处理。"""
    return df.with_columns([
        pl.when(pl.col(c).str.to_lowercase().is_in(blanks))
        .then(pl.lit(None, dtype=pl.String))
        .otherwise(pl.col(c))
        .alias(c)
        for c in cols
    ])


def count_changed(before, after, cols):
    """统计规范化前后取值发生变化的单元格数。"""
    changed = 0
    for c in cols:
        changed += int((before[c].fill_null("") != after[c].fill_null("")).sum())
    return changed


def number_expr(name):
    """去 ¥ / ￥ 与千分位逗号，括号负数 (123) -> -123，再转 Float64；无法转换记为缺失。"""
    s = (
        pl.col(name).str.strip_chars()
        .str.replace_all("¥", "").str.replace_all("￥", "")
        .str.replace_all(",", "")
    )
    neg = s.str.starts_with("(") & s.str.ends_with(")")
    body = s.str.replace(r"^\((.*)\)$", "${1}")
    return pl.when(neg).then(-body.cast(pl.Float64, strict=False)).otherwise(body.cast(pl.Float64, strict=False))


def convert_numbers(df, cols):
    """返回 (数值化后的表, 非空但无法转换的原值清单)。"""
    out = df.with_columns([number_expr(c).alias(c) for c in cols])
    fails = []
    for c in cols:
        bad = df.filter(pl.col(c).is_not_null() & out[c].is_null())
        if bad.height:
            fails.append(bad.select([pl.lit(c).alias("字段"), pl.col(c).alias("原值")]))
    fail_df = pl.concat(fails) if fails else pl.DataFrame(schema={"字段": pl.String, "原值": pl.String})
    return out, fail_df


def duplicate_info(df):
    """完整行重复：返回 (涉及行数, 重复组数, 含重复次数的去重后明细)。"""
    g = (
        df.group_by(df.columns).len()
        .filter(pl.col("len") > 1)
        .with_columns(pl.col("len").alias("重复次数"))
        .drop("len")
    )
    rows = int(g["重复次数"].sum()) if g.height else 0
    return rows, g.height, g
'''

REGISTRY = r'''
# ---------- 1. 读入诊断（按文本读入，不做类型推断） ----------
reg_raw = pl.read_csv(DATA / "enterprise_registry.csv", infer_schema_length=0, encoding="utf8")
print("行数, 列数:", reg_raw.shape)
print("按文本读入的字段类型:", reg_raw.schema)
display(reg_raw.head(10))
print("各列空值数:", {c: reg_raw[c].null_count() for c in reg_raw.columns})
print("各列空白文本数:", {c: reg_raw.filter(pl.col(c).is_null() | (pl.col(c).str.strip_chars() == "")).height for c in reg_raw.columns})

# ---------- 2. 整理文本 ----------
REG_TEXT = ["firm_id", "firm_name", "established_date", "exit_date", "published_date"]
REG_DATE = ["established_date", "exit_date", "published_date"]
reg_norm = normalize_text(reg_raw, REG_TEXT)
print("\n全角/首尾空白规范化改动单元格数:", count_changed(reg_raw, reg_norm, REG_TEXT))
reg_txt = blank_to_null(reg_norm, REG_TEXT)
print("按缺失处理的特殊文本数:", {c: int((reg_norm[c].is_not_null() & reg_txt[c].is_null()).sum()) for c in REG_TEXT})

# ---------- 3. 转换类型：三个日期列转为 Date ----------
reg = reg_txt.with_columns([pl.col(c).str.to_date("%Y-%m-%d", strict=False).alias(c) for c in REG_DATE])
for c in REG_DATE:
    bad = reg_txt.filter(reg_txt[c].is_not_null() & reg[c].is_null())
    print(f"{c}: 非空但无法转为日期的记录 {bad.height} 条", bad[c].head(5).to_list() if bad.height else "")
print("转换后字段类型:", reg.schema)
print("退出日期为空（暂未记录退出）:", reg["exit_date"].null_count(), "条；已记录退出日期:", reg["exit_date"].is_not_null().sum(), "条")

# ---------- 4. 业务规则：公布日期早于成立日期 -> 公布日期记缺失 ----------
pub_before = (
    pl.col("published_date").is_not_null()
    & pl.col("established_date").is_not_null()
    & (pl.col("published_date") < pl.col("established_date"))
)
print("\n公布日期早于成立日期的记录数:", reg.filter(pub_before).height)
display(reg.filter(pub_before).head(10))
reg = reg.with_columns(
    pl.when(pub_before).then(pl.lit(None, dtype=pl.Date)).otherwise(pl.col("published_date")).alias("published_date")
)

# ---------- 5. 展示完整重复并去重 ----------
dup_rows, dup_groups, dup_detail = duplicate_info(reg)
print(f"\n完整重复记录：涉及 {dup_rows} 行、{dup_groups} 组")
display(dup_detail.head(10))
reg = reg.unique(subset=reg.columns, keep="first", maintain_order=True)

# ---------- 6. 检查 firm_id 非空且唯一 ----------
key_null = reg.filter(pl.col("firm_id").is_null() | (pl.col("firm_id") == "")).height
key_dup = int(reg["firm_id"].is_duplicated().sum())
print("firm_id 为空:", key_null, "条；firm_id 重复（含首条）:", key_dup, "条")
if key_null or key_dup:
    display(reg.filter(pl.col("firm_id").is_null() | pl.col("firm_id").is_duplicated()))
assert key_null == 0 and key_dup == 0, "firm_id 不满足非空且唯一，停止关联并核查"
print("firm_id 非空且唯一：通过")
print("清洗后记录数:", reg.height)
display(reg.head(10))
reg.write_csv(TABLES / "registry_clean.csv")
print("已保存:", TABLES / "registry_clean.csv")
'''

PROFILE = r'''
# ---------- 1. 读入诊断 ----------
prof_raw = pl.read_excel(DATA / "enterprise_profile.xlsx", sheet_name="data", infer_schema_length=0)
print("行数, 列数:", prof_raw.shape)
print("按文本读入的字段类型:", prof_raw.schema)
display(prof_raw.head(10))
print("各列空值数:", {c: prof_raw[c].null_count() for c in prof_raw.columns})
print("各列空白文本数:", {c: prof_raw.filter(pl.col(c).is_null() | (pl.col(c).str.strip_chars() == "")).height for c in prof_raw.columns})

# ---------- 2. 整理文本 ----------
PROF_TEXT = ["firm_id", "report_year", "industry", "district", "enterprise_type"]
prof_norm = normalize_text(prof_raw, PROF_TEXT)
print("\n全角/首尾空白规范化改动单元格数:", count_changed(prof_raw, prof_norm, PROF_TEXT))
prof_txt = blank_to_null(prof_norm, PROF_TEXT)
print("按缺失处理的特殊文本数:", {c: int((prof_norm[c].is_not_null() & prof_txt[c].is_null()).sum()) for c in PROF_TEXT})

# ---------- 3. 转换类型：report_year -> Int16 ----------
prof = prof_txt.with_columns(pl.col("report_year").cast(pl.Int16, strict=False))
bad_y = prof_txt.filter(prof_txt["report_year"].is_not_null() & prof["report_year"].is_null())
print("report_year 非空但无法转为整数的记录数:", bad_y.height, bad_y["report_year"].head(5).to_list() if bad_y.height else "")
print("report_year 取值范围:", prof["report_year"].min(), "—", prof["report_year"].max())
print("转换后字段类型:", prof.schema)
print("行业/区县/企业类型缺失数:", {c: prof[c].null_count() for c in ["industry", "district", "enterprise_type"]})

# ---------- 4. 展示完整重复并去重 ----------
dup_rows, dup_groups, dup_detail = duplicate_info(prof)
print(f"\n完整重复记录：涉及 {dup_rows} 行、{dup_groups} 组")
display(dup_detail.head(10))
prof = prof.unique(subset=prof.columns, keep="first", maintain_order=True)

# ---------- 5. 检查 (firm_id, report_year) 非空且唯一 ----------
key_null = prof.filter(pl.col("firm_id").is_null() | pl.col("report_year").is_null()).height
key_dup = int(prof.select(["firm_id", "report_year"]).is_duplicated().sum())
print("(firm_id, report_year) 键为空:", key_null, "条；同键重复（含首条）:", key_dup, "条")
if key_null or key_dup:
    display(prof.filter(pl.col("firm_id").is_null() | pl.col("report_year").is_null() | prof.select(["firm_id", "report_year"]).is_duplicated()))
assert key_null == 0 and key_dup == 0, "企业年度键不满足非空且唯一，停止关联并核查"
print("业务键 (firm_id, report_year) 非空且唯一：通过")
print("清洗后记录数:", prof.height, "；企业数:", prof["firm_id"].n_unique())
display(prof.head(10))
prof.write_csv(TABLES / "profile_clean.csv")
print("已保存:", TABLES / "profile_clean.csv")
'''

FINANCE = r'''
FIN_TEXT = ["firm_id", "report_id", "report_year", "amount_unit"] + AMOUNTS + ["employees"]
NUM_COLS = AMOUNTS + ["employees"]


def clean_financial(raw, label):
    """按“读入诊断 -> 整理文本 -> 转换类型 -> 检查重复与键”清洗一批财务报告（保留全部业务行）。"""
    print(f"================ {label} ================")

    # 1) 读入诊断
    print("[读入诊断] 行数, 列数:", raw.shape)
    print("[读入诊断] 按文本读入的字段类型:", raw.schema)
    display(raw.head(10))
    print("[读入诊断] 各列空值数:", {c: raw[c].null_count() for c in raw.columns})
    print("[读入诊断] 各列空白文本数:", {c: raw.filter(pl.col(c).is_null() | (pl.col(c).str.strip_chars() == "")).height for c in raw.columns})
    print("[读入诊断] amount_unit 取值分布:", raw["amount_unit"].value_counts().to_dicts())

    # 2) 整理文本
    norm = normalize_text(raw, FIN_TEXT)
    txt = blank_to_null(norm, FIN_TEXT)
    special = {c: int((norm[c].is_not_null() & txt[c].is_null()).sum()) for c in FIN_TEXT}
    print("[整理文本] 全角/首尾空白规范化改动单元格数:", count_changed(raw, norm, FIN_TEXT))
    print("[整理文本] 按缺失处理的特殊文本数:", {k: v for k, v in special.items() if v > 0})

    # 3) 转换类型
    num_df, fails = convert_numbers(txt, NUM_COLS)
    print("[转换类型] 非空但无法转换为数值的原值:")
    if fails.height:
        display(fails)
    else:
        print("  无")
    years = txt["report_year"].cast(pl.Int16, strict=False)
    bad_year = txt.filter(txt["report_year"].is_not_null() & years.is_null())
    print("[转换类型] report_year 非空但无法转为整数的记录数:", bad_year.height)
    out = num_df.with_columns(years.alias("report_year"))
    print("[转换类型] 字段类型:", out.schema)

    # 4) 金额单位统一为万元；单位缺失或无法确认 -> 五项金额全部记缺失（员工数不受影响）
    unit = pl.col("amount_unit").str.to_lowercase()
    factor = (
        pl.when(unit.is_in(["元", "圆", "yuan"])).then(pl.lit(1e-4))
        .when(unit.is_in(["万元", "万"])).then(pl.lit(1.0))
        .when(unit.is_in(["百万元", "百万"])).then(pl.lit(100.0))
        .otherwise(pl.lit(None, dtype=pl.Float64))
    )
    out = out.with_columns(factor.alias("_factor"))
    print(f"[单位统一] 单位缺失或无法确认的记录 {int(out.filter(pl.col('_factor').is_null()).height)} 条（五项金额记缺失）:")
    out = out.with_columns([(pl.col(c) * pl.col("_factor")).round(6).alias(c) for c in AMOUNTS])
    display(out.filter(pl.col("_factor").is_null()).select(["firm_id", "report_id", "report_year", "amount_unit"] + NUM_COLS))
    out = out.drop("_factor")
    print("[单位统一] 换算后五项金额单位均为万元")

    # 5) 取值约束
    flags = {
        "营业收入<0": pl.col("revenue") < 0,
        "资产<0": pl.col("assets") < 0,
        "负债<0": pl.col("liabilities") < 0,
        "员工数<0": pl.col("employees") < 0,
        "员工数非整数": pl.col("employees").is_not_null() & (pl.col("employees") % 1 != 0),
    }
    parts = [
        out.filter(mask).select(["firm_id", "report_id", "report_year", "amount_unit"] + NUM_COLS).with_columns(pl.lit(reason).alias("不符合项"))
        for reason, mask in flags.items()
    ]
    viol = pl.concat(parts, how="vertical")
    print(f"[取值约束] 不符合取值要求的记录 {viol.height} 条（分类计数："
          + "，".join(f"{r} {out.filter(m).height} 条" for r, m in flags.items()) + "）:")
    display(viol)
    bad_emp = (pl.col("employees") < 0) | (pl.col("employees").is_not_null() & (pl.col("employees") % 1 != 0))
    out = out.with_columns([
        pl.when(pl.col("revenue") < 0).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("revenue")).alias("revenue"),
        pl.when(pl.col("assets") < 0).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("assets")).alias("assets"),
        pl.when(pl.col("liabilities") < 0).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("liabilities")).alias("liabilities"),
        pl.when(bad_emp).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("employees")).alias("employees"),
    ])

    # 6) 会计恒等式：三项均有值时 |资产-负债-权益| > 0.03 万元 -> 列出并记缺失
    all3 = pl.col("assets").is_not_null() & pl.col("liabilities").is_not_null() & pl.col("equity").is_not_null()
    gap = (pl.col("assets") - pl.col("liabilities") - pl.col("equity")).round(6)
    bad_id = all3 & (gap.abs() > 0.03)
    viol_id = (
        out.filter(bad_id)
        .select(["firm_id", "report_id", "report_year", "amount_unit", "assets", "liabilities", "equity", "employees"])
        .with_columns(gap.alias("差额=资产-负债-权益"))
    )
    print(f"[会计恒等式] 三项均有值且 |差额| > 0.03 万元的记录 {viol_id.height} 条:")
    display(viol_id)
    out = out.with_columns([
        pl.when(bad_id).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("assets")).alias("assets"),
        pl.when(bad_id).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("liabilities")).alias("liabilities"),
        pl.when(bad_id).then(pl.lit(None, dtype=pl.Float64)).otherwise(pl.col("equity")).alias("equity"),
    ])

    # 7) 检查重复与键（本步保留全部业务行）
    dup_rows, dup_groups, dup_detail = duplicate_info(out)
    print(f"[重复与键] 完整重复记录：涉及 {dup_rows} 行、{dup_groups} 组（明细前 10 组）:")
    display(dup_detail.head(10))
    print("[重复与键] report_id 重复行数:", int(out["report_id"].is_duplicated().sum()), "；report_id 缺失:", out["report_id"].null_count())
    kd = out.group_by(["firm_id", "report_year"]).len().filter(pl.col("len") > 1)
    print("[重复与键] (firm_id, report_year) 同键多行组数:", kd.height)
    if kd.height:
        display(out.join(kd.drop("len"), on=["firm_id", "report_year"], how="inner").sort(["firm_id", "report_year"]))

    out = out.select(["firm_id", "report_id", "report_year", "amount_unit"] + NUM_COLS)
    print(f"[完成] {label} 清洗后记录数: {out.height}（保留全部业务行，去重留待第 3 小题）")
    display(out.head(10))
    return out


# ---------- 第一批财务报告 ----------
b1_raw = pl.read_csv(DATA / "financial_batch_1.csv", infer_schema_length=0, encoding="utf8")
f1 = clean_financial(b1_raw, "第一批财务报告 financial_batch_1.csv")
print("第一批清洗后各列缺失数:", {c: f1[c].null_count() for c in f1.columns})
f1.write_csv(TABLES / "financial_batch_1_clean.csv")
print("已保存:", TABLES / "financial_batch_1_clean.csv")
'''

BATCH2 = r'''
# ---------- 第二批财务报告（单独读取，沿用同一清洗函数） ----------
b2_raw = pl.read_excel(DATA / "financial_batch_2.xlsx", sheet_name="data", infer_schema_length=0)
f2 = clean_financial(b2_raw, "第二批财务报告 financial_batch_2.xlsx")
print("第二批清洗后各列缺失数:", {c: f2[c].null_count() for c in f2.columns})
f2.write_csv(TABLES / "financial_batch_2_clean.csv")
print("已保存:", TABLES / "financial_batch_2_clean.csv")
'''

CONCAT = r'''
# ---------- 第一步：上下拼接两批清洗后的财报并去重 ----------
fin_all = pl.concat([f1, f2], how="vertical")
print("第一批", f1.height, "行 + 第二批", f2.height, "行 = 拼接后", fin_all.height, "行")

n_dup_rows, n_dup_groups, dup_detail = duplicate_info(fin_all)
fin = fin_all.unique(subset=fin_all.columns, keep="first", maintain_order=True)
n_removed = fin_all.height - fin.height
print(f"完整重复记录：涉及 {n_dup_rows} 行（{n_dup_groups} 组），去重删除 {n_removed} 行，去重后报告数 {fin.height}")
display(dup_detail.head(10))

# 核对：同一报告编号若同时出现在两批中，清洗后各字段是否一致
s1 = f1.unique(subset=f1.columns, keep="first")
s2 = f2.unique(subset=f2.columns, keep="first")
shared = sorted(set(s1["report_id"].to_list()) & set(s2["report_id"].to_list()))
a = s1.filter(pl.col("report_id").is_in(shared)).sort("report_id")
b = s2.filter(pl.col("report_id").is_in(shared)).sort("report_id")
cmp_cols = ["firm_id", "report_year", "revenue", "net_profit", "assets", "liabilities", "equity", "employees"]
n_diff = int(sum((a[c].fill_null(float("nan")) != b[c].fill_null(float("nan"))).sum() for c in cmp_cols[2:])) if shared else 0
n_diff += int((a["firm_id"] != b["firm_id"]).sum()) + int((a["report_year"] != b["report_year"]).sum())
print(f"两批共同出现的报告编号 {len(shared)} 个；其中两批原始金额单位不同的 {int((a['amount_unit'] != b['amount_unit']).sum())} 个；"
      f"换算为万元后各字段不一致的单元格数 {n_diff}")

# ---------- 键检查 ----------
print("report_id 缺失:", fin["report_id"].null_count(), "；report_id 唯一:", fin["report_id"].n_unique() == fin.height)
assert fin["report_id"].n_unique() == fin.height
kd = fin.group_by(["firm_id", "report_year"]).len().filter(pl.col("len") > 1)
print("(firm_id, report_year) 同键多行组数:", kd.height)
if kd.height:
    display(fin.join(kd.drop("len"), on=["firm_id", "report_year"], how="inner").sort(["firm_id", "report_year"]))
    raise AssertionError("存在同键多行，须核查清洗过程，不得任取一行")
print("去掉完整重复后不存在同键多行：report_id 唯一，企业年度键唯一")
'''

JOIN_REG = r'''
# ---------- 第二步：左连接企业登记信息 ----------
reg_key = reg.select(["firm_id", "firm_name", "established_date", "exit_date"]).with_columns(pl.lit(True).alias("_hit"))
ey = fin.join(reg_key, on="firm_id", how="left", validate="m:1")
print("连接前报告数:", fin.height, "-> 连接后:", ey.height)
assert ey.height == fin.height, "连接改变了财报行数"
unmatched = ey.filter(pl.col("_hit").is_null())
print("未匹配到登记信息的报告数:", unmatched.height, "，涉及企业:", unmatched["firm_id"].n_unique())
display(unmatched.select(["firm_id", "report_id", "report_year", "revenue", "net_profit"]).head(10))
ey = ey.with_columns(pl.col("_hit").fill_null(False).alias("has_registry")).drop("_hit")
print("已匹配登记信息:", int(ey["has_registry"].sum()), "条；未匹配:", int((~ey["has_registry"]).sum()), "条；行数不变：通过")
'''

JOIN_PROF = r'''
# ---------- 第三步：左连接企业年度属性 ----------
prof_key = prof.select(["firm_id", "report_year", "industry", "district", "enterprise_type"]).with_columns(pl.lit(True).alias("_hit"))
ey2 = ey.join(prof_key, on=["firm_id", "report_year"], how="left", validate="m:1")
print("连接前:", ey.height, "-> 连接后:", ey2.height)
assert ey2.height == ey.height, "连接改变了企业年度记录数"
ey = ey2.with_columns(pl.col("_hit").fill_null(False).alias("has_profile")).drop("_hit")
assert ey.select(["firm_id", "report_year"]).n_unique() == ey.height, "连接后企业年度键不唯一"
print("企业年度键唯一：通过")
print("企业总数:", ey["firm_id"].n_unique(), "家；企业年度记录数:", ey.height, "条")
print("未匹配年度属性的记录数:", int((~ey["has_profile"]).sum()), "，涉及企业:", ey.filter(~pl.col("has_profile"))["firm_id"].n_unique(), "家")
print("已匹配属性但 industry 为空的记录数:", ey.filter(pl.col("has_profile") & pl.col("industry").is_null()).height)
print("industry 缺失合计:", ey["industry"].null_count())
display(ey.head(10))
ey.write_csv(TABLES / "enterprise_year.csv")
print("已保存企业年度表:", TABLES / "enterprise_year.csv")
'''

METRICS = r'''
# ---------- 计算四项经营指标 ----------
prev = ey.select([
    pl.col("firm_id"),
    (pl.col("report_year") + 1).cast(pl.Int16).alias("report_year"),
    pl.col("revenue").alias("_prev_revenue"),
])
m = ey.join(prev, on=["firm_id", "report_year"], how="left", validate="m:1")
m = m.with_columns([
    pl.when(pl.col("revenue") > 0).then(pl.col("net_profit") / pl.col("revenue")).otherwise(pl.lit(None, dtype=pl.Float64)).round(6).alias("profit_rate"),
    pl.when(pl.col("assets") > 0).then(pl.col("liabilities") / pl.col("assets")).otherwise(pl.lit(None, dtype=pl.Float64)).round(6).alias("debt_ratio"),
    pl.when(pl.col("employees") > 0).then(pl.col("revenue") / pl.col("employees")).otherwise(pl.lit(None, dtype=pl.Float64)).round(6).alias("revenue_per_employee"),
    pl.when(pl.col("_prev_revenue") > 0).then(pl.col("revenue") / pl.col("_prev_revenue") - 1).otherwise(pl.lit(None, dtype=pl.Float64)).round(6).alias("revenue_yoy"),
])
IND = ["profit_rate", "debt_ratio", "revenue_per_employee", "revenue_yoy"]
metrics = m.select(["firm_id", "report_year", "report_id", "industry", "firm_name", "revenue", "net_profit", "assets", "liabilities", "equity", "employees"] + IND)

print("企业年度记录数:", metrics.height)
print("各指标有效记录数：")
for c in IND:
    valid = int(metrics[c].is_not_null().sum())
    print(f"  {c}: 有效 {valid} 条，缺失 {metrics.height - valid} 条")
print("各年度 revenue_yoy 有效记录数:", metrics.group_by("report_year").agg(pl.col("revenue_yoy").is_not_null().sum().alias("有效数")).sort("report_year").to_dicts())
print("2019 年 revenue_yoy 有效记录数（无 2018 年数据，应为 0）:", metrics.filter(pl.col("report_year") == 2019)["revenue_yoy"].is_not_null().sum())
# 自主校核：同比有效条数 = 上年收入 > 0 且本年收入非空的条数
expect_yoy = m.filter((pl.col("_prev_revenue") > 0) & pl.col("revenue").is_not_null()).height
assert expect_yoy == int(metrics["revenue_yoy"].is_not_null().sum()), "同比有效条数与“上年收入>0”条件不一致"
print("同比口径校核：有效条数 ==", expect_yoy, "通过")

display(metrics.head(10))
metrics.write_csv(TABLES / "enterprise_metrics.csv")
print("已保存企业指标表:", TABLES / "enterprise_metrics.csv")
'''

COVERAGE = r'''
# ---------- 第一步：年度记录与缺失统计 ----------
years = sorted(ey["report_year"].unique().to_list())
rows = []
for y in years:
    d = ey.filter(pl.col("report_year") == y)
    rows.append({
        "年度": y,
        "企业数": d["firm_id"].n_unique(),
        "营业收入缺失": d["revenue"].null_count(),
        "净利润缺失": d["net_profit"].null_count(),
        "资产缺失": d["assets"].null_count(),
        "负债缺失": d["liabilities"].null_count(),
        "权益缺失": d["equity"].null_count(),
        "员工数缺失": d["employees"].null_count(),
        "行业缺失合计": d["industry"].null_count(),
        "其中：未匹配年度属性": d.filter(~pl.col("has_profile")).height,
        "其中：已匹配但行业为空": d.filter(pl.col("has_profile") & pl.col("industry").is_null()).height,
        "未匹配登记信息": d.filter(~pl.col("has_registry")).height,
    })
cov = pl.DataFrame(rows)
assert (cov["行业缺失合计"] == cov["其中：未匹配年度属性"] + cov["其中：已匹配但行业为空"]).all()
display(cov)
print("合计：企业年度记录", ey.height, "条，企业总数", ey["firm_id"].n_unique(), "家")
print("未匹配登记信息合计:", int((~ey["has_registry"]).sum()), "条；未匹配年度属性合计:", int((~ey["has_profile"]).sum()), "条")
print("已匹配属性但行业为空合计:", ey.filter(pl.col("has_profile") & pl.col("industry").is_null()).height, "条；行业缺失合计:", ey["industry"].null_count(), "条")
cov.write_csv(TABLES / "year_coverage_missing.csv")
print("已保存:", TABLES / "year_coverage_missing.csv")
'''

DIST = r'''
# ---------- 第二步：营业收入与利润率分布统计 ----------
def dist_table(df, value_col):
    rows = []
    samples = [(str(y), df.filter(pl.col("report_year") == y)) for y in years] + [("六年合并", df)]
    for label, d in samples:
        s = d[value_col].drop_nulls()
        rows.append({
            "样本": label,
            "有效记录数": s.len(),
            "均值": s.mean(),
            "中位数": s.median(),
            "样本标准差": s.std(ddof=1),
            "最小值": s.min(),
            "第一四分位数Q1": s.quantile(0.25, interpolation="linear"),
            "第三四分位数Q3": s.quantile(0.75, interpolation="linear"),
            "最大值": s.max(),
        })
    return pl.DataFrame(rows)


STAT_COLS = ["均值", "中位数", "样本标准差", "最小值", "第一四分位数Q1", "第三四分位数Q3", "最大值"]
rev_dist = dist_table(ey, "revenue").with_columns([pl.col(c).round(2) for c in STAT_COLS])
pr_dist = dist_table(metrics, "profit_rate").with_columns([pl.col(c).round(6) for c in STAT_COLS])

print("表 5-2A　营业收入分布统计（单位：万元；样本标准差 ddof=1，四分位数线性插值）")
display(rev_dist)
print("表 5-2B　利润率分布统计（小数，1 = 100%；样本标准差 ddof=1，四分位数线性插值）")
display(pr_dist)
rev_dist.write_csv(TABLES / "dist_stats_revenue.csv")
pr_dist.write_csv(TABLES / "dist_stats_profit_rate.csv")
print("已保存:", TABLES / "dist_stats_revenue.csv", "|", TABLES / "dist_stats_profit_rate.csv")
'''

FIGS = r'''
# ---------- 基于六年合并样本绘制直方图与箱形图 ----------
rev_all = ey["revenue"].drop_nulls().to_numpy()
rev_pos = rev_all[rev_all > 0]
pr_all = metrics["profit_rate"].drop_nulls().to_numpy()
n_rev_over = int((rev_all > 20000).sum())
n_rev_zero = int((rev_all == 0).sum())
pr_hi = pr_all[pr_all > 0.8]
print(f"六年合并：营业收入有效 {len(rev_all)} 条（其中 0 值 {n_rev_zero} 条，>20,000 万元 {n_rev_over} 条，最大 {rev_all.max():,.2f} 万元）；利润率有效 {len(pr_all)} 条（>0.8 的 {len(pr_hi)} 条，最大值 {pr_all.max():.2f}，最小值 {pr_all.min():.4f}）")
print("营业收入分位数（万元）：", [round(float(np.quantile(rev_all, q)), 2) for q in (0.01, 0.25, 0.5, 0.75, 0.99)])
print("利润率分位数：", [round(float(np.quantile(pr_all, q)), 4) for q in (0.01, 0.25, 0.5, 0.75, 0.99)])


def save_fig(fig, name):
    path = FIGS / name
    fig.savefig(path, bbox_inches="tight")
    print("已保存图:", path)


# ---- 图 1：营业收入直方图（原始尺度截断 + 对数尺度） ----
fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2))
ax = axes[0]
ax.hist(rev_all[rev_all <= 20000], bins=np.linspace(0, 20000, 41), color="#4C78A8", edgecolor="white")
ax.set_title("(a) 原始尺度：0—20,000 万元，组距 500 万元", fontsize=11)
ax.set_xlabel("营业收入（万元）")
ax.set_ylabel("记录数")
ax.text(0.97, 0.95, f"超出上限未显示 {n_rev_over} 条\n最大值 {rev_all.max():,.0f} 万元", transform=ax.transAxes, ha="right", va="top", fontsize=9)
ax = axes[1]
ax.hist(np.log10(rev_pos), bins=40, color="#4C78A8", edgecolor="white")
ax.set_title("(b) 对数尺度：log10(营业收入/万元)", fontsize=11)
ax.set_xlabel("log10(营业收入 / 万元)")
ax.set_ylabel("记录数")
ax.text(0.03, 0.95, f"0 值 {n_rev_zero} 条未取对数", transform=ax.transAxes, ha="left", va="top", fontsize=9)
fig.suptitle(f"图 5-2A　六年合并样本营业收入直方图（n={len(rev_all)}）", fontsize=12.5)
fig.tight_layout()
save_fig(fig, "fig_revenue_hist.png")
plt.show()

# ---- 图 2：营业收入箱形图（对数纵轴） ----
fig, ax = plt.subplots(figsize=(6.4, 4.4))
ax.boxplot(
    rev_pos, widths=0.32, patch_artist=True,
    boxprops=dict(facecolor="#D6E4F0", edgecolor="#2C3E50"),
    medianprops=dict(color="#C0392B", linewidth=1.8),
    whiskerprops=dict(color="#2C3E50"), capprops=dict(color="#2C3E50"),
    flierprops=dict(marker="o", markersize=3, markerfacecolor="#E67E22", markeredgecolor="none", alpha=0.55),
)
ax.set_yscale("log")
ax.set_xticks([1])
ax.set_xticklabels([f"营业收入\n（n={len(rev_all)}，含 0 值 {n_rev_zero} 条未显示）"])
ax.set_ylabel("营业收入（万元，对数刻度）")
ax.set_title("图 5-2B　六年合并样本营业收入箱形图")
fig.tight_layout()
save_fig(fig, "fig_revenue_box.png")
plt.show()

# ---- 图 3：利润率直方图 ----
fig, ax = plt.subplots(figsize=(8.2, 4.2))
sel = pr_all[(pr_all >= -0.6) & (pr_all <= 0.8)]
ax.hist(sel, bins=np.arange(-0.6, 0.8 + 0.0001, 0.02), color="#4C78A8", edgecolor="white")
ax.axvline(float(np.median(pr_all)), color="#C0392B", linestyle="--", linewidth=1.3, label=f"中位数 {np.median(pr_all):.4f}")
ax.axvline(float(pr_all.mean()), color="#E67E22", linestyle=":", linewidth=1.8, label=f"均值 {pr_all.mean():.4f}")
ax.set_xlabel("利润率（净利润 ÷ 营业收入）")
ax.set_ylabel("记录数")
ax.set_title(f"图 5-2C　六年合并样本利润率直方图（n={len(pr_all)}，组距 0.02）")
ax.text(0.985, 0.95, f"另有 {len(pr_hi)} 条利润率 = {pr_all.max():.1f} 的记录未显示", transform=ax.transAxes, ha="right", va="top", fontsize=9)
ax.legend(loc="upper left", fontsize=9, frameon=False)
fig.tight_layout()
save_fig(fig, "fig_profit_rate_hist.png")
plt.show()

# ---- 图 4：利润率箱形图 ----
fig, ax = plt.subplots(figsize=(6.4, 4.4))
ax.boxplot(
    pr_all, widths=0.32, patch_artist=True,
    boxprops=dict(facecolor="#D6E4F0", edgecolor="#2C3E50"),
    medianprops=dict(color="#C0392B", linewidth=1.8),
    whiskerprops=dict(color="#2C3E50"), capprops=dict(color="#2C3E50"),
    flierprops=dict(marker="o", markersize=3, markerfacecolor="#E67E22", markeredgecolor="none", alpha=0.55),
)
ax.set_ylim(-0.62, 0.86)
ax.set_xticks([1])
ax.set_xticklabels([f"利润率\n（n={len(pr_all)}）"])
ax.set_ylabel("利润率（小数）")
ax.set_title("图 5-2D　六年合并样本利润率箱形图")
ax.text(0.98, 0.96, f"{len(pr_hi)} 条利润率 = {pr_all.max():.1f} 的记录超出纵轴范围", transform=ax.transAxes, ha="right", va="top", fontsize=9)
fig.tight_layout()
save_fig(fig, "fig_profit_rate_box.png")
plt.show()
'''

SPOT = r'''
# ---------- 第三步：抽查两份报告（按 report_id 回查原始文件） ----------
cand_high = metrics.filter(pl.col("revenue").is_not_null()).sort("revenue", descending=True).head(1)
cand_loss = metrics.filter(pl.col("net_profit").is_not_null()).sort("net_profit").head(1)
print("营业收入最高的报告:"); display(cand_high.select(["firm_id", "report_id", "report_year", "revenue", "net_profit"]))
print("净利润最低（亏损最大）的报告:"); display(cand_loss.select(["firm_id", "report_id", "report_year", "revenue", "net_profit"]))

raw_files = [("data/financial_batch_1.csv", b1_raw), ("data/financial_batch_2.xlsx", b2_raw)]
rows = []
for label, row in [("亏损报告", cand_loss.row(0, named=True)), ("最高营业收入报告", cand_high.row(0, named=True))]:
    rid = row["report_id"]
    for fname, raw in raw_files:
        hit = raw.filter(pl.col("report_id") == rid)
        for h in hit.to_dicts():
            rows.append({
                "抽查类型": label,
                "文件名": fname,
                "报告编号": rid,
                "金额单位(原值)": h["amount_unit"],
                "营业收入(原值)": h["revenue"],
                "净利润(原值)": h["net_profit"],
                "员工数(原值)": h["employees"],
                "清洗后营业收入(万元)": row["revenue"],
                "清洗后净利润(万元)": row["net_profit"],
                "清洗后员工数": row["employees"],
            })
spot = pl.DataFrame(rows)
print("回查原始文件结果：")
display(spot)
spot.write_csv(TABLES / "spot_check_reports.csv")
print("已保存:", TABLES / "spot_check_reports.csv")

# 两份报告在清洗后企业年度表/指标表中的状态
for label, row in [("亏损报告", cand_loss.row(0, named=True)), ("最高营业收入报告", cand_high.row(0, named=True))]:
    in_ey = ey.filter(pl.col("report_id") == row["report_id"])
    in_m = metrics.filter(pl.col("report_id") == row["report_id"])
    print(f"{label} {row['report_id']}：企业年度表中 {in_ey.height} 条；行业={in_ey['industry'][0]}；"
          f"所在批次数={spot.filter((pl.col('抽查类型') == label) & (pl.col('报告编号') == row['report_id'])).height}；"
          f"利润率={in_m['profit_rate'][0]}；资产负债率={in_m['debt_ratio'][0]}")
'''

IND_COMPARE = r'''
# ---------- 第一步：行业利润率的两种算法 ----------
valid = metrics.filter(pl.col("profit_rate").is_not_null() & pl.col("industry").is_not_null())
comp = (
    valid.group_by(["report_year", "industry"])
    .agg(
        pl.col("firm_id").n_unique().alias("企业数"),
        pl.col("profit_rate").mean().round(6).alias("算术平均利润率"),
        (pl.col("net_profit").sum() / pl.col("revenue").sum()).round(6).alias("汇总比率利润率"),
        pl.col("net_profit").sum().round(2).alias("净利润合计_万元"),
        pl.col("revenue").sum().round(2).alias("营业收入合计_万元"),
    )
    .with_columns((pl.col("汇总比率利润率") - pl.col("算术平均利润率")).round(6).alias("差额_汇总减算术"))
    .sort(["report_year", "industry"])
)
print("表 6-1　按年度、行业的两种利润率算法对比（仅利润率有效且行业已知的企业）")
display(comp)
comp.write_csv(TABLES / "industry_profit_rate_compare.csv")
print("已保存:", TABLES / "industry_profit_rate_compare.csv")
print("组数:", comp.height, "；汇总比率高于算术平均的组数:", comp.filter(pl.col("汇总比率利润率") > pl.col("算术平均利润率")).height, "/", comp.height,
      "；差额范围:", float(comp["差额_汇总减算术"].min()), "至", float(comp["差额_汇总减算术"].max()))

# 选取两种算法差异最大的一组展开
pick = comp.with_columns(pl.col("差额_汇总减算术").abs().alias("_abs")).sort("_abs", descending=True).head(1)
py, pi = int(pick["report_year"][0]), pick["industry"][0]
print(f"\n差异最大的一组：{py} 年 {pi}")
display(pick.drop("_abs"))
g = valid.filter((pl.col("report_year") == py) & (pl.col("industry") == pi))
detail = (
    g.select(["firm_id", "firm_name", "revenue", "net_profit", "profit_rate"])
    .with_columns([
        (pl.col("revenue") / pl.col("revenue").sum()).round(4).alias("收入占比"),
        (pl.col("net_profit") / pl.col("net_profit").sum()).round(4).alias("净利润占比"),
    ])
    .sort("revenue", descending=True)
)
print(f"{py} 年 {pi} 利润率有效企业 {g.height} 家，按营业收入降序前 8 家：")
display(detail.head(8))
print("核算：算术平均 =", round(float(g["profit_rate"].mean()), 6), "；汇总比率 =", round(float(g["net_profit"].sum() / g["revenue"].sum()), 6))
print("收入前 5 家合计收入占比:", round(float(detail.head(5)["revenue"].sum() / g["revenue"].sum()), 4),
      "；净利润占比:", round(float(detail.head(5)["net_profit"].sum() / g["net_profit"].sum()), 4))
print("收入最高 1 家收入占比:", round(float(detail.head(1)["revenue"].sum() / g["revenue"].sum()), 4),
      "，其利润率:", float(detail.head(1)["profit_rate"][0]))
print("剔除收入最高 1 家后的算术平均:", round(float(detail.tail(-1)["profit_rate"].mean()), 6),
      "；剔除后汇总比率:", round(float(detail.tail(-1)["net_profit"].sum() / detail.tail(-1)["revenue"].sum()), 6))
print("亏损企业家数:", int((g["profit_rate"] < 0).sum()), "；利润率低于组内算术平均的企业数:", int((g["profit_rate"] < g["profit_rate"].mean()).sum()))

# 补充：2022 年服务业（两种算法差额最小的一组）中最高收入企业 E000002 的影响
g22 = valid.filter((pl.col("report_year") == 2022) & (pl.col("industry") == "服务业"))
e2 = g22.filter(pl.col("firm_id") == "E000002")
rest = g22.filter(pl.col("firm_id") != "E000002")
print(f"\n2022 年服务业：利润率有效企业 {g22.height} 家，算术平均 {float(g22['profit_rate'].mean()):.6f}，汇总比率 {float(g22['net_profit'].sum() / g22['revenue'].sum()):.6f}")
print(f"  E000002：营业收入 {float(e2['revenue'][0]):,.2f} 万元（占组内 {float(e2['revenue'][0] / g22['revenue'].sum()):.4f}），"
      f"净利润 {float(e2['net_profit'][0]):,.2f} 万元（占组内 {float(e2['net_profit'][0] / g22['net_profit'].sum()):.4f}），利润率 {float(e2['profit_rate'][0]):.6f}")
print(f"  剔除 E000002 后：汇总比率 {float(rest['net_profit'].sum() / rest['revenue'].sum()):.6f}，算术平均 {float(rest['profit_rate'].mean()):.6f}")
'''

ADJACENT = r'''
# ---------- 第二步：相邻年份平均营业收入变化（全样本 vs 平衡样本） ----------
panel = ey.filter(pl.col("revenue").is_not_null()).select(["firm_id", "report_year", "revenue"])
rows = []
for y0, y1 in zip(years[:-1], years[1:]):
    pre = panel.filter(pl.col("report_year") == y0)
    cur = panel.filter(pl.col("report_year") == y1)
    common = sorted(set(pre["firm_id"].to_list()) & set(cur["firm_id"].to_list()))
    p2 = pre.filter(pl.col("firm_id").is_in(common))
    c2 = cur.filter(pl.col("firm_id").is_in(common))
    full_pre, full_cur = float(pre["revenue"].mean()), float(cur["revenue"].mean())
    bal_pre, bal_cur = float(p2["revenue"].mean()), float(c2["revenue"].mean())
    rows.append({
        "上年": y0, "本年": y1,
        "全样本_上年企业数": pre.height, "全样本_本年企业数": cur.height,
        "全样本_上年均值": full_pre, "全样本_本年均值": full_cur, "全样本_差额": full_cur - full_pre,
        "平衡样本_企业数": len(common), "平衡样本_上年均值": bal_pre, "平衡样本_本年均值": bal_cur, "平衡样本_差额": bal_cur - bal_pre,
    })
adj = pl.DataFrame(rows).with_columns([
    (pl.col("全样本_差额") - pl.col("平衡样本_差额")).alias("口径差异_全样本减平衡"),
    (pl.col("全样本_本年均值") - pl.col("平衡样本_本年均值")).alias("新增企业影响"),
    (pl.col("平衡样本_上年均值") - pl.col("全样本_上年均值")).alias("退出企业影响"),
]).with_columns((pl.col("新增企业影响") + pl.col("平衡样本_差额") + pl.col("退出企业影响")).alias("分解合计"))
# 分解恒等式：全样本差额 = 新增企业影响 + 存量（平衡样本）变化 + 退出企业影响；先校验再统一保留 2 位小数
assert ((adj["分解合计"] - adj["全样本_差额"]).abs() < 1e-6).all(), "差额分解不闭合"
adj = adj.with_columns([pl.col(c).round(2) for c in ["全样本_上年均值", "全样本_本年均值", "全样本_差额", "平衡样本_上年均值", "平衡样本_本年均值", "平衡样本_差额",
                                                  "口径差异_全样本减平衡", "新增企业影响", "退出企业影响", "分解合计"]])
pick_adj = adj.with_columns(pl.col("口径差异_全样本减平衡").abs().alias("_a")).sort("_a", descending=True).head(1)
py_adj = int(pick_adj["上年"][0])
print("两种样本口径差异最大的一对年份:", py_adj, "-", py_adj + 1)
print("表 6-2　相邻年份平均营业收入变化：全样本 vs 平衡样本（单位：万元）")
display(adj)
adj.write_csv(TABLES / "adjacent_year_revenue_compare.csv")
print("已保存:", TABLES / "adjacent_year_revenue_compare.csv")

# ---- 图 5：差额随年份变化折线图 ----
fig, ax = plt.subplots(figsize=(8.4, 4.4))
x = np.arange(adj.height)
labels = [f"{a}-{b}" for a, b in zip(adj["上年"], adj["本年"])]
ax.plot(x, adj["全样本_差额"], marker="o", color="#4C78A8", linewidth=1.8, label="全样本（当年收入非缺失企业）")
ax.plot(x, adj["平衡样本_差额"], marker="s", color="#E67E22", linewidth=1.8, label="平衡样本（两年收入均有效的共同企业）")
ax.axhline(0, color="#7F8C8D", linewidth=0.9)
for xi, v in zip(x, adj["全样本_差额"]):
    ax.annotate(f"{v:,.0f}", (xi, v), textcoords="offset points", xytext=(-7, 7), ha="right", va="bottom", fontsize=8.5, color="#1F4E79")
for xi, v in zip(x, adj["平衡样本_差额"]):
    ax.annotate(f"{v:,.0f}", (xi, v), textcoords="offset points", xytext=(7, -8), ha="left", va="top", fontsize=8.5, color="#B9770E")
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_xlabel("相邻年份")
ax.set_ylabel("本年 − 上年 平均营业收入（万元）")
ax.set_title("图 6-2　相邻年份平均营业收入差额：全样本 vs 平衡样本")
lo, hi = float(adj["全样本_差额"].min()), float(adj["全样本_差额"].max())
ax.set_ylim(lo - 90, hi + 95)
ax.legend(fontsize=9, frameon=False, loc="lower right")
fig.tight_layout()
save_fig(fig, "fig_adjacent_year_diff.png")
plt.show()
'''

KEYNUM = r'''
# ---------- 第 7 小题第一步：用代码整理需要引用的结果 ----------
rev6 = rev_dist.filter(pl.col("样本") == "六年合并").row(0, named=True)
pr6 = pr_dist.filter(pl.col("样本") == "六年合并").row(0, named=True)
p6 = adj.filter((pl.col("上年") == py_adj) & (pl.col("本年") == py_adj + 1)).row(0, named=True)
spot_high = spot.filter(pl.col("抽查类型") == "最高营业收入报告").row(0, named=True)
spot_loss = spot.filter(pl.col("抽查类型") == "亏损报告").row(0, named=True)
pick_stat = pick.row(0, named=True)

loss_cnt = int((metrics["net_profit"] < 0).sum())
neg_rate_cnt = int((metrics["profit_rate"] < 0).sum())
zero_rev_cnt = int((ey["revenue"] == 0).sum())
zero_asset_cnt = int((ey["assets"] == 0).sum())
rev_gt_mean = float((rev_all > rev_all.mean()).mean())
rev_gt_median = float((rev_all > np.median(rev_all)).mean())
pr_gt_mean = float((pr_all > pr_all.mean()).mean())
pr_neg_share = float((pr_all < 0).mean())
top5_share = float(detail.head(5)["revenue"].sum() / g["revenue"].sum())
top5_np_share = float(detail.head(5)["net_profit"].sum() / g["net_profit"].sum())
top1_share = float(detail.head(1)["revenue"].sum() / g["revenue"].sum())
top1_rate = float(detail.head(1)["profit_rate"][0])
unmatched_reg = int((~ey["has_registry"]).sum())
unmatched_prof = int((~ey["has_profile"]).sum())
matched_null_industry = int(ey.filter(pl.col("has_profile") & pl.col("industry").is_null()).height)
all_amount_null = int(ey.filter(pl.col("revenue").is_null() & pl.col("net_profit").is_null() & pl.col("assets").is_null()).height)
temp_emp_null = int(ey["employees"].is_null().sum())
rate_gt1 = int((metrics["profit_rate"] > 1).sum())

print("【1】经营表现（六年合并）")
print(f"  营业收入：有效 {rev6['有效记录数']} 条，均值 {rev6['均值']} 万元，中位数 {rev6['中位数']} 万元，样本标准差 {rev6['样本标准差']} 万元；"
      f"Q1 {rev6['第一四分位数Q1']}，Q3 {rev6['第三四分位数Q3']}，最小 {rev6['最小值']}，最大 {rev6['最大值']}")
print(f"  均值 / 中位数 = {rev6['均值'] / rev6['中位数']:.3f}；高于均值的记录占比 {rev_gt_mean:.4f}，高于中位数的占比 {rev_gt_median:.4f}")
print(f"  利润率：有效 {pr6['有效记录数']} 条，均值 {pr6['均值']}，中位数 {pr6['中位数']}，样本标准差 {pr6['样本标准差']}；"
      f"Q1 {pr6['第一四分位数Q1']}，Q3 {pr6['第三四分位数Q3']}，最小 {pr6['最小值']}，最大 {pr6['最大值']}")
print(f"  利润率为负的记录占比 {pr_neg_share:.4f}；亏损（净利润<0）报告 {loss_cnt} 条，其中可算利润率且为负 {neg_rate_cnt} 条；营业收入=0 的 {zero_rev_cnt} 条；资产=0 的 {zero_asset_cnt} 条")

print(f"\n【2】指标算法：{py} 年 {pi}（两种算法差异最大的一组），利润率有效企业 {int(pick_stat['企业数'])} 家")
print(f"  算术平均利润率 {pick_stat['算术平均利润率']}，汇总比率利润率 {pick_stat['汇总比率利润率']}，差（汇总−算术）{pick_stat['差额_汇总减算术']}")
print(f"  收入前 5 家收入占比 {top5_share:.4f}、净利润占比 {top5_np_share:.4f}；收入最高 1 家收入占比 {top1_share:.4f}，其利润率 {top1_rate}")

print(f"\n【3】样本范围：{int(p6['上年'])}—{int(p6['本年'])}（两种口径差异最大的一对）")
print(f"  全样本：上年 {int(p6['全样本_上年企业数'])} 家、均值 {p6['全样本_上年均值']} 万元；本年 {int(p6['全样本_本年企业数'])} 家、均值 {p6['全样本_本年均值']} 万元；差额 {p6['全样本_差额']} 万元")
print(f"  平衡样本：{int(p6['平衡样本_企业数'])} 家；上年均值 {p6['平衡样本_上年均值']} 万元、本年 {p6['平衡样本_本年均值']} 万元；差额 {p6['平衡样本_差额']} 万元")
print(f"  口径差异 {p6['口径差异_全样本减平衡']} 万元 = 新增企业影响 {p6['新增企业影响']} + 退出企业影响 {p6['退出企业影响']} + 平衡样本差额 {p6['平衡样本_差额']}")

print("\n【4】数据局限相关计数")
print(f"  未匹配登记信息 {unmatched_reg} 条；未匹配年度属性 {unmatched_prof} 条；已匹配属性但行业为空 {matched_null_industry} 条")
print(f"  金额单位不明导致五项金额同时缺失 {all_amount_null} 条；员工数缺失 {temp_emp_null} 条；净利润>营业收入（利润率>1）{rate_gt1} 条")
rev_null = int(ey["revenue"].null_count()); np_null = int(ey["net_profit"].null_count()); asset_null = int(ey["assets"].null_count())
emp_zero = int((ey["employees"] == 0).sum()); zero_rev_pos = int(((ey["revenue"] == 0) & (ey["net_profit"] > 0)).sum())
print(f"  营业收入缺失 {rev_null} 条；净利润缺失 {np_null} 条；资产缺失 {asset_null} 条；员工数为 0 的 {emp_zero} 条；营业收入为 0 且净利润为正的 {zero_rev_pos} 条")

key_rows = [
    ("登记表清洗后记录数", reg.height, "条"),
    ("属性表清洗后记录数", prof.height, "条"),
    ("第一批清洗后记录数", f1.height, "条（保留业务行，含重复记录）"),
    ("第二批清洗后记录数", f2.height, "条（保留业务行，含重复记录）"),
    ("两批拼接行数", fin_all.height, "条"),
    ("完整重复涉及行数", n_dup_rows, "条"),
    ("完整重复组数", n_dup_groups, "组"),
    ("去重删除行数", n_removed, "条"),
    ("清洗后报告数", ey.height, "条（企业年度记录数）"),
    ("企业总数", ey["firm_id"].n_unique(), "家"),
    ("未匹配登记信息的报告数", unmatched_reg, "条"),
    ("未匹配登记信息涉及企业数", ey.filter(~pl.col("has_registry"))["firm_id"].n_unique(), "家"),
    ("未匹配年度属性的报告数", unmatched_prof, "条"),
    ("已匹配属性但行业为空的记录数", matched_null_industry, "条"),
    ("行业缺失合计", ey["industry"].null_count(), "条"),
    ("营业收入有效记录数(六年合并)", rev6["有效记录数"], "条"),
    ("营业收入均值(六年合并)", rev6["均值"], "万元"),
    ("营业收入中位数(六年合并)", rev6["中位数"], "万元"),
    ("营业收入样本标准差(六年合并)", rev6["样本标准差"], "万元"),
    ("营业收入Q1(六年合并)", rev6["第一四分位数Q1"], "万元"),
    ("营业收入Q3(六年合并)", rev6["第三四分位数Q3"], "万元"),
    ("营业收入最小值(六年合并)", rev6["最小值"], "万元"),
    ("营业收入最大值(六年合并)", rev6["最大值"], "万元"),
    ("营业收入高于均值的记录占比", round(rev_gt_mean, 4), "小数"),
    ("利润率有效记录数(六年合并)", pr6["有效记录数"], "条"),
    ("利润率均值(六年合并)", pr6["均值"], "小数"),
    ("利润率中位数(六年合并)", pr6["中位数"], "小数"),
    ("利润率样本标准差(六年合并)", pr6["样本标准差"], "小数"),
    ("利润率Q1(六年合并)", pr6["第一四分位数Q1"], "小数"),
    ("利润率Q3(六年合并)", pr6["第三四分位数Q3"], "小数"),
    ("利润率最小值(六年合并)", pr6["最小值"], "小数"),
    ("利润率最大值(六年合并)", pr6["最大值"], "小数"),
    ("利润率为负的记录占比", round(pr_neg_share, 4), "小数"),
    ("亏损报告数(净利润<0)", loss_cnt, "条"),
    ("利润率为负的报告数", neg_rate_cnt, "条"),
    ("营业收入为0的报告数", zero_rev_cnt, "条"),
    ("资产为0的报告数", zero_asset_cnt, "条"),
    ("营业收入缺失合计", rev_null, "条"),
    ("净利润缺失合计", np_null, "条"),
    ("资产缺失合计", asset_null, "条"),
    ("员工数为0的报告数", emp_zero, "条"),
    ("营业收入为0且净利润为正的报告数", zero_rev_pos, "条"),
    ("算法对比年度", py, "年"),
    ("算法对比行业", pi, "—"),
    ("算法对比组企业数", int(pick_stat["企业数"]), "家"),
    ("算术平均利润率", pick_stat["算术平均利润率"], "小数"),
    ("汇总比率利润率", pick_stat["汇总比率利润率"], "小数"),
    ("两种算法差额(汇总-算术)", pick_stat["差额_汇总减算术"], "小数"),
    ("收入前5家收入占比", round(top5_share, 4), "小数"),
    ("收入最高1家收入占比", round(top1_share, 4), "小数"),
    ("收入最高1家利润率", top1_rate, "小数"),
    ("相邻年份对比区间", f"{int(p6['上年'])}-{int(p6['本年'])}", "年"),
    ("全样本上年企业数", int(p6["全样本_上年企业数"]), "家"),
    ("全样本本年企业数", int(p6["全样本_本年企业数"]), "家"),
    ("全样本上年均值", p6["全样本_上年均值"], "万元"),
    ("全样本本年均值", p6["全样本_本年均值"], "万元"),
    ("全样本差额", p6["全样本_差额"], "万元"),
    ("平衡样本企业数", int(p6["平衡样本_企业数"]), "家"),
    ("平衡样本上年均值", p6["平衡样本_上年均值"], "万元"),
    ("平衡样本本年均值", p6["平衡样本_本年均值"], "万元"),
    ("平衡样本差额", p6["平衡样本_差额"], "万元"),
    ("口径差异(全样本-平衡)", p6["口径差异_全样本减平衡"], "万元"),
    ("新增企业影响", p6["新增企业影响"], "万元"),
    ("退出企业影响", p6["退出企业影响"], "万元"),
    ("抽查最高收入报告编号", spot_high["报告编号"], "—"),
    ("抽查最高收入报告原值营业收入", f"{spot_high['营业收入(原值)']} {spot_high['金额单位(原值)']}", "—"),
    ("抽查最高收入报告清洗后营业收入", spot_high["清洗后营业收入(万元)"], "万元"),
    ("抽查最高收入报告清洗后净利润", spot_high["清洗后净利润(万元)"], "万元"),
    ("抽查亏损报告编号", spot_loss["报告编号"], "—"),
    ("抽查亏损报告原值净利润", f"{spot_loss['净利润(原值)']} {spot_loss['金额单位(原值)']}", "—"),
    ("抽查亏损报告清洗后营业收入", spot_loss["清洗后营业收入(万元)"], "万元"),
    ("抽查亏损报告清洗后净利润", spot_loss["清洗后净利润(万元)"], "万元"),
]
key_table = pl.DataFrame(key_rows, schema=["指标", "数值", "说明"], orient="row")
display(key_table)
key_table.write_csv(TABLES / "key_numbers.csv")

key_json = {
    "清洗与连接": {
        "登记表": reg.height, "属性表": prof.height,
        "第一批清洗后": f1.height, "第二批清洗后": f2.height, "拼接": fin_all.height,
        "完整重复行数": n_dup_rows, "完整重复组数": n_dup_groups, "去重删除": n_removed,
        "报告数": ey.height, "企业总数": ey["firm_id"].n_unique(),
        "未匹配登记信息": unmatched_reg, "未匹配登记企业数": ey.filter(~pl.col("has_registry"))["firm_id"].n_unique(),
        "未匹配年度属性": unmatched_prof, "未匹配属性企业数": ey.filter(~pl.col("has_profile"))["firm_id"].n_unique(),
        "已匹配但行业为空": matched_null_industry, "行业缺失合计": ey["industry"].null_count(),
    },
    "分布": {
        "营业收入": {k: (int(rev6[k]) if k == "有效记录数" else float(rev6[k])) for k in ["有效记录数"] + STAT_COLS},
        "利润率": {k: (int(pr6[k]) if k == "有效记录数" else float(pr6[k])) for k in ["有效记录数"] + STAT_COLS},
        "营业收入高于均值占比": round(rev_gt_mean, 4),
        "利润率为负占比": round(pr_neg_share, 4),
    },
    "算法对比": {
        "年度": py, "行业": pi, "企业数": int(pick_stat["企业数"]),
        "算术平均": float(pick_stat["算术平均利润率"]), "汇总比率": float(pick_stat["汇总比率利润率"]),
        "差额": float(pick_stat["差额_汇总减算术"]), "收入前5家占比": round(top5_share, 4),
        "前5家净利润占比": round(top5_np_share, 4), "收入最高1家占比": round(top1_share, 4), "收入最高1家利润率": top1_rate,
    },
    "样本范围对比": {
        "上年": int(p6["上年"]), "本年": int(p6["本年"]),
        "全样本_上年企业数": int(p6["全样本_上年企业数"]), "全样本_本年企业数": int(p6["全样本_本年企业数"]),
        "全样本_上年均值": float(p6["全样本_上年均值"]), "全样本_本年均值": float(p6["全样本_本年均值"]), "全样本_差额": float(p6["全样本_差额"]),
        "平衡样本_企业数": int(p6["平衡样本_企业数"]), "平衡样本_上年均值": float(p6["平衡样本_上年均值"]),
        "平衡样本_本年均值": float(p6["平衡样本_本年均值"]), "平衡样本_差额": float(p6["平衡样本_差额"]),
        "口径差异": float(p6["口径差异_全样本减平衡"]), "新增企业影响": float(p6["新增企业影响"]), "退出企业影响": float(p6["退出企业影响"]),
    },
    "抽查": {
        "最高收入报告": {"report_id": spot_high["报告编号"], "file": spot_high["文件名"], "unit": spot_high["金额单位(原值)"],
                    "收入原值": spot_high["营业收入(原值)"], "净利润原值": spot_high["净利润(原值)"],
                    "收入万元": float(spot_high["清洗后营业收入(万元)"]), "净利润万元": float(spot_high["清洗后净利润(万元)"])},
        "亏损报告": {"report_id": spot_loss["报告编号"], "file": spot_loss["文件名"], "unit": spot_loss["金额单位(原值)"],
                 "收入原值": spot_loss["营业收入(原值)"], "净利润原值": spot_loss["净利润(原值)"],
                 "收入万元": float(spot_loss["清洗后营业收入(万元)"]), "净利润万元": float(spot_loss["清洗后净利润(万元)"])},
    },
    "局限": {"未匹配登记": unmatched_reg, "未匹配属性": unmatched_prof, "已匹配行业为空": matched_null_industry,
           "五项金额全缺": all_amount_null, "员工数缺失": temp_emp_null, "利润率>1": rate_gt1,
           "亏损报告": loss_cnt, "利润率为负": neg_rate_cnt, "营业收入为0": zero_rev_cnt, "资产为0": zero_asset_cnt,
           "营业收入缺失": rev_null, "净利润缺失": np_null, "资产缺失": asset_null, "员工数为0": emp_zero, "收入为0且净利润为正": zero_rev_pos,
           "2022服务业_算术": float(g22["profit_rate"].mean()), "2022服务业_汇总": float(g22["net_profit"].sum() / g22["revenue"].sum()),
           "2022服务业_E000002收入占比": float(e2["revenue"][0] / g22["revenue"].sum()),
           "2022服务业_E000002净利润占比": float(e2["net_profit"][0] / g22["net_profit"].sum()),
           "2022服务业_剔除E000002汇总": float(rest["net_profit"].sum() / rest["revenue"].sum())},
}
(TABLES / "key_numbers.json").write_text(json.dumps(key_json, ensure_ascii=False, indent=2), encoding="utf-8")
print("已保存关键数字:", TABLES / "key_numbers.csv", "|", TABLES / "key_numbers.json")
'''

RUN_REPORT = r'''
# ---------- 第二步：调用脚本生成独立 HTML 报告并逐项核对 ----------
report_script = Path("scripts") / "make_report.py"
assert report_script.exists(), "缺少 scripts/make_report.py"
proc = subprocess.run([sys.executable, str(report_script)], capture_output=True, text=True, encoding="utf-8")
print(proc.stdout)
if proc.returncode != 0:
    print(proc.stderr)
    raise RuntimeError("HTML 报告生成或核对失败")
report_path = OUTPUT / "第一题-企业经营分析报告.html"
print("报告文件存在:", report_path.exists(), "大小(KB):", round(report_path.stat().st_size / 1024, 1))
from IPython.display import IFrame
display(IFrame(src=report_path.as_posix(), width="100%", height=560))
'''

# =====================================================================
# 文字作答（markdown）
# =====================================================================

A_Q1 = r'''
### 作答区（第 1 小题）

#### 1. 目录结构

```
第一题/
├── README.md                       # 入口：数据来源、运行方法、主要结果
├── PROJECT_RULES.md                # 项目规则（v2，含修订记录）
├── 第一题-企业经营分析.ipynb        # 主分析 Notebook：题面 + 代码 + 实际输出 + 作答
├── data/                           # 四份原始数据（只读，不修改、不上传）
├── outputs/
│   ├── tables/                     # 另存 CSV 13 个 + key_numbers.json
│   ├── figures/                    # 5 张 PNG 图
│   └── 第一题-企业经营分析报告.html  # 独立 HTML 分析报告（图片 base64 内嵌）
├── scripts/
│   ├── build_notebook.py           # 由题面备份重建 Notebook 布局（不写输出）
│   └── make_report.py              # 读取 outputs/tables 与 figures 生成 HTML 并自检
└── process/
    ├── AI交互记录.md               # 关键交互、采纳理由与核对结果（追加写）
    ├── 迭代经验.md                 # 现象 → 原因 → 处理 → 以后如何避免
    ├── 规则理解核对.md             # 规则理解 8 问与比对结论
    ├── logs/                       # 数据探查、全量重跑、报告核对日志
    └── archive/                    # 题面原件备份与探索草稿
```

#### 2. 主要规则（全文见 `PROJECT_RULES.md`，此处只列要点）

| 编号 | 规则要点 |
| --- | --- |
| R1—R4 | 一律按文本读入（CSV 用 UTF-8 逗号分隔，Excel 用 `data` 页）；NFKC 全角转半角、去首尾空白；空单元、空白文本、`--`/`NA`/`N/A`/`null` 记缺失且不填补；企业编号与报告编号保持文本，年份转整数、日期转 `Date`、金额与员工数转数值；去 `¥`/`￥` 与千分位逗号，括号负数 `(123)` 记 `-123`；转换后立即列出无法转换的非空原值 |
| R5—R7 | 金额按 `amount_unit` 统一为万元（元÷10000、万元×1、百万元×100）；单位缺失或无法确认时五项金额全记缺失；营业收入、资产、负债不得为负，员工数须为非负整数，否则记缺失（净利润、权益允许为负）；三项均有值时 `|资产−负债−权益| > 0.03` 万元列出并将三项记缺失 |
| R8—R9 | 登记表 `firm_id` 唯一、属性表 `(firm_id, report_year)` 唯一；两批财报各自保留业务行，第 3 小题拼接后按**整行完全一致**去重；`report_id` 与企业年度键必须唯一，否则展示记录并停止；两次左连接均须行数不变 |
| R10—R11 | 四项指标口径与有效条件（同比用**同一企业相邻上一年度**收入）；分布统计只用非缺失记录，样本标准差 `ddof=1`，四分位数线性插值；行业利润率两种算法用同一批“利润率有效且行业已知”的企业；相邻年份对比区分全样本与平衡样本 |
| 检查 | 断言（行数、键、恒等式分解）→ 关键数字互证 → 抽查回查原始文件 → `nbconvert` 重启内核全量重跑 → HTML 与 Notebook 逐项核对 → 运行前后 `data/` 的 MD5 比对 |

#### 3. 规则文件、过程记录与迭代经验的位置

- 规则文件：`PROJECT_RULES.md`（第 6 节保留 v1→v2 修订记录）。
- AI 交互记录：`process/AI交互记录.md`（按时间追加，含每次指令、AI 建议、采纳理由、核对结果）。
- 迭代经验：`process/迭代经验.md`（按“现象 → 原因 → 处理 → 以后如何避免”记录，例如 polars 2.x 的 `read_excel` 不支持 `infer_schema`、`read_csv` 默认类型推断会被 `NA` 打断等）。
- 规则理解核对：`process/规则理解核对.md`；控制台日志：`process/logs/`。
- 另存结果：`outputs/tables/`（数据表）、`outputs/figures/`（图）、`outputs/第一题-企业经营分析报告.html`（报告）。

#### 4. 如何验证 AI 对规则的理解

1. **先规则、后提问**：把 `PROJECT_RULES.md` v1 交给 AI，要求它**只读规则、不写代码**，回答 8 个核对问题：`data/` 能否改写、结果写到哪里、哪些文本算缺失、单位不明时五项金额和员工数分别怎么处理、恒等式检查与取值约束谁先谁后、完整重复在哪一步删除、同比用哪一年、同键多行怎么办。
2. **逐条比对并修订规则**：比对发现 3 处 v1 没写清楚（单位不明对员工数的影响、同键多行的处置、同比的“相邻”含义），据此把规则修订为 v2 并在第 6 节留痕，核对清单与差异见 `process/规则理解核对.md`。
3. **用可观察的证据确认理解落地**：① 首个代码单元 `assert DATA.is_dir()` 强制从本目录启动；② 第 2 小题两批财报都输出“完整重复涉及 6 行（3 组）”且仍保留 3195/3485 行，证明理解了“本步不去重、保留业务行”；③ 第 3 小题输出 6680 − 1655 = 5025 份报告且企业年度键唯一、左连接两次行数不变，证明去重与连接顺序处理正确；④ 全量重跑后 Notebook 输出与首次执行一致，`data/` 四个文件的 MD5 不变。
4. 之后每写一段文字作答，都先核对单元格实际输出，再引用其中的数字；`process/AI交互记录.md` 记录了每次“AI 生成建议 → 实际运行验证 → 发现偏差 → 修正”的过程。
'''

A_Q2 = r'''
### 作答（第 2 小题）

> 请简述处理了哪些问题、依据是什么，以及哪些缺失或异常仍需进一步核实。

**一、处理了哪些问题（依据：题面“数据材料说明”与 `PROJECT_RULES.md` 的 R1—R8）**

四张表都按“按文本读入 → 全角转半角并去首尾空白 → 空单元/空白文本/`--`/`NA`/`N/A`/`null` 记缺失 → 转类型 → 金额统一为万元 → 取值约束 → 会计恒等式 → 重复与键检查”的顺序处理。**按规则处理但实际未出现的项**：全角字符与首尾空白在两批财报、登记表、属性表中的规范化改动均为 **0 个单元格**；括号负数写法 `(123)` 在两批财报中均未出现（规则保留，无样本触发）。

| 表 | 读入规模 | 发现的问题与处理（实际输出） |
| --- | --- | --- |
| 企业登记表 | 998 × 5 | 三个日期列全部可转为 `Date`（无法转换 0 条）；`exit_date` 为空 949 条按“暂未记录退出”保留缺失、有退出日期 49 条；**公布日期早于成立日期 0 条**；无完整重复、`firm_id` 非空唯一 → 998 行 |
| 企业年度属性表 | 5244 × 5 | `report_year` 全部可转整数（2019—2024）；`industry` 空白 128 条保持缺失，区县、企业类型无缺失；无完整重复，`(firm_id, report_year)` 唯一（982 家企业）→ 5244 行 |
| 第一批财报 | 3195 × 10 | `amount_unit`：万元 3191、百万元 2（×100）、**缺失 2**（E000329-2019-1、E000111-2020-1，五项金额记缺失）；`revenue` 中 `NA` 2 条、`N/A` 1 条记缺失，空单元 `revenue` 90 条、`net_profit` 62 条；**资产<0 3 条**（E000685、E000633、E000214，均 2019 年）、**员工数<0 1 条**（E000731-2020，−5）、**员工数非整数 3 条**（E000250-2020 为 9055.38，E000231-2019、E000105-2020 为 17.5）；**恒等式异常 1 条**（E000250-2020-1：资产 836.00，负债 2918.77 + 权益 6136.61 = 9055.38，差 −8219.38）；完整重复 3 组 6 行（REP-E000260-2020-1、REP-E000473-2022-1、REP-E000578-2021-1 各 2 份），`report_id` 重复 6 行、企业年度键同键 3 组，**本步保留全部 3195 行**。清洗后缺失：营业收入 95、净利润 64、资产 6、负债 3、权益 3、员工数 4 |
| 第二批财报 | 3485 × 10 | `amount_unit`：元 1833（÷10000）、万元 1648、百万元 2（×100）、**缺失 2**（E000710-2023-1、E000489-2024-1，五项金额记缺失）；`revenue` 中 `--` 3 条、`N/A` 1 条记缺失，空单元 `revenue` 110 条、`net_profit` 78 条；2 条带 `¥` 与千分位的收入（`¥23,210,900.000000`、`¥95,880,600.000000`）按 R4 去掉符号后成功转成数值（非空但无法转换 0 条）；**资产<0 3 条**（E000503-2023、E000448-2024、E000360-2024）、**员工数<0 2 条**（E000899-2024、E000054-2024，−5）、**员工数非整数 2 条**（E000694-2024、E000062-2024，17.5）；**恒等式异常 3 条**（E000263-2023 差 −1431.97、E000248-2023 差 −31800.70、E000152-2023 差 0.9999）；完整重复 3 组 6 行（REP-E000005-2024-1、REP-E000529-2021-1、REP-E000960-2023-1 各 2 份），`report_id` 重复 6 行、企业年度键同键 3 组，**保留全部 3485 行**。清洗后缺失：营业收入 115、净利润 80、资产 8、负债 5、权益 5、员工数 4 |

**二、哪些缺失或异常仍需进一步核实**

1. **单位缺失的 4 条报告**（两批各 2 条）：规则只允许把五项金额记为缺失，真实单位需回原始报表确认，未作推测填补。
2. **恒等式异常 4 条**：E000263-2023（资产 0.0602 万元、负债 1115.90 万元）与 E000248-2023（资产 0.0473 万元、负债 25895.74 万元）的资产量级与负债、权益明显不匹配，疑似“资产”栏误按“元”填列；E000152-2023 差 0.9999 万元可能是尾差或舍入；E000250-2020 资产 836.00 万元与“负债+权益”9055.38 万元不等，且同条员工数也恰为 9055.38，疑似列错位。四条的资产、负债、权益已按规则记缺失，未擅自改数。
3. **不符合业务含义的取值**：负资产 6 条、负员工数 3 条、非整数员工数 5 条（E000250 同时触发“员工数非整数”和“恒等式”），应回查原始报表后再决定修正。
4. **重复记录**：两批各 3 组、共 6 行的完整重复记录（同一 `report_id` 的所有字段完全一致），按规则在本步保留、第 3 小题拼接后统一删除。
5. 业务上还存在“营业收入为 0 但有净利润”“资产为 0”“净利润为营业收入的 2.5 倍”等记录，它们符合本步规则（不违反非负约束、恒等式成立），需在第 5 小题第三步抽查与第 7 小题第 4 问中专门讨论；是否属于填报口径问题，现有资料不足以判断。
'''

A_DIST = r'''
### 作答（营业收入与利润率的主要分布特征）

结合表 5-2A、表 5-2B 与图 5-2A—5-2D（均为六年合并样本）：

1. **营业收入：明显右偏，均值被少数大企业抬高。** 有效记录 4858 条，均值 6662.03 万元、中位数 3589.03 万元，均值是中位数的 **1.856 倍**；样本标准差 19063.66 万元，约为均值的 2.9 倍；只有 **27.4%** 的记录高于均值。Q1—Q3 为 1861.18—7213.08 万元，最小值 0 万元（46 条零收入记录），最大值 595413.00 万元，约为中位数的 166 倍、Q3 的 82 倍。直方图 (a) 在 0—20000 万元内单峰右偏，1000—1500 万元一组最高，20000 万元以上仍有 202 条；直方图 (b) 取对数后接近对称单峰（峰值 3000—4000 万元），说明收入近似对数正态，长尾主要来自 6 条 389379—595413 万元的极端记录（全部属于 E000002）。箱形图箱体 1861—7213 万元，上须以上离群点密集，与直方图一致。
2. **利润率：以 8% 为中心的单峰分布，离散度大、约三成亏损。** 有效记录 4707 条，均值 0.082456（8.25%）、中位数 0.080575（8.06%），两者仅差 0.19 个百分点；样本标准差 0.169838（17.0 个百分点），大于均值本身；Q1 为 −0.026999、Q3 为 0.188047，箱体以中位数为中心近似对称（各距中位数约 10.8 个百分点）；最小值 −0.528343，最大值 2.5（3 条，净利润为营业收入的 2.5 倍，均为 2022 年报告）。**30.4%** 的记录利润率为负，23.0% 的记录高于 20%。箱形图的须线约在 −37%—53%，离群点集中在两端。
3. **结论性提示：** 收入“高均值、低中位数、长右尾”，利润率“围绕 8% 单峰、波动大、三成亏损”。因此比较不同年份或行业时必须同时看均值与中位数，并注意样本构成（这正是第 6 小题两种口径比较的原因）。
'''

A_SPOT = r'''
### 作答（抽查两份报告：是否保留及理由）

| 抽查类型 | 文件名 | 报告编号 | 原值（单位） | 清洗后（万元） |
| --- | --- | --- | --- | --- |
| 亏损报告 | `data/financial_batch_2.xlsx` | REP-E000157-2024-1 | 营业收入 854,329,000 元；净利润 −249,754,200 元（元） | 营业收入 85432.90；净利润 −24975.42 |
| 最高营业收入报告 | `data/financial_batch_1.csv` 与 `data/financial_batch_2.xlsx`（各 1 条） | REP-E000002-2022-1 | 营业收入 595413.0；净利润 735.28（万元） | 营业收入 595413.00；净利润 735.28 |

- **亏损报告 REP-E000157-2024-1**：仅在第二批中出现 1 条，单位为“元”，用 10000 折算后与清洗值一致（854,329,000 ÷ 10000 = 85432.90；−249,754,200 ÷ 10000 = −24975.42）。该报告资产 137949.23 万元、负债 165130.28 万元、权益 −27181.05 万元，165130.28 − 27181.05 = 137949.23，恒等式成立；资产负债率 1.197037（已资不抵债），利润率 −0.292340。亏损只影响指标取值，不影响记录有效性。
- **最高营业收入报告 REP-E000002-2022-1**：在两批文件中各出现 1 次、均为“万元”、原值完全相同，属于重复记录，第 3 小题去重后只保留 1 条。该报告资产 7619.87 万元 = 负债 1322.78 + 权益 6297.09，恒等式成立；利润率 0.001235，资产负债率 0.173596。
- **结论：两份都应保留。** ① 金额单位明确，换算路径唯一；② 数值满足非负约束与会计恒等式；③ 题面明确“亏损或收入特别高本身不构成删除理由”；④ 两份报告在企业年度表中都只对应本企业本年度 1 条记录，去重后键唯一。
- **保留不等于无需核实：** REP-E000002-2022-1 的营业收入约是其资产的 78 倍，且该企业 2019—2024 年收入均为 39—60 亿元量级（六年合并样本收入最高的 6 条全部来自 E000002），不能排除单位或口径问题；它收入极高而利润率仅 0.12%，在汇总比率中权重很大（2022 年服务业中该企业占组内收入 37.5%、净利润仅 0.78%）。本作业按规则保留原值并提示核实，不擅自修改或删除。
'''

A_IND = r'''
### 作答（行业利润率：任选一组的差异与影响企业）

表 6-1 共 24 个“年度 × 行业”组，**汇总比率高于算术平均的有 9 组**，两种算法的差额从 −0.042543（2022 年服务业）到 +0.042947（2020 年制造业）。

以两种算法差异最大的一组 **2020 年制造业** 为例：利润率有效企业 178 家，净利润合计 111003.42 万元、营业收入合计 940593.58 万元。

| 指标 | 数值 |
| --- | --- |
| 算术平均利润率 | 0.075067（7.5067%） |
| 汇总比率利润率 | 0.118014（11.8014%） |
| 差额（汇总 − 算术） | +0.042947（+4.29 个百分点） |

**差异原因：** 算术平均对 178 家企业等权，汇总比率按营业收入加权，大企业的利润率对结果影响大。该组收入最高的 E000157 营业收入 77960.75 万元（占组内 8.29%），净利润 25321.98 万元（占组内 22.81%），利润率 32.48%，远高于组内算术平均 7.51%；收入前 5 家合计只占收入的 20.74%，却占净利润的 39.97%。因此汇总比率（11.80%）明显高于算术平均（7.51%）。作为对照：组内 67 家亏损企业、89 家（50%）利润率低于组内算术平均，大量中小、低利润企业把等权的算术平均拉低。

**影响更大的企业：** 单看收入最高 1 家，剔除 E000157 后算术平均只从 0.075067 降到 0.073656（−0.14 个百分点），而汇总比率从 0.118014 降到 0.099326（−1.87 个百分点），仍高于算术平均，说明除 E000157 外还有若干高收入、较高利润率的企业（如 E000653 20.32%、E000913 22.28%、E000669 29.21%）共同抬高汇总比率。可见**对汇总比率影响更大的是“收入占比高且利润率偏离组内平均水平”的企业**，尤其 E000157；而算术平均更容易被数量众多的中小企业左右。
'''

A_ADJ = r'''
### 作答（相邻年份：任选一年说明样本范围对结论的影响）

表 6-2 与图 6-2 给出 5 对相邻年份的两种口径。两种口径差异最大、且结论方向相反的是 **2020—2021 年**：

| 样本范围 | 企业数 | 2020 年均值（万元） | 2021 年均值（万元） | 差额（万元） |
| --- | --- | --- | --- | --- |
| 全样本 | 756 → 792 | 6345.81 | 6330.95 | **−14.86**（略降） |
| 平衡样本 | 687（两年均有收入） | 6353.99 | 6577.86 | **+223.88**（+3.52%） |

- 全样本看：2020 年 756 家、2021 年 792 家，平均营业收入从 6345.81 万元降到 6330.95 万元，差额 −14.86 万元，结论是“平均收入基本停滞、略有下降”。
- 平衡样本看：两年收入均有效的 687 家共同企业，平均营业收入从 6353.99 万元升到 6577.86 万元，差额 +223.88 万元（相对 2020 年 +3.52%），结论是“同一批企业平均收入明显增长”。
- 差额可完全分解：新增企业影响 −246.92 万元（2021 年新增 105 家、平均收入低于存量企业，把全样本均值拉低）+ 退出企业影响 +8.18 万元（2020 年有而 2021 年无的 69 家）+ 存量企业变化 +223.88 万元 = **−14.86 万元**，与全样本差额一致。
- 因此，全样本的“下降”来自样本构成变化而非存量企业收入下滑；若不区分口径，会得出相反结论。其他年份也有程度不同的口径差异（如 2021—2022 年全样本 +535.11、平衡样本 +371.46 万元；2022—2023 年全样本 +191.62、平衡样本 +282.21 万元），比较年度均值时应同时报告平衡样本结果。
'''

A_Q6SUM = r'''
### 作答（结合两张统计表与折线图的主要发现）

1. **行业利润率的两种算法给出不同但都可解释的结果（表 6-1）。** 24 个年度 × 行业组中，汇总比率高于算术平均的有 9 组，差额范围 −4.25 至 +4.29 个百分点。差额方向取决于组内收入集中度以及大企业利润率相对组内平均的高低：2020 年制造业收入最高的 E000157（收入占比 8.29%、利润率 32.48%）把汇总比率抬高到 11.80%，比算术平均 7.51% 高 4.29 个百分点；相反，2022 年服务业汇总比率只有 5.91%、比算术平均 10.16% 低 4.25 个百分点。两种算法回答的是不同问题：算术平均描述“典型企业”的利润水平，汇总比率描述“全行业每一元收入平均留下多少利润”，报告时应说明口径，不能互相替代。
2. **相邻年份的均值变化对样本范围敏感（表 6-2、图 6-2）。** 5 对年份中，全样本与平衡样本的差额走势大体同向（2019—2020 年最高，为 450.13 与 501.51 万元；2021—2022 年为 535.11 与 371.46 万元；2022 年以后回落至 190—280 万元），但 2020—2021 年全样本为 −14.86 万元、平衡样本为 +223.88 万元，方向相反；分解显示该差异来自 105 家新增企业的平均收入偏低（新增影响 −246.92 万元）。这说明全样本均值同时混合了“存量企业变化”和“企业进出”两种效应。
3. **结论边界。** 以上都是样本内的描述性统计：行业之间的利润率差异、年度之间的均值变化都不能解释为因果关系——既没有控制企业规模、区县、企业类型、年份等因素，也无法排除样本构成变化与测量误差（如 2022 年服务业汇总比率受 E000002 一家企业影响很大）。因此本报告只陈述“样本中观察到什么”，不推断“什么导致了什么”，也不是对真实企业总体的推断。
'''

A_Q7 = r'''
### 作答（第 7 小题第一步：结合结果回答四个问题）

**1. 经营表现：一是营业收入明显右偏，二是利润率围绕 8% 单峰、离散且约三成亏损。**
六年合并样本中，营业收入有效 4858 条，均值 6662.03 万元、中位数 3589.03 万元（均值是中位数的 1.86 倍），样本标准差 19063.66 万元，Q1—Q3 为 1861.18—7213.08 万元，最大值 595413.00 万元为中位数的 165.9 倍，仅 27.4% 的记录高于均值；收入在 0—20000 万元区间单峰右偏，取对数后近似对称单峰，说明长尾由少数超大企业造成。利润率有效 4707 条，均值 0.082456、中位数 0.080575（约 8%），标准差 0.169838，Q1—Q3 为 −0.026999—0.188047，30.4% 为负，最大值 2.5 仅来自 3 条异常报告。因此“平均收入”被少数大企业显著抬高，看收入要同时看中位数；利润率的企业间差异（标准差约为均值的 2 倍）大于其平均水平。

**2. 指标算法：2020 年制造业，算术平均 7.5067%，汇总比率 11.8014%，相差 4.29 个百分点。**
该组 178 家利润率有效企业中，算数平均为 0.075067，而按收入加权的汇总比率为 0.118014。原因是收入与利润高度集中：收入最高 1 家 E000157 占组内收入 8.29%、却占净利润 22.81%，利润率 32.48%；收入前 5 家合计占收入 20.74%、占净利润 39.97%。剔除 E000157 后算术平均仅降到 0.073656（−0.14 个百分点），汇总比率降到 0.099326（−1.87 个百分点）仍高于算术平均。可见汇总比率主要由少数高收入、高利润率企业决定，算术平均则受数量众多的中小企业（含 67 家亏损企业）影响更大；24 组中汇总高于算术的有 9 组，差额范围 −4.25 至 +4.29 个百分点（最低为 2022 年服务业 −0.042543）。

**3. 样本范围：2020—2021 年，全样本 −14.86 万元、平衡样本 +223.88 万元，结论方向相反。**
全样本口径下，2020 年 756 家平均 6345.81 万元、2021 年 792 家平均 6330.95 万元，差额 −14.86 万元（略降）；平衡样本口径下，两年收入均有效的 687 家共同企业，平均从 6353.99 万元升至 6577.86 万元，差额 +223.88 万元（+3.52%）。差额分解为：新增企业影响 −246.92 万元（2021 年新增 105 家、平均收入偏低）+ 退出企业影响 +8.18 万元（退出 69 家）+ 存量变化 +223.88 万元 = −14.86 万元。也就是说全样本的“下降”来自样本构成变化，而非同一批企业经营下滑；其他年份同样存在口径差异（如 2021—2022 年 535.11 与 371.46 万元）。

**4. 数据局限：现有资料只能支持样本内的描述性结论，不能支持因果判断和总体推断。**
① **匹配与属性缺失**：11 条报告（E000559、E000081）没有登记信息，58 条（51 家）没有年度属性记录，另有 124 条已匹配属性但行业为空，行业缺失合计 182 条（占 3.6%）；行业利润率对比只能覆盖行业已知的 4843 条记录，未匹配企业的行业分布未知，可能造成组间构成偏差。② **金额与指标缺失**：4 条报告因单位不明五项金额全缺；营业收入缺失 167 条、净利润缺失 116 条，利润率缺失 318 条、资产负债率缺失 65 条、人均营业收入缺失 226 条；同比只覆盖 3572 条（2019 年无 2018 年基数，753 条全部缺失；2020—2024 年另有 700 条因上年无报告或上年收入为 0 而缺失），因此同比不能代表全部企业增长。③ **保留但存疑的记录**：46 条营业收入为 0（其中 31 条净利润为正）、51 条资产为 0、52 条员工数为 0（如 E000001 的 2023、2024 年报告三项均为 0）、3 条利润率等于 2.5，以及 E000002 的 6 条 38.9—59.5 亿元收入（约为其资产的 78 倍）；这些记录按规则保留原值，但若属于口径或单位错误，会改变行业与年度结果——例如 2022 年服务业汇总比率 5.91% 若剔除 E000002 一家就变为 9.38%。④ **不能支持的判断**：不能据此断言行业、区县或企业类型“导致”利润率差异（未做随机化或控制变量，样本为合成教学数据，企业进出与缺失还可能同时受规模影响）；不能把样本均值外推到 2019—2024 年之外或真实企业总体；也不能用“汇总比率高”直接评价行业整体盈利能力而不说明加权口径。本报告只作样本内描述与口径比较，所有结论以“样本中观察到”为限。

> 上述数值均取自上方“关键数字”表及对应单元格的实际输出（同一数字可在 `outputs/tables/key_numbers.csv`、`key_numbers.json` 中查到）。独立 HTML 报告见 `outputs/第一题-企业经营分析报告.html`，由 `scripts/make_report.py` 仅依据 `outputs/tables` 与 `outputs/figures` 生成，第二个代码单元会运行该脚本并输出核对结果。
'''

# =====================================================================
# 组装 Notebook
# =====================================================================

cells = []
cells.append(O[0])
cells.append(O[1])
cells.append(md(A_Q1))
cells.append(O[2])
cells.append(code(SETUP))
cells.append(code(HELPERS))
cells.append(O[4])
cells.append(code(REGISTRY))
cells.append(O[6])
cells.append(code(PROFILE))
cells.append(O[8])
cells.append(code(FINANCE))
cells.append(O[10])
cells.append(code(BATCH2))
cells.append(md(A_Q2))
cells.append(O[13])
cells.append(code(CONCAT))
cells.append(O[15])
cells.append(code(JOIN_REG))
cells.append(O[17])
cells.append(code(JOIN_PROF))
cells.append(O[19])
cells.append(code(METRICS))
cells.append(O[21])
cells.append(code(COVERAGE))
cells.append(O[23])
cells.append(code(DIST))
cells.append(code(FIGS))
cells.append(md(A_DIST))
cells.append(O[25])
cells.append(code(SPOT))
cells.append(md(A_SPOT))
cells.append(O[27])
cells.append(code(IND_COMPARE))
cells.append(md(A_IND))
cells.append(O[29])
cells.append(code(ADJACENT))
cells.append(md(A_ADJ))
cells.append(md(A_Q6SUM))
cells.append(O[32])
cells.append(code(KEYNUM))
cells.append(md(A_Q7))
cells.append(O[34])
cells.append(code(RUN_REPORT))
cells.append(O[35])

nb = nbf.v4.new_notebook()
nb.cells = cells
nb.metadata = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.13.9"},
}
nbf.write(nb, str(DST))
print("已写入", DST, "单元格数:", len(cells))
