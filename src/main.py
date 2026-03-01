import os
import argparse
import logging
import sqlite3
import pandas as pd
from tqdm import tqdm

import extract_symbols
import fetch_historical_data
import fetch_fundamentals
import market_cap_filter
import trend_filter

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("ScreenerOrchestrator")

def export_results(db_path):
    logger.info("\n>>> SETTING UP EXPORT GENERATION <<<")
    try:
        conn = sqlite3.connect(db_path)
        
        query = """
            SELECT 
                f.Ticker,
                f.SharesOutstanding
            FROM final_screened_list p
            JOIN fundamentals f ON p.Ticker = f.Ticker
        """
        final_df = pd.read_sql_query(query, conn)
        
        if final_df.empty:
            logger.warning("Export aborted: No final scraped data found.")
            conn.close()
            return

        tickers_tuple = tuple(final_df['Ticker'].tolist())
        if len(tickers_tuple) == 1:
            tickers_clause = f"('{tickers_tuple[0]}')"
        else:
            tickers_clause = str(tickers_tuple)

        # Get the latest price (MAX Date)
        price_query = f"""
            SELECT Ticker, Close as Current_Price
            FROM historical_prices hp
            WHERE Ticker IN {tickers_clause}
            AND Date = (SELECT MAX(Date) FROM historical_prices hw WHERE hw.Ticker = hp.Ticker)
        """
        price_df = pd.read_sql_query(price_query, conn)
        conn.close()
        
        # Merge the two and calculate Cap
        merged = pd.merge(final_df, price_df, on='Ticker', how='left')
        merged['Current Market Cap (Crores INR)'] = (merged['SharesOutstanding'] * merged['Current_Price']) / 10_000_000
        
        output_df = merged[['Ticker', 'Current_Price', 'Current Market Cap (Crores INR)']].copy()
        output_df.rename(columns={'Current_Price': 'Current Price'}, inplace=True)
        output_df['Status'] = 'Passed all tests'
        
        script_dir = os.path.dirname(os.path.abspath(__file__))
        output_path = os.path.join(os.path.dirname(script_dir), "screened_results.csv")
        
        output_df.to_csv(output_path, index=False)
        logger.info(f"Beautifully formatted report exported successfully to: {output_path}")
        
        try:
            excel_path = output_path.replace('.csv', '.xlsx')
            output_df.to_excel(excel_path, index=False)
            logger.info(f"Excel report exported successfully to: {excel_path}")
        except Exception as e:
            logger.warning(f"Failed to generate excel file (ensure openpyxl is installed): {e}")

    except Exception as e:
        logger.error(f"Failed to generate export: {e}", exc_info=True)

def main():
    parser = argparse.ArgumentParser(description="Full execution of the Stock Screener Pipeline")
    parser.add_argument("--limit", type=int, default=None, help="Process only a limited number of top stocks (for testing)")
    parser.add_argument("--force-refresh", action="store_true", help="Clear cache and re-download fresh stock universe & prices")
    parser.add_argument("--threads", type=int, default=3, help="Max threads to use for network I/O")
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("STARTING NSE STOCK SCREENER PIPELINE (OPTIMIZED)")
    logger.info("=" * 60)
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(os.path.dirname(script_dir), "data")
    os.makedirs(data_dir, exist_ok=True)
    
    db_path = os.path.join(data_dir, "stock_screener.db")

    if args.force_refresh and os.path.exists(db_path):
        logger.warning("Force-refresh flag enabled. Clearing old database...")
        os.remove(db_path)

    try:
        # STEP 1: Extract Base Symbols
        logger.info("\n>>> STEP 1: EXTRACTING SYMBOLS <<<")
        raw_df = extract_symbols.fetch_nse_symbols()
        cleaned_df = extract_symbols.clean_and_format_symbols(raw_df)
        extract_symbols.save_to_database(cleaned_df, db_path)
        
        tickers = fetch_historical_data.fetch_tickers_from_db(db_path)
        if not tickers:
            logger.error("Pipeline halt: No tickers found after Step 1.")
            return

        if args.limit:
            logger.warning(f"Limiting execution to {args.limit} tickers as requested.")
            tickers = tickers[:args.limit]
            
        logger.info(f"Proceeding with {len(tickers)} tickers.")
        
        # STEP 2: Fetch 5-Year Historical Data
        logger.info("\n>>> STEP 2: FETCHING 5-YEAR HISTORICAL DATA <<<")
        # Ensure DB table is initialized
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
        
        # Already multithreaded implementation in module
        fetch_historical_data.fetch_and_save_historical_data(tickers, db_path, max_threads=args.threads)

        # STEP 3: Fetch Fundamentals
        logger.info("\n>>> STEP 3: FETCHING FUNDAMENTALS & EXTRA METRICS <<<")
        fetch_fundamentals.init_fundamentals_table(db_path)
        # Already multithreaded implementation in module
        fetch_fundamentals.fetch_and_save_fundamentals(tickers, db_path, max_threads=args.threads)

        # STEP 4: Market Cap Filter
        logger.info("\n>>> STEP 4: MARKET CAP FILTER (>10,000 CR) <<<")
        market_cap_filter.filter_market_cap(db_path)

        # STEP 5: Price Action & Trend Filter
        logger.info("\n>>> STEP 5: TREND FILTER (CONSISTENT UPTREND) <<<")
        trend_filter.apply_trend_filter(db_path)
        
        # FINAL STEP: Report Generation
        export_results(db_path)

        logger.info("=" * 60)
        logger.info("PIPELINE COMPLETED SUCCESSFULLY!")
        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"Pipeline crashed critically: {e}", exc_info=True)

if __name__ == "__main__":
    main()
