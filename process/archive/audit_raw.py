"""Audit: list every non-plain-numeric raw value in each financial text column."""
import re
from pathlib import Path
import polars as pl
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

f1 = pd.read_csv(DATA / "financial_batch_1.csv", dtype=str, keep_default_na=False, encoding="utf-8")
f2 = pd.read_excel(DATA / "financial_batch_2.xlsx", sheet_name="data", dtype=str, keep_default_na=False)
reg = pd.read_csv(DATA / "enterprise_registry.csv", dtype=str, keep_default_na=False, encoding="utf-8")
prof = pd.read_excel(DATA / "enterprise_profile.xlsx", sheet_name="data", dtype=str, keep_default_na=False)

for name, df in [("batch1", f1), ("batch2", f2), ("reg", reg), ("prof", prof)]:
    print("=" * 70)
    print(name, df.shape)
    for c in df.columns:
        s = df[c]
        plain = s.str.fullmatch(r"[+-]?\d+(\.\d+)?")
        odd = s[~plain]
        vc = odd.value_counts()
        print(f"-- {c}: plain={plain.sum()} nonplain={len(odd)} distinct={vc.size}")
        if vc.size <= 40:
            for k, v in vc.items():
                print(f"   {k!r}: {v}")
        else:
            for k, v in vc.head(20).items():
                print(f"   {k!r}: {v}")

# full-width / whitespace audit
print("=" * 70)
print("fullwidth / whitespace samples")
for name, df in [("batch1", f1), ("batch2", f2), ("reg", reg), ("prof", prof)]:
    for c in df.columns:
        s = df[c]
        m = s[s.str.contains(r"[\u3000\uff01-\uff5e\u00a0]|\s", regex=True, na=False)]
        if len(m):
            print(name, c, len(m), m.unique()[:15])
