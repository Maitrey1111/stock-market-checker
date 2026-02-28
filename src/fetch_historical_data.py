import sqlite3
import pandas as pd
import yfinance as yf
import time
import random
import logging
import os
from datetime import datetime, timedelta

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def get_db_path():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(script_dir), "data", "stock_screener.db")

def fetch_tickers_from_db(db_path):
    try:
        conn = sqlite3.connect(db_path)
        df = pd.read_sql_query("SELECT Ticker FROM tickers", conn)
        conn.close()
        return df['Ticker'].tolist()
    except Exception as e:
        logging.error(f"Error fetching tickers from DB: {e}")
        return []

def fetch_and_save_historical_data(tickers, db_path, batch_size=50):
    conn = sqlite3.connect(db_path)
    
    # Enable Write-Ahead Logging for better concurrent performance
    conn.execute('PRAGMA journal_mode=WAL;')
    
    # Let's clean the table in case of incomplete previous run? Actually, keeping it as append.
    # To avoid duplicates, we could UPSERT but for time series it might be tricky.
    # Appending is fine if table is clean or we can handle it later, or we can use pd.to_sql with append, but it won't check duplicates.
    # It's better to process ones that are not already in DB, or just overwrite. The requirement says:
    # "schema/structure should easily allow querying the closing price history"
    # We will just append for now, but to be safe, if we rerun the script over all tickers, we might get duplicates.
    # We can delete existing historical prices for the tickers we are about to process.
    
    end_date = datetime.today()
    start_date = end_date - timedelta(days=5*365 + 15) # slightly more than 5 years to ensure full 5-year coverage
    
    total_tickers = len(tickers)
    processed = 0
    success_count = 0
    failed_count = 0
    
    for i in range(0, total_tickers, batch_size):
        batch = tickers[i:i+batch_size]
        batch_data = []
        
        logging.info(f"Processing batch {i//batch_size + 1}, tickers {i} to {min(i+batch_size, total_tickers)}")
        
        for ticker in batch:
            try:
                stock = yf.Ticker(ticker)
                hist = stock.history(start=start_date.strftime('%Y-%m-%d'), end=end_date.strftime('%Y-%m-%d'))
                
                if not hist.empty:
                    # Keep only Close prices
                    hist = hist[['Close']].copy()
                    hist.reset_index(inplace=True)
                    
                    # Convert index to a naive date string
                    # Some data may have tz-aware datetimes
                    if pd.api.types.is_datetime64_any_dtype(hist['Date']):
                        if hist['Date'].dt.tz is not None:
                            hist['Date'] = hist['Date'].dt.tz_convert(None)
                        hist['Date'] = hist['Date'].dt.date.astype(str)
                        
                    hist['Ticker'] = ticker
                    batch_data.append(hist)
                    success_count += 1
                else:
                    logging.warning(f"No data found for {ticker}")
                    failed_count += 1
                
            except Exception as e:
                logging.error(f"Failed to fetch data for {ticker}: {e}")
                failed_count += 1
            
            # Random delay between 1 to 3 seconds to avoid rate limits
            time.sleep(random.uniform(1.0, 3.0))
            
            processed += 1
            if processed % 10 == 0:
                logging.info(f"Progress: {processed}/{total_tickers}")

        if batch_data:
            # Combine all data in this batch
            batch_df = pd.concat(batch_data, ignore_index=True)
            try:
                # Remove old data for the tickers in this batch to avoid duplicates upon rerun
                tickers_in_batch = batch_df['Ticker'].unique().tolist()
                placeholders = ','.join('?' * len(tickers_in_batch))
                conn.execute(f"DELETE FROM historical_prices WHERE Ticker IN ({placeholders})", tickers_in_batch)
                
                # Append new data to database
                batch_df.to_sql('historical_prices', conn, if_exists='append', index=False)
                conn.commit()
                logging.info(f"Saved {len(batch_df)} historical price rows for batch.")
            except Exception as e:
                logging.error(f"Error saving batch to DB: {e}")

    conn.close()
    logging.info(f"Completed Day 2 Process! Expected: {total_tickers}, Success: {success_count}, Failed/No Data: {failed_count}")

def main():
    logging.info("Starting Day 2: Historical Data Fetching Engine")
    db_path = get_db_path()
    tickers = fetch_tickers_from_db(db_path)
    
    if not tickers:
        logging.error("No tickers found. Please run Day 1 extraction first.")
        return
    
    logging.info(f"Found {len(tickers)} tickers.")
    
    # Initialize the database table
    try:
        conn = sqlite3.connect(db_path)
        conn.execute('''
            CREATE TABLE IF NOT EXISTS historical_prices (
                Date TEXT,
                Close REAL,
                Ticker TEXT
            )
        ''')
        # Create an index to make queries efficient
        conn.execute('CREATE INDEX IF NOT EXISTS idx_ticker_date ON historical_prices(Ticker, Date)')
        conn.commit()
        conn.close()
    except Exception as e:
        logging.error(f"Error initializing DB table: {e}")
        return

    # Call the fetching logic
    fetch_and_save_historical_data(tickers, db_path)

if __name__ == "__main__":
    main()
