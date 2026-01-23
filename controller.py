from os import path
from statement_ingestion_core.ingest import parse_to_canonical
from bank_statement_processor.processor import process_csv
from statement_ingestion_core.bank_parser import parse_bank_csv
from statement_ingestion_core.ingest import ingest_statement

def run(file_path, bank_name):
    """
    Orchestrates:
    1. Bank-specific validation & parsing
    2. Rule-based enrichment
    """

    # Step 1: Validate & parse bank statement
    # If wrong bank / format → ValueError raised here
    print("▶ Starting processing")
    df = parse_bank_csv(file_path, bank_name)
    print("✔ Bank parser completed")
    
    result = ingest_statement(file_path, bank_name)
    try: 
        output_path = process_csv(
            raw_df=result.raw_df,
            canon_df=result.canonical_df,
            input_csv_path=file_path
        )
    except Exception as e:
        print(f"❌ Processing failed: {e}")
        raise e
    
        
    print("✔ Processing completed")
    return output_path
