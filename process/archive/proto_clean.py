"""Prototype cleaning to learn the data's dirty patterns before writing notebook cells."""
from pathlib import Path
import unicodedata
import polars as pl

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

pl.Config.set_tbl_rows(30)
pl.Config.set_tbl_cols(20)
pl.Config.set_fmt_str_lengths(30)


def norm_text(s):
    if s is None:
        return None
    return unicodedata.normalize("NFKC", s).strip()


f1 = pl.read_csv(DATA / "financial_batch_1.csv", infer_schema_length=0)
f2 = pl.read_excel(DATA / "financial_batch_2.xlsx", sheet_name="data", infer_schema_length=0)

# 1. any special characters?
import re
spec = {}
for nm, df in [("b1", f1), ("b2", f2)]:
    for c in df.columns:
        bad = [v for v in df[c].to_list() if v is not None and re.search(r"[^\x20-\x7e\u4e00-\u9fff]", v)]
        if bad:
            spec[(nm, c)] = bad[:12]
print("SPECIAL CHARS:")
for k, v in spec.items():
    print(" ", k, len(v), v[:5])

# units
print("\nunits b1:", f1["amount_unit"].value_counts().to_dicts())
print("units b2:", f2["amount_unit"].value_counts().to_dicts())

# amounts with words
for nm, df in [("b1", f1), ("b2", f2)]:
    for c in ["revenue", "net_profit", "assets", "liabilities", "equity", "employees"]:
        vals = df[c].to_list()
        odd = [v for v in vals if v not in (None, "") and not re.fullmatch(r"-?\d+(\.\d+)?", v.strip())]
        if odd:
            print(nm, c, "odd:", len(odd), odd[:20])

# negatives etc. (raw numeric, unit unknown yet)
def num(s):
    return float(s) if s not in (None, "") and re.fullmatch(r"-?\d+(\.\d+)?", s.strip()) else None

for nm, df in [("b1", f1), ("b2", f2)]:
    print("=" * 30, nm)
    for c in ["revenue", "net_profit", "assets", "liabilities", "equity", "employees"]:
        vals = [num(v) for v in df[c].to_list()]
        neg = sum(1 for v in vals if v is not None and v < 0)
        zero = sum(1 for v in vals if v is not None and v == 0)
        nonint = sum(1 for v in vals if v is not None and v != int(v))
        print(c, "neg", neg, "zero", zero, "nonint", nonint)
    print("unit-missing rows:")
    print(df.filter(pl.col("amount_unit").is_in(["", None])))
    print("million rows:")
    print(df.filter(pl.col("amount_unit") == "百万元"))

# duplicates within each batch raw
for nm, df in [("b1", f1), ("b2", f2)]:
    d = df.group_by(list(df.columns)).len().filter(pl.col("len") > 1)
    print(nm, "exact dup groups", d.shape, d)
    print(nm, "rows involved", int(d["len"].sum()) if d.height else 0)

# overlap between batches by report_id
s1 = set(f1["report_id"].to_list()); s2 = set(f2["report_id"].to_list())
print("b1 ids", len(s1), "b2 ids", len(s2), "overlap", len(s1 & s2))
print("union", len(s1 | s2))
# check same report_id differing values across batches
common = sorted(s1 & s2)
a = f1.filter(pl.col("report_id").is_in(common)).sort(["report_id", "amount_unit"])
b = f2.filter(pl.col("report_id").is_in(common)).sort(["report_id", "amount_unit"])
print("common rows", a.height, b.height)
# show a few common
print(a.head(6)); print(b.head(6))
