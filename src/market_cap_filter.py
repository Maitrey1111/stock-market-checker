import sqlite3
import pandas as pd
import logging
import os
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("MarketCapFilter")

# The Threshold: ₹10,000 Crores
# 1 Crore = 10,000,000 (10^7)
# 10,000 Crores = 10,000 * 10,000,000 = 100,000,000,000 (100 Billion INR)
MARKET_CAP_THRESHOLD = 100_000_000_000

TRADING_DAYS_IN_YEAR = 252

def get_db_path():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(script_dir), "data", "stock_screener.db")

def filter_market_cap(db_path):
    logger.info("Starting Day 4: Execution of Market Capitalization Filter")
    logger.info(f"Target Threshold: ₹{MARKET_CAP_THRESHOLD:,.0f} (₹10,000 Crores)")
    logger.info(f"Review Period: Minimum Trailing {TRADING_DAYS_IN_YEAR} Trading Days")
    
    conn = sqlite3.connect(db_path)
    
    # 1. Fetch current shares outstanding for all tickers
    try:
        fundamentals_df = pd.read_sql_query(
            "SELECT Ticker, SharesOutstanding FROM fundamentals WHERE SharesOutstanding IS NOT NULL", 
            conn
        )
    except Exception as e:
        logger.error(f"Failed to fetch from fundamentals table: {e}")
        conn.close()
        return

    if fundamentals_df.empty:
        logger.warning("No fundamental data available. Run Day 3 scripts first.")
        conn.close()
        return
        
    # Convert to a dictionary for extremely fast mapping
    shares_dict = fundamentals_df.set_index('Ticker')['SharesOutstanding'].to_dict()
    logger.info(f"Loaded fundamental share data for {len(shares_dict)} tickers.")
    
    # 2. Fetch historical prices
    logger.info("Loading Historical Price Data from Database...")
    try:
        # Load the whole table. For huge databases, chunking might be needed, 
        # but 5 years * 2000 stocks * 2 columns is easily handled by pandas in memory.
        hist_df = pd.read_sql_query("SELECT Date, Close, Ticker FROM historical_prices", conn)
    except Exception as e:
        logger.error(f"Failed to fetch historical prices: {e}")
        conn.close()
        return
        
    if hist_df.empty:
        logger.warning("No historical data available. Run Day 2 scripts first.")
        conn.close()
        return
        
    hist_df['Date'] = pd.to_datetime(hist_df['Date'])
    hist_df.sort_values(by=['Ticker', 'Date'], inplace=True)
    
    # We only care about the last 252 trading days for each ticker
    # We group by Ticker and take the tail(252)
    logger.info(f"Slicing historical data to the last {TRADING_DAYS_IN_YEAR} trading days per ticker...")
    recent_hist_df = hist_df.groupby('Ticker').tail(TRADING_DAYS_IN_YEAR).copy()
    
    passing_tickers = []
    failed_tickers = 0
    skipped_tickers = 0
    
    # 3. Process every ticker and its trailing history
    unique_tickers = recent_hist_df['Ticker'].unique()
    total_tickers = len(unique_tickers)
    
    logger.info(f"Analyzing trailing market caps for {total_tickers} active tickers...")
    
    for ticker in unique_tickers:
        if ticker not in shares_dict:
            skipped_tickers += 1
            continue
            
        ticker_shares = shares_dict[ticker]
        ticker_history = recent_hist_df[recent_hist_df['Ticker'] == ticker]
        
        # If the stock has been listed less than a year, we might only have e.g. 50 days of data.
        # The prompt says: "consistently above ₹10,000 Crores for the entire duration of the last 1 year".
        # This implies we must have roughly ~1 year of data.
        if len(ticker_history) < (TRADING_DAYS_IN_YEAR * 0.9): 
            # If we don't even have 90% of a year of trading data, it's newly listed or missing heavily. Drop it.
            failed_tickers += 1
            continue
            
        # Vectorized calculation of daily historical market cap
        daily_market_caps = ticker_history['Close'] * ticker_shares
        
        # The Filter Condition: ALL days must be strictly > MARKET_CAP_THRESHOLD
        if (daily_market_caps >= MARKET_CAP_THRESHOLD).all():
            passing_tickers.append(ticker)
        else:
            failed_tickers += 1

    logger.info(f"Analysis Complete.")
    logger.info(f"Passed Filter: {len(passing_tickers)} Tickers")
    logger.info(f"Failed Filter: {failed_tickers} Tickers")
    logger.info(f"Skipped (No Share Data): {skipped_tickers} Tickers")
    
    # 4. Save passing tickers to a new table
    if passing_tickers:
        passing_df = pd.DataFrame({'Ticker': passing_tickers})
        passing_df.to_sql('filtered_market_cap', conn, if_exists='replace', index=False)
        logger.info(f"Saved {len(passing_tickers)} qualifying tickers to 'filtered_market_cap' table.")
    else:
        logger.warning("Zero tickers passed the 10,000 Crore barrier.")
        
    conn.commit()
    conn.close()

if __name__ == "__main__":
    db_path = get_db_path()
    filter_market_cap(db_path)
