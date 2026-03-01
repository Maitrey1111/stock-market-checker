import sqlite3
import pandas as pd
import logging
import os
import numpy as np
from scipy.stats import linregress

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("TrendFilter")

def get_db_path():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(script_dir), "data", "stock_screener.db")

def check_uptrend(ticker_history):
    """
    Applies linear regression on the closing prices.
    Returns True if slope > 0 and R-squared > 0.3.
    This effectively represents a consistent macro up-trend, filtering out volatile noise while
    rewarding structurally rising stocks.
    """
    try:
        # Require at least 2 years (~500 days) of trading history to compute a meaningful 5-year trend
        if len(ticker_history) < 500:
            return False, 0.0

        y = ticker_history['Close'].values
        x = np.arange(len(y))

        slope, intercept, r_value, p_value, std_err = linregress(x, y)
        r_squared = r_value ** 2

        # A slope strictly greater than 0 ensures it's going up.
        # An R-squared above 0.3 ensures there's a somewhat consistent directional trend
        is_uptrend = (slope > 0) and (r_squared > 0.3)
        return is_uptrend, r_squared

    except Exception as e:
        logger.error(f"Error computing trend: {e}")
        return False, 0.0

def apply_trend_filter(db_path):
    logger.info("Starting Day 5: Execution of Price Action / Trend Filter")
    
    conn = sqlite3.connect(db_path)
    
    try:
        filtered_df = pd.read_sql_query("SELECT Ticker FROM filtered_market_cap", conn)
        valid_tickers = filtered_df['Ticker'].tolist()
    except Exception as e:
        logger.error(f"Failed to fetch from filtered_market_cap table: {e}. Run Day 4 script first.")
        conn.close()
        return []

    if not valid_tickers:
        logger.warning("No tickers made it past the Market Cap filter.")
        conn.close()
        return []

    logger.info(f"Loaded {len(valid_tickers)} tickers that passed the market cap requirement.")
    
    try:
        # Load all history for valid tickers to perform 5-year trend check
        placeholders = ','.join('?' * len(valid_tickers))
        hist_df = pd.read_sql_query(f"SELECT Date, Close, Ticker FROM historical_prices WHERE Ticker IN ({placeholders})", conn, params=valid_tickers)
    except Exception as e:
        logger.error(f"Failed to fetch historical prices: {e}")
        conn.close()
        return []

    if hist_df.empty:
        logger.warning("Historical data is empty.")
        conn.close()
        return []

    hist_df['Date'] = pd.to_datetime(hist_df['Date'])
    hist_df.sort_values(by=['Ticker', 'Date'], inplace=True)

    passing_tickers = []
    
    from tqdm import tqdm
    for ticker in tqdm(valid_tickers, desc="Analyzing 5-Year Trends"):
        ticker_data = hist_df[hist_df['Ticker'] == ticker]
        is_uptrend, r_sq = check_uptrend(ticker_data)
        
        if is_uptrend:
            passing_tickers.append(ticker)

    logger.info(f"Trend Analysis Complete. {len(passing_tickers)} tickers passed the Trend Filter.")
    
    # Save the strictly filtered tickers to final_screened_list table
    if passing_tickers:
        try:
            passing_df = pd.DataFrame({'Ticker': passing_tickers})
            passing_df.to_sql('final_screened_list', conn, if_exists='replace', index=False)
            logger.info(f"Saved {len(passing_tickers)} qualifying tickers to 'final_screened_list' table.")
        except Exception as e:
            logger.error(f"Failed to save final results: {e}")
    else:
        logger.warning("Zero tickers passed the trend filter.")

    conn.commit()
    conn.close()
    
    return passing_tickers

if __name__ == "__main__":
    db_path = get_db_path()
    apply_trend_filter(db_path)
