import os
import sys
import logging

import extract_symbols
import fetch_historical_data
import fetch_fundamentals

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("GlobalRunner")

def main():
    logger.info("=" * 50)
    logger.info("STARTING NSE STOCK SCREENER PIPELINE")
    logger.info("=" * 50)
    
    # Ensure data directory exists
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(os.path.dirname(script_dir), "data")
    os.makedirs(data_dir, exist_ok=True)
    
    db_path = os.path.join(data_dir, "stock_screener.db")
    
    try:
        # Step 1: Extract Base Symbols
        logger.info("\n>>> STEP 1: EXTRACTING SYMBOLS <<<")
        raw_df = extract_symbols.fetch_nse_symbols()
        cleaned_df = extract_symbols.clean_and_format_symbols(raw_df)
        extract_symbols.save_to_database(cleaned_df, db_path)
        
        # Determine how many tickers to process
        tickers = fetch_historical_data.fetch_tickers_from_db(db_path)
        if not tickers:
            logger.error("Pipeline halt: No tickers found after Step 1.")
            return
            
        logger.info(f"Loaded {len(tickers)} tickers for subsequent processing.")
        
        # Testing mode: Set to True to only run on 5 tickers
        TEST_MODE = False
        if TEST_MODE:
            logger.warning("TEST_MODE IS ENABLED. Only processing 5 tickers.")
            tickers = tickers[:5]
        
        # Step 2: Fetch Historical Data
        logger.info("\n>>> STEP 2: FETCHING 5-YEAR HISTORICAL DATA <<<")
        # Ensure DB table is initialized
        conn = fetch_historical_data.sqlite3.connect(db_path)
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
        
        # We process in threads inside the function
        fetch_historical_data.fetch_and_save_historical_data(tickers, db_path, max_threads=3)
        
        # Step 3: Fetch Fundamentals & Extra Metrics
        logger.info("\n>>> STEP 3: FETCHING FUNDAMENTALS & EXTRA METRICS <<<")
        fetch_fundamentals.init_fundamentals_table(db_path)
        fetch_fundamentals.fetch_and_save_fundamentals(tickers, db_path, max_threads=3)
        
        logger.info("=" * 50)
        logger.info("PIPELINE COMPLETED SUCCESSFULLY")
        logger.info("=" * 50)

    except Exception as e:
        logger.error(f"Pipeline failed due to: {e}", exc_info=True)

if __name__ == "__main__":
    main()
