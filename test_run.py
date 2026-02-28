import sys
import os
import logging
import sqlite3
import pandas as pd

sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))
from fetch_historical_data import fetch_tickers_from_db, get_db_path, fetch_and_save_historical_data
from fetch_fundamentals import fetch_and_save_fundamentals, init_fundamentals_table

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def test_run():
    db_path = get_db_path()
    tickers = fetch_tickers_from_db(db_path)
    
    if not tickers:
        print("No tickers found.")
        return
        
    test_tickers = tickers[:5] # Test with 5 tickers
    print(f"Running test on 5 tickers: {test_tickers}")
    
    print("\n--- Testing Historical Data Fetch ---")
    conn = sqlite3.connect(db_path)
    conn.execute('''CREATE TABLE IF NOT EXISTS historical_prices (Date TEXT, Close REAL, Ticker TEXT)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_ticker_date ON historical_prices(Ticker, Date)')
    conn.commit()
    conn.close()
    fetch_and_save_historical_data(test_tickers, db_path, batch_size=5)
    
    print("\n--- Testing Fundamentals Fetch ---")
    init_fundamentals_table(db_path)
    fetch_and_save_fundamentals(test_tickers, db_path, batch_size=5)
    
    print("\n--- Data Summary in Database ---")
    conn = sqlite3.connect(db_path)
    
    hist_count = pd.read_sql_query(f"SELECT COUNT(*) as count FROM historical_prices WHERE Ticker IN ({','.join(['?']*len(test_tickers))})", conn, params=test_tickers)
    print(f"Historical Price Rows fetched for test tickers: {hist_count['count'][0]}")
    
    hist_sample = pd.read_sql_query(f"SELECT * FROM historical_prices WHERE Ticker = ? LIMIT 3", conn, params=(test_tickers[0],))
    print("\nSample Historical Data:")
    print(hist_sample)
    
    fund_sample = pd.read_sql_query(f"SELECT * FROM fundamentals WHERE Ticker IN ({','.join(['?']*len(test_tickers))})", conn, params=test_tickers)
    print("\nSample Fundamental Data:")
    print(fund_sample)
    
    conn.close()

if __name__ == '__main__':
    test_run()
