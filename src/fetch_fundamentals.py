import sqlite3
import yfinance as yf
import time
import random
import logging
import os
import pandas as pd
import numpy as np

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

def init_fundamentals_table(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS fundamentals (
            Ticker TEXT PRIMARY KEY,
            SharesOutstanding REAL,
            CurrentPrice REAL,
            MarketCap REAL
        )
    ''')
    conn.commit()
    conn.close()

def fetch_and_save_fundamentals(tickers, db_path, batch_size=50):
    conn = sqlite3.connect(db_path)
    # Enable WAL for better concurrency
    conn.execute('PRAGMA journal_mode=WAL;')
    
    total_tickers = len(tickers)
    processed = 0
    success_count = 0
    failed_count = 0
    skipped_count = 0
    
    for i in range(0, total_tickers, batch_size):
        batch = tickers[i:i+batch_size]
        batch_data = []
        
        logging.info(f"Processing fundamental batch {i//batch_size + 1}, tickers {i} to {min(i+batch_size, total_tickers)}")
        
        for ticker in batch:
            try:
                stock = yf.Ticker(ticker)
                
                # We prioritize fast_info to save time and API calls
                fast_info = stock.fast_info
                shares_outstanding = getattr(fast_info, 'shares', None)
                current_price = getattr(fast_info, 'last_price', None)
                
                # Missing or NaN values? Let's fallback to info
                if shares_outstanding is None or pd.isna(shares_outstanding) or current_price is None or pd.isna(current_price):
                    info = stock.info
                    shares_outstanding = info.get('sharesOutstanding', shares_outstanding)
                    current_price = info.get('currentPrice', info.get('previousClose', current_price))
                
                if shares_outstanding and current_price and pd.notna(shares_outstanding) and pd.notna(current_price):
                    market_cap = shares_outstanding * current_price
                    batch_data.append({
                        'Ticker': ticker,
                        'SharesOutstanding': float(shares_outstanding),
                        'CurrentPrice': float(current_price),
                        'MarketCap': float(market_cap)
                    })
                    success_count += 1
                else:
                    logging.warning(f"Missing fundamental data for {ticker}. Shares: {shares_outstanding}, Price: {current_price}")
                    skipped_count += 1
                    
            except Exception as e:
                logging.error(f"Failed to fetch fundamentals for {ticker}: {e}")
                failed_count += 1
                
            # Random delay 0.5 to 1.5s (fast_info is lighter but we still want to avoid bans)
            time.sleep(random.uniform(0.5, 1.5))
            
            processed += 1
            if processed % 10 == 0:
                logging.info(f"Progress: {processed}/{total_tickers}")

        if batch_data:
            try:
                # Manual UPSERT because SQLite REPLACE depends on Primary Key
                # and doesn't play perfectly with standard pd.to_sql out of the box
                cursor = conn.cursor()
                for record in batch_data:
                    cursor.execute('''
                        INSERT INTO fundamentals (Ticker, SharesOutstanding, CurrentPrice, MarketCap)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(Ticker) DO UPDATE SET
                            SharesOutstanding=excluded.SharesOutstanding,
                            CurrentPrice=excluded.CurrentPrice,
                            MarketCap=excluded.MarketCap
                    ''', (record['Ticker'], record['SharesOutstanding'], record['CurrentPrice'], record['MarketCap']))
                conn.commit()
                logging.info(f"Saved {len(batch_data)} rows for batch.")
            except Exception as e:
                logging.error(f"Error saving batch to DB: {e}")

    conn.close()
    
    # Print summary logging table
    logging.info("\n" + "=" * 40)
    logging.info("FUNDAMENTAL DATA FETCH SUMMARY")
    logging.info(f"Total Tickers Processed: {total_tickers}")
    logging.info(f"Successfully Fetched:    {success_count}")
    logging.info(f"Skipped (Missing Data):  {skipped_count}")
    logging.info(f"Failed (Errors):         {failed_count}")
    logging.info("=" * 40 + "\n")

    return success_count, skipped_count, failed_count

def main():
    logging.info("Starting Day 3: Fundamental Data & Outstanding Shares Fetch Engine")
    db_path = get_db_path()
    tickers = fetch_tickers_from_db(db_path)
    
    if not tickers:
        logging.error("No tickers found in DB.")
        return
        
    logging.info(f"Found {len(tickers)} tickers to process for fundamentals.")
    
    # Initialize the fundamentals table
    init_fundamentals_table(db_path)
    
    # Call the fetching logic
    fetch_and_save_fundamentals(tickers, db_path)

if __name__ == "__main__":
    main()
