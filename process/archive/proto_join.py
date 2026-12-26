"""Prototype: after cleaning, compare overlapping report_ids between batches; check keys."""
from pathlib import Path
import unicodedata
import polars as pl

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

pl.Config.set_tbl_rows(40)
pl.Config.set_tbl_cols(20)
pl.Config.set_fmt_str_lengths(36)

AMOUNTS = ["revenue", "net_profit", "assets", "liabilities", "equity"]
FIN_TEXT = ["firm_id", "report_id", "report_year", "amount_unit"] + AMOUNTS + ["employees"]
MISSING = ["", "--", "na", "n/a", "null"]


def clean_num(c):
    s = (
        pl.col(c).str.strip_chars()
        .str.replace_all("\u00a5", "").str.replace_all("\uffe5", "")
        .str.replace_all(",", "")
    )
    neg = s.str.starts_with("(") & s.str.ends_with(")")
    s2 = s.str.replace(r"^\((.*)\)$", "$1")
    out = pl.when(neg).then(-s2.cast(pl.Float64, strict=False)).otherwise(s2.cast(pl.Float64, strict=False))
    return out


def clean_batch(raw):
    df = raw.with_columns([
        pl.col(c).map_elements(lambda v: unicodedata.normalize("NFKC", v).strip() if v is not None else None, return_dtype=pl.String).alias(c)
        for c in FIN_TEXT
    ])
    df = df.with_columns([
        pl.when(pl.col(c).str.to_lowercase().is_in(MISSING)).then(None).otherwise(pl.col(c)).alias(c)
        for c in FIN_TEXT
    ])
    df = df.with_columns([clean_num(c).alias(c) for c in AMOUNTS + ["employees"]])
    df = df.with_columns(pl.col("report_year").cast(pl.Int16))
    u = pl.col("amount_unit").str.to_lowercase()
    factor = (pl.when(u == "元").then(1e-4).when(u == "万元").then(1.0).when(u == "百万元").then(100.0).otherwise(None))
    df = df.with_columns(factor.alias("_f"))
    df = df.with_columns([(pl.col(c) * pl.col("_f")).round(6).alias(c) for c in AMOUNTS]).drop("_f")
    # value constraints
    df = df.with_columns([
        pl.when(pl.col("revenue") < 0).then(None).otherwise(pl.col("revenue")).alias("revenue"),
        pl.when(pl.col("assets") < 0).then(None).otherwise(pl.col("assets")).alias("assets"),
        pl.when(pl.col("liabilities") < 0).then(None).otherwise(pl.col("liabilities")).alias("liabilities"),
        pl.when((pl.col("employees") < 0) | (pl.col("employees") % 1 != 0)).then(None).otherwise(pl.col("employees")).alias("employees"),
    ])
    both = pl.col("assets").is_not_null() & pl.col("liabilities").is_not_null() & pl.col("equity").is_not_null()
    bad = both & ((pl.col("assets") - pl.col("liabilities") - pl.col("equity")).abs() > 0.03)
    df = df.with_columns(bad.alias("_bad_identity"))
    df = df.with_columns([
        pl.when(pl.col("_bad_identity")).then(None).otherwise(pl.col("assets")).alias("assets"),
        pl.when(pl.col("_bad_identity")).then(None).otherwise(pl.col("liabilities")).alias("liabilities"),
        pl.when(pl.col("_bad_identity")).then(None).otherwise(pl.col("equity")).alias("equity"),
    ])
    return df


b1 = clean_batch(pl.read_csv(DATA / "financial_batch_1.csv", infer_schema_length=0))
b2 = clean_batch(pl.read_excel(DATA / "financial_batch_2.xlsx", sheet_name="data", infer_schema_length=0))
print("b1", b1.shape, "b2", b2.shape)
print("b1 identity bad:", b1.filter("_bad_identity").select("firm_id", "report_id", "report_year", "assets", "liabilities", "equity").to_dicts())
print("b2 identity bad:", b2.filter("_bad_identity").select("firm_id", "report_id", "report_year", "assets", "liabilities", "equity").to_dicts())


def dedupe(df):
    return df.unique(subset=list(df.columns), keep="first", maintain_order=True)


both = pl.concat([b1.drop("_bad_identity"), b2.drop("_bad_identity")])
print("concat", both.shape)
dups = both.group_by(list(both.columns)).len().filter(pl.col("len") > 1)
print("dup groups", dups.height, "rows involved", int(dups["len"].sum()), "extra rows", int((dups["len"] - 1).sum()))
d = both.unique(subset=list(both.columns), keep="first", maintain_order=True)
print("after dedupe", d.shape)
print("report_id unique?", d["report_id"].n_unique() == d.height)
print("firm-year unique?", d.select(["firm_id", "report_year"]).n_unique() == d.height)
k = d.group_by(["firm_id", "report_year"]).len().filter(pl.col("len") > 1)
print("same firm-year multi rows:", k.height)
if k.height:
    print(k)
    print(d.filter(pl.col("firm_id").is_in(k["firm_id"].to_list())).sort(["firm_id", "report_year"]))

# cross-batch agreement on shared report ids
s1 = b1.select(list(b1.drop("_bad_identity").columns)).unique(subset=list(b1.drop("_bad_identity").columns))
s2 = b2.drop("_bad_identity").unique(subset=list(b2.drop("_bad_identity").columns))
print("b1 clean unique rows", s1.height, "b2", s2.height, "report ids", s1["report_id"].n_unique(), s2["report_id"].n_unique())
shared = set(s1["report_id"].to_list()) & set(s2["report_id"].to_list())
print("shared ids", len(shared))
a = s1.filter(pl.col("report_id").is_in(list(shared))).sort("report_id")
b = s2.filter(pl.col("report_id").is_in(list(shared))).sort("report_id")
print("shared rows", a.height, b.height)
j = a.join(b, on="report_id", how="inner", suffix="_b")
diffcols = []
for c in ["firm_id", "report_year", "amount_unit", "revenue", "net_profit", "assets", "liabilities", "equity", "employees"]:
    cb = c + "_b"
    if c == "amount_unit":
        continue
    diffcols.append(pl.col(c).ne_missing(pl.col(cb)).alias("d_" + c))
jj = j.with_columns(diffcols)
for c in ["d_firm_id", "d_report_year", "d_revenue", "d_net_profit", "d_assets", "d_liabilities", "d_equity", "d_employees"]:
    n = int(jj.select(pl.col(c).sum()).item())
    print(c, "diffs:", n)
    if n:
        base = c[2:]
        print(jj.filter(pl.col(c)).select(["report_id", "amount_unit", "amount_unit_b", base, base + "_b"]).head(15))
