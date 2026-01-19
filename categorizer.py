# categorizer.py
import pandas as pd

from txn_categorizer_core.rules_engine import apply_rules
from txn_categorizer_core.ml.ml_predictor import apply_ml
from txn_categorizer_core.schema import assert_canonical

def categorize_transactions(work_df: pd.DataFrame, txn_mask: pd.Series) -> pd.DataFrame:
    """
    Pure categorization logic.
    Assumes canonical schema.
    No file I/O, no bank logic.
    """
    assert_canonical(work_df)
    
    df = work_df.copy()

    # -------------------------
    # STAGE 1: RULES
    # -------------------------
    df.loc[txn_mask] = apply_rules(df.loc[txn_mask])
    df.loc[txn_mask, "source"] = "STAGE 1"

    # -------------------------
    # STAGE 2: ML
    # -------------------------
    try:
        df.loc[txn_mask] = apply_ml(df.loc[txn_mask])
        df.loc[
            txn_mask & df["subcategory"].isin(["Groceries", "Snacks"]),
            "source"
        ] = "STAGE 2"
    except Exception:
        # ML failure must not break pipeline
        pass

    return df
