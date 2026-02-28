import pandas as pd
import requests
import logging
import io
import sqlite3
import os

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

NSE_EQUITY_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
DB_PATH = "../data/stock_screener.db"

def fetch_nse_symbols():
    """Fetches the official master list of NSE stocks."""
    logging.info(f"Fetching NSE symbols from {NSE_EQUITY_URL}...")
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Accept': 'text/csv'
    }
    
    try:
        response = requests.get(NSE_EQUITY_URL, headers=headers, timeout=15)
        response.raise_for_status() # Raise exception for bad status codes
        
        # Read the CSV content directly into a pandas DataFrame
        df = pd.read_csv(io.StringIO(response.text))
        logging.info(f"Successfully fetched master list with {len(df)} records.")
        return df
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to fetch data from NSE. Error: {e}")
        return None
    except Exception as e:
        logging.error(f"An error occurred while processing the CSV: {e}")
        return None

def clean_and_format_symbols(df):
    """Extracts 'SYMBOL' column and appends '.NS' suffix."""
    if df is None or 'SYMBOL' not in df.columns:
        logging.error("Invalid DataFrame or 'SYMBOL' column missing.")
        return None
    
    logging.info("Cleaning and formatting symbols...")
    # Extract SYMBOL and strip whitespace
    symbols = df['SYMBOL'].astype(str).str.strip()
    
    # Append .NS suffix for Yahoo Finance
    yahoo_tickers = symbols + ".NS"
    
    # Create a new dataframe with just the tickers
    cleaned_df = pd.DataFrame({'Ticker': yahoo_tickers})
    logging.info(f"Formatted {len(cleaned_df)} tickers.")
    return cleaned_df

def save_to_database(df, db_path):
    """Saves the cleaned tickers to a local SQLite database."""
    if df is None or df.empty:
        logging.warning("No data to save to database.")
        return
        
    logging.info(f"Saving tickers to database at {db_path}...")
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    try:
        # Connect to SQLite database (creates it if it doesn't exist)
        conn = sqlite3.connect(db_path)
        
        # Save dataframe to a table named 'tickers'. Replace if exists.
        df.to_sql('tickers', conn, if_exists='replace', index=False)
        
        logging.info("Successfully saved tickers to database.")
    except Exception as e:
        logging.error(f"Failed to save to database. Error: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

def main():
    """Main execution orchestrator for Day 1."""
    logging.info("Starting Day 1: Project Setup & Symbol Extraction")
    
    # Define absolute path for database correctly relative to this script
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_abs_path = os.path.join(os.path.dirname(script_dir), "data", "stock_screener.db")
    
    # 1. Fetch
    raw_df = fetch_nse_symbols()
    
    # 2. Clean
    cleaned_df = clean_and_format_symbols(raw_df)
    
    # 3. Save
    save_to_database(cleaned_df, db_abs_path)
    
    logging.info("Day 1 process completed.")

if __name__ == "__main__":
    main()
