import sqlite3
import pandas as pd
import yfinance as yf
import time
import random
import logging
import os
import concurrent.futures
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

def _fetch_single_historical(ticker, start_date_str, end_date_str):
    """Helper function to fetch data for a single ticker to allow multi-threading."""
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(start=start_date_str, end=end_date_str)
        
        if not hist.empty:
            hist = hist[['Close']].copy()
            hist.reset_index(inplace=True)
            
            if pd.api.types.is_datetime64_any_dtype(hist['Date']):
                if hist['Date'].dt.tz is not None:
                    hist['Date'] = hist['Date'].dt.tz_convert(None)
                hist['Date'] = hist['Date'].dt.date.astype(str)
                
            hist['Ticker'] = ticker
            
            # Random delay inside thread to respect rate limits
            time.sleep(random.uniform(1.0, 3.0))
            return {"status": "success", "data": hist, "ticker": ticker}
        else:
            time.sleep(random.uniform(1.0, 2.0))
            return {"status": "empty", "data": None, "ticker": ticker}
            
    except Exception as e:
        logging.error(f"Failed to fetch data for {ticker}: {e}")
        time.sleep(random.uniform(1.0, 2.0))
        return {"status": "error", "data": None, "ticker": ticker}

def fetch_and_save_historical_data(tickers, db_path, batch_size=60, max_threads=3):
    conn = sqlite3.connect(db_path)
    conn.execute('PRAGMA journal_mode=WAL;')
    
    end_date = datetime.today()
    start_date = end_date - timedelta(days=5*365 + 15)
    start_date_str = start_date.strftime('%Y-%m-%d')
    end_date_str = end_date.strftime('%Y-%m-%d')
    
    total_tickers = len(tickers)
    processed = 0
    success_count = 0
    failed_count = 0
    
    for i in range(0, total_tickers, batch_size):
        batch = tickers[i:i+batch_size]
        batch_data = []
        
        logging.info(f"Processing batch {i//batch_size + 1}, tickers {i} to {min(i+batch_size, total_tickers)}")
        
        # Multi-threading the fetch process
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_threads) as executor:
            future_to_ticker = {executor.submit(_fetch_single_historical, ticker, start_date_str, end_date_str): ticker for ticker in batch}
            
            for future in concurrent.futures.as_completed(future_to_ticker):
                result = future.result()
                
                if result["status"] == "success":
                    batch_data.append(result["data"])
                    success_count += 1
                else:
                    if result["status"] == "empty":
                        logging.warning(f"No data found for {result['ticker']}")
                    failed_count += 1
                    
                processed += 1
                if processed % 15 == 0:
                    logging.info(f"Progress: {processed}/{total_tickers}")

        if batch_data:
            batch_df = pd.concat(batch_data, ignore_index=True)
            try:
                tickers_in_batch = batch_df['Ticker'].unique().tolist()
                placeholders = ','.join('?' * len(tickers_in_batch))
                conn.execute(f"DELETE FROM historical_prices WHERE Ticker IN ({placeholders})", tickers_in_batch)
                
                batch_df.to_sql('historical_prices', conn, if_exists='append', index=False)
                conn.commit()
                logging.info(f"Saved {len(batch_df)} historical price rows for batch.")
            except Exception as e:
                logging.error(f"Error saving batch to DB: {e}")

    conn.close()
    logging.info(f"Completed Day 2 Process! Expected: {total_tickers}, Success: {success_count}, Failed/No Data: {failed_count}")

def main():
    logging.info("Starting Day 2 (Multi-Threaded): Historical Data Fetching Engine")
    db_path = get_db_path()
    tickers = fetch_tickers_from_db(db_path)
    
    if not tickers:
        logging.error("No tickers found. Please run Day 1 extraction first.")
        return
    
    logging.info(f"Found {len(tickers)} tickers.")
    
    try:
        conn = sqlite3.connect(db_path)
        conn.execute('''
            CREATE TABLE IF NOT EXISTS historical_prices (
                Date TEXT,
                Close REAL,
                Ticker TEXT
            )
        ''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_ticker_date ON historical_prices(Ticker, Date)')
        conn.commit()
        conn.close()
    except Exception as e:
        logging.error(f"Error initializing DB table: {e}")
        return

    fetch_and_save_historical_data(tickers, db_path, max_threads=3)

if __name__ == "__main__":
    main()
