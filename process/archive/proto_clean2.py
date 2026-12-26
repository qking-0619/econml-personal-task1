"""Prototype full cleaning of the two financial batches, check cross-batch agreement."""
from pathlib import Path
import re
import unicodedata
import polars as pl

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

pl.Config.set_tbl_rows(30)
pl.Config.set_tbl_cols(20)
pl.Config.set_fmt_str_lengths(36)

AMOUNTS = ["revenue", "net_profit", "assets", "liabilities", "equity"]
FIN_TEXT = ["firm_id", "report_id", "report_year", "amount_unit"] + AMOUNTS + ["employees"]
MISSING = {"", "--", "na", "n/a", "null"}


def clean_num_expr(c):
    """Strip currency signs, thousands separators and parentheses negatives -> Float64."""
    s = (
        pl.col(c)
        .str.strip_chars()
        .str.replace_all("\u00a5", "")
        .str.replace_all("\uffe5", "")
        .str.replace_all(",", "")
    )
    neg = s.str.starts_with("(") & s.str.ends_with(")")
    s = s.str.replace(r"^\((.*)\)$", "$1")
    return pl.when(neg).then(-s.cast(pl.Float64, strict=False)).otherwise(s.cast(pl.Float64, strict=False))


def read_raw(name, is_excel):
    if is_excel:
        return pl.read_excel(DATA / name, sheet_name="data", infer_schema_length=0)
    return pl.read_csv(DATA / name, infer_schema_length=0, encoding="utf8")


for name, is_excel in [("financial_batch_1.csv", False), ("financial_batch_2.xlsx", True)]:
    raw = read_raw(name, is_excel)
    print("=" * 80)
    print(name, raw.shape)
    # normalized text frame
    df = raw.with_columns([
        pl.when(pl.col(c).is_null())
        .then(pl.lit(None, dtype=pl.String))
        .otherwise(pl.col(c).map_elements(lambda v: unicodedata.normalize("NFKC", v).strip(), return_dtype=pl.String))
        .alias(c)
        for c in FIN_TEXT
    ])
    # missing tokens
    df = df.with_columns([
        pl.when(pl.col(c).str.to_lowercase().is_in(list(MISSING))).then(pl.lit(None, dtype=pl.String)).otherwise(pl.col(c)).alias(c)
        for c in FIN_TEXT
    ])
    print("distinct unit:", df["amount_unit"].unique().to_list())
    print("rows unit missing:", df.filter(pl.col("amount_unit").is_null()).select("firm_id", "report_id", "report_year", "amount_unit", "revenue").to_dicts())

    # numeric conversion attempt (before unit) to see failures
    df = df.with_columns([clean_num_expr(c).alias(c + "__n") for c in AMOUNTS + ["employees"]])
    for c in AMOUNTS + ["employees"]:
        bad = df.filter(pl.col(c).is_not_null() & pl.col(c + "__n").is_null()).select(c)
        if bad.height:
            print("cannot convert", c, bad.to_dicts())

    # unit factor
    unit = pl.col("amount_unit").str.to_lowercase()
    factor = (
        pl.when(unit.is_in(["元", "圆", "yuan", "cny"]))
        .then(pl.lit(0.0001))
        .when(unit.is_in(["万元", "万"]))
        .then(pl.lit(1.0))
        .when(unit.is_in(["百万元", "百万"]))
        .then(pl.lit(100.0))
        .otherwise(pl.lit(None, dtype=pl.Float64))
    )
    df = df.with_columns(factor.alias("__f"))
    print("factor null:", df.filter(pl.col("__f").is_null()).height)
    for c in AMOUNTS:
        df = df.with_columns((pl.col(c + "__n") * pl.col("__f")).round(6).alias(c))
    df = df.with_columns(pl.col("employees__n").alias("employees"))

    # invalid values
    print("rev<0:", df.filter(pl.col("revenue") < 0).select("firm_id", "report_id", "report_year", "amount_unit", "revenue").to_dicts())
    print("assets<0:", df.filter(pl.col("assets") < 0).select("firm_id", "report_id", "report_year", "amount_unit", "assets", "liabilities", "equity").to_dicts())
    print("liab<0:", df.filter(pl.col("liabilities") < 0).height)
    print("emp<0:", df.filter(pl.col("employees") < 0).select("firm_id", "report_id", "report_year", "employees").to_dicts())
    print("emp nonint:", df.filter(pl.col("employees") % 1 != 0).select("firm_id", "report_id", "report_year", "employees").to_dicts())
    print("emp==0:", df.filter(pl.col("employees") == 0).height, " assets==0:", df.filter(pl.col("assets") == 0).height, " rev==0:", df.filter(pl.col("revenue") == 0).height)

    # identity
    diff = (pl.col("assets") - pl.col("liabilities") - pl.col("equity")).abs()
    bad_id = df.filter(pl.col("assets").is_not_null() & pl.col("liabilities").is_not_null() & pl.col("equity").is_not_null() & (diff > 0.03))
    print("identity violations:", bad_id.height)
    print(bad_id.select("firm_id", "report_id", "report_year", "amount_unit", "assets", "liabilities", "equity").with_columns((pl.col("assets") - pl.col("liabilities") - pl.col("equity")).round(4).alias("diff")))
    # leftover unmatched values
    print("unit-missing rows detail:", df.filter(pl.col("__f").is_null()).select("firm_id", "report_id", "report_year", "amount_unit", "revenue", "net_profit", "assets", "liabilities", "equity").to_dicts())
