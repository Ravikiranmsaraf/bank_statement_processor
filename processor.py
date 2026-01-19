import os
import pandas as pd
import re
from dateutil import parser as date_parser

from bank_statement_processor.logger_utils import log_exception    
from txn_categorizer_core.categorizer import categorize_transactions
from statement_ingestion_core.bank_column_map import (
    BANK_COLUMN_MAP,
    CANONICAL_COLS
)

# -------------------------------------------------
# Helpers
# -------------------------------------------------
def init_enrichment_columns(df):
    df = df.copy()
    df["category"] = "Uncategorized"
    df["subcategory"] = ""
    df["group"] = ""
    df["confidence"] = "LOW"
    df["review"] = ""
    df["source"] = ""
    return df


def clean_raw_df_for_output(raw_df):
    df = raw_df.copy()
    bank = raw_df.attrs.get("bank_name")

    cols_to_drop = [
        "Running_Balance",
        "Bank", "is_financial_row", "row_type", "txn_date"
    ]

    # Keep Debit / Credit for SBI
    if bank != "SBI Bank":
        cols_to_drop += ["Debit", "Credit"]

    df = df.drop(columns=[c for c in cols_to_drop if c in df.columns])
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]
    return df



DATE_REGEX = re.compile(r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}")

def parse_transaction_date(series):
    def safe_parse(val):
        if not isinstance(val, str):
            return pd.NaT
        if not DATE_REGEX.search(val):
            return pd.NaT
        try:
            return date_parser.parse(val, dayfirst=True, fuzzy=False)
        except Exception:
            return pd.NaT

    return series.apply(safe_parse)


def build_canonical_df(raw_df):
    bank = raw_df.attrs.get("bank_name")
    if bank not in BANK_COLUMN_MAP:
        raise RuntimeError(f"No column map defined for bank: {bank}")

    mapping = BANK_COLUMN_MAP[bank]

    missing = [raw for raw in mapping.values() if raw not in raw_df.columns]
    if missing:
        raise RuntimeError(
            f"{bank} schema mismatch.\n"
            f"Missing columns: {missing}\n"
            f"Found columns: {list(raw_df.columns)}"
        )

    work_df = raw_df.copy()
    rename_map = {v: k for k, v in mapping.items()}
    work_df = work_df.rename(columns=rename_map)

    # ✅ canonical-only normalized text
    work_df["particulars_norm"] = (
        work_df["particulars"]
        .astype(str)
        .str.replace(r"[\r\n\t]+", " ", regex=True)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    missing_canonical = set(CANONICAL_COLS) - set(work_df.columns)
    if missing_canonical:
        raise RuntimeError(f"Canonical build failed: {missing_canonical}")

    return work_df



def write_with_statement_meta(meta_df, final_df, output_path):
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        if meta_df is not None:
            for _, row in meta_df.iterrows():
                f.write(row["__meta__"])
        final_df.to_csv(f, index=False)


# -------------------------------------------------
# Main processor
# -------------------------------------------------
def process_csv(raw_df, input_csv_path):
    try:
        print("▶ Processor started")

        bank_name = raw_df.attrs.get("bank_name")
        print(f"▶ Bank: {bank_name}")
        print(f"▶ RAW columns: {raw_df.attrs.get('raw_columns')}")

        # ---- canonical ----
        work_df = build_canonical_df(raw_df)
        work_df = init_enrichment_columns(work_df)
        # assert work_df["particulars"].notna().all(), "Canonical: NULL particulars detected"
        # assert ((work_df["dr"] >= 0) & (work_df["cr"] >= 0)).all(), "Canonical: Negative amounts detected"


        # ---- numeric cleanup ----
        for col in ["dr", "cr", "balance"]:
            work_df[col] = (
                work_df[col]
                .astype(str)
                .str.replace(",", "", regex=False)
                .str.strip()
                .replace({"": "0", " ": "0", "nan": "0", "None": "0"})
            )
            work_df[col] = pd.to_numeric(work_df[col], errors="coerce").fillna(0.0)

        # ---- date parsing for ML ----
        work_df["txn_date"] = parse_transaction_date(work_df["date"])

        # -------------------------------------------------
        # ROW SEGMENTATION (CANONICAL, CORRECT)
        # -------------------------------------------------
        work_df["row_type"] = "FOOTER"

        txn_mask = (
            work_df["txn_date"].notna() &
            ((work_df["dr"] != 0) | (work_df["cr"] != 0))
        )
        
        # assert work_df.loc[work_df["row_type"] == "TRANSACTION", "particulars"].notna().all()
        
        work_df.loc[txn_mask, "row_type"] = "TRANSACTION"

        # # -------------------------------------------------
        # # RULES
        # # -------------------------------------------------
        # print("▶ STAGE 1: Applying rules")
        # work_df.loc[txn_mask] = apply_rules(work_df.loc[txn_mask])
        # work_df.loc[txn_mask, "source"] = "STAGE 1"
        # print("✔ STAGE 1 complete")

        # # -------------------------------------------------
        # # ML
        # # -------------------------------------------------
        # print("▶ STAGE 2: Applying ML (if required)")
        # try:
        #     work_df.loc[txn_mask] = apply_ml(work_df.loc[txn_mask])
        #     print("✔ STAGE 2 complete")
        # except Exception as e:
        #     print("❌ ML failed:", repr(e))
        # work_df.loc[txn_mask & work_df["subcategory"].isin(["Groceries","Snacks"]),
        #         "source"] = "STAGE 2"
        print("▶ Applying transaction categorization")
        work_df = categorize_transactions(work_df, txn_mask)
        print("✔ Categorization complete")


        # -------------------------------------------------
        # Clear enrichment for non-transactions
        # -------------------------------------------------
        non_txn = work_df["row_type"] != "TRANSACTION"
        work_df.loc[non_txn, [
            "category", "subcategory", "group",
            "confidence", "review", "source"
        ]] = ["", "", "", "", "", ""]

        # ---- clear Debit / Credit for non-transaction rows (SBI footer fix) ----
        if bank_name == "SBI Bank":
            non_txn_idx = work_df["row_type"] != "TRANSACTION"
            raw_df.loc[non_txn_idx, ["Debit", "Credit"]] = pd.NA

        # -------------------------------------------------
        # Merge back to RAW
        # -------------------------------------------------
        final_df = clean_raw_df_for_output(raw_df).copy()
        for col in ["category", "subcategory", "group", "confidence", "review", "source"]:
            final_df[col] = work_df[col].values

        # -------------------------------------------------
        # Write output
        # -------------------------------------------------
        base, ext = os.path.splitext(input_csv_path)
        output_path = f"{base}_updated{ext}"

        meta_df = raw_df.attrs.get("statement_meta_df")
        write_with_statement_meta(meta_df, final_df, output_path)

        print("✔ Output CSV written")
        return output_path
    except Exception as e:
        log_exception("PROCESS_CSV", e)
        raise