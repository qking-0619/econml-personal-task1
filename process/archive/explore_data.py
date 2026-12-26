"""Exploration: inspect the four raw data files as text."""
from pathlib import Path
import polars as pl

pl.Config.set_tbl_rows(20)
pl.Config.set_tbl_cols(20)
pl.Config.set_fmt_str_lengths(40)

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

print("=" * 70)
print("enterprise_registry.csv")
reg = pl.read_csv(DATA / "enterprise_registry.csv", encoding="utf8", infer_schema_length=0)
print(reg.shape); print(reg.columns)
print(reg.head(10))
for c in reg.columns:
    vc = reg[c].value_counts(sort=True).head(12)
    print("--", c, "nunique", reg[c].n_unique())
    print(vc)

print("=" * 70)
print("enterprise_profile.xlsx")
prof = pl.read_excel(DATA / "enterprise_profile.xlsx", sheet_name="data", infer_schema_length=0)
print(prof.shape); print(prof.columns)
print(prof.head(10))
for c in prof.columns:
    print("--", c, "nunique", prof[c].n_unique())
    print(prof[c].value_counts(sort=True).head(15))

print("=" * 70)
print("financial_batch_1.csv")
f1 = pl.read_csv(DATA / "financial_batch_1.csv", encoding="utf8", infer_schema_length=0)
print(f1.shape); print(f1.columns)
print(f1.head(10))
for c in f1.columns:
    print("--", c, "nunique", f1[c].n_unique())
    print(f1[c].value_counts(sort=True).head(15))

print("=" * 70)
print("financial_batch_2.xlsx")
f2 = pl.read_excel(DATA / "financial_batch_2.xlsx", sheet_name="data", infer_schema_length=0)
print(f2.shape); print(f2.columns)
print(f2.head(10))
for c in f2.columns:
    print("--", c, "nunique", f2[c].n_unique())
    print(f2[c].value_counts(sort=True).head(15))
