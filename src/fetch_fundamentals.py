import sqlite3
import yfinance as yf
import time
import random
import logging
import os
import pandas as pd
import numpy as np
import concurrent.futures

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
    # Added new columns for Sales, Dividend, and Tax metrics
    conn.execute('''
        CREATE TABLE IF NOT EXISTS fundamentals (
            Ticker TEXT PRIMARY KEY,
            SharesOutstanding REAL,
            CurrentPrice REAL,
            MarketCap REAL,
            SalesValue REAL,
            SalesPerc REAL,
            DividendValue REAL,
            DividendPerc REAL,
            TaxValue REAL,
            TaxPerc REAL
        )
    ''')
    conn.commit()
    conn.close()

def _fetch_single_fundamental(ticker):
    """Helper function to fetch fundamentals for a single ticker."""
    try:
        stock = yf.Ticker(ticker)
        
        # Primary attributes
        fast_info = stock.fast_info
        shares_outstanding = getattr(fast_info, 'shares', None)
        current_price = getattr(fast_info, 'last_price', None)
        
        info = stock.info
        
        if shares_outstanding is None or pd.isna(shares_outstanding) or current_price is None or pd.isna(current_price):
            shares_outstanding = info.get('sharesOutstanding', shares_outstanding)
            current_price = info.get('currentPrice', info.get('previousClose', current_price))
            
        if shares_outstanding and current_price and pd.notna(shares_outstanding) and pd.notna(current_price):
            market_cap = shares_outstanding * current_price
            
            # Additional Metrics Extraction
            sales_value = info.get('totalRevenue', None)
            sales_perc = info.get('revenueGrowth', None)
            
            dividend_value = info.get('dividendRate', None)
            dividend_perc = info.get('dividendYield', None)
            
            tax_value = None
            tax_perc = None
            
            # Attempt to extract Tax Provision from income statement (Requires heavier network load)
            try:
                income_stmt = stock.income_stmt
                if not income_stmt.empty:
                    # Get the most recent annual column
                    recent_annual = income_stmt.columns[0]
                    
                    if 'Tax Provision' in income_stmt.index and 'Pretax Income' in income_stmt.index:
                        tax_prov = income_stmt.loc['Tax Provision', recent_annual]
                        pretax_inc = income_stmt.loc['Pretax Income', recent_annual]
                        
                        if pd.notna(tax_prov):
                            tax_value = float(tax_prov)
                        if pd.notna(tax_prov) and pd.notna(pretax_inc) and pretax_inc != 0:
                            tax_perc = float(tax_prov / pretax_inc)
            except Exception as inner_e:
                logging.debug(f"Could not extract tax data for {ticker}: {inner_e}")
            
            # Random delay inside thread to respect rate limits
            time.sleep(random.uniform(0.5, 1.5))
            
            data = {
                'Ticker': ticker,
                'SharesOutstanding': float(shares_outstanding),
                'CurrentPrice': float(current_price),
                'MarketCap': float(market_cap),
                'SalesValue': float(sales_value) if sales_value else None,
                'SalesPerc': float(sales_perc) if sales_perc else None,
                'DividendValue': float(dividend_value) if dividend_value else None,
                'DividendPerc': float(dividend_perc) if dividend_perc else None,
                'TaxValue': tax_value,
                'TaxPerc': tax_perc
            }
            return {"status": "success", "data": data, "ticker": ticker}
        else:
            time.sleep(random.uniform(0.5, 1.5))
            return {"status": "skipped", "data": None, "ticker": ticker, "details": "Missing core data (Shares or Price)"}
            
    except Exception as e:
        logging.error(f"Failed to fetch fundamentals for {ticker}: {e}")
        time.sleep(random.uniform(0.5, 1.5))
        return {"status": "error", "data": None, "ticker": ticker, "details": str(e)}

def fetch_and_save_fundamentals(tickers, db_path, batch_size=60, max_threads=3):
    conn = sqlite3.connect(db_path)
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
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_threads) as executor:
            future_to_ticker = {executor.submit(_fetch_single_fundamental, ticker): ticker for ticker in batch}
            
            for future in concurrent.futures.as_completed(future_to_ticker):
                result = future.result()
                
                if result["status"] == "success":
                    batch_data.append(result["data"])
                    success_count += 1
                elif result["status"] == "skipped":
                    logging.debug(f"Skipped {result['ticker']}: {result['details']}")
                    skipped_count += 1
                else:
                    failed_count += 1
                    
                processed += 1
                if processed % 15 == 0:
                    logging.info(f"Progress: {processed}/{total_tickers}")

        if batch_data:
            try:
                cursor = conn.cursor()
                for record in batch_data:
                    cursor.execute('''
                        INSERT INTO fundamentals (Ticker, SharesOutstanding, CurrentPrice, MarketCap, 
                                                  SalesValue, SalesPerc, DividendValue, DividendPerc, TaxValue, TaxPerc)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(Ticker) DO UPDATE SET
                            SharesOutstanding=excluded.SharesOutstanding,
                            CurrentPrice=excluded.CurrentPrice,
                            MarketCap=excluded.MarketCap,
                            SalesValue=excluded.SalesValue,
                            SalesPerc=excluded.SalesPerc,
                            DividendValue=excluded.DividendValue,
                            DividendPerc=excluded.DividendPerc,
                            TaxValue=excluded.TaxValue,
                            TaxPerc=excluded.TaxPerc
                    ''', (
                        record['Ticker'], record['SharesOutstanding'], record['CurrentPrice'], record['MarketCap'],
                        record['SalesValue'], record['SalesPerc'], record['DividendValue'], record['DividendPerc'],
                        record['TaxValue'], record['TaxPerc']
                    ))
                conn.commit()
                logging.info(f"Saved {len(batch_data)} rows for batch.")
            except Exception as e:
                logging.error(f"Error saving batch to DB: {e}")

    conn.close()
    
    logging.info("\n" + "=" * 40)
    logging.info("FUNDAMENTAL DATA FETCH SUMMARY")
    logging.info(f"Total Tickers Processed: {total_tickers}")
    logging.info(f"Successfully Fetched:    {success_count}")
    logging.info(f"Skipped (Missing Data):  {skipped_count}")
    logging.info(f"Failed (Errors):         {failed_count}")
    logging.info("=" * 40 + "\n")

    return success_count, skipped_count, failed_count

def main():
    logging.info("Starting Day 3 (Multi-Threaded): Fundamental Data & Extra Metrics Engine")
    db_path = get_db_path()
    tickers = fetch_tickers_from_db(db_path)
    
    if not tickers:
        logging.error("No tickers found in DB.")
        return
        
    logging.info(f"Found {len(tickers)} tickers to process for fundamentals.")
    
    init_fundamentals_table(db_path)
    fetch_and_save_fundamentals(tickers, db_path, max_threads=3)

if __name__ == "__main__":
    main()
