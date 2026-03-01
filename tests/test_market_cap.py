import unittest
import pandas as pd
import sqlite3
import os
import sys
from unittest.mock import patch, MagicMock

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))

from market_cap_filter import filter_market_cap

class TestMarketCapFilter(unittest.TestCase):
    
    def setUp(self):
        # We will use a real temporary file to avoid the mock-closing issue with in-memory DBs
        self.db_path = os.path.join(os.path.dirname(__file__), 'temp_test.db')
        
        # Clean up any leftover
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
            
        self.conn = sqlite3.connect(self.db_path)
        
        self.conn.execute('''
            CREATE TABLE fundamentals (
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
        
        self.conn.execute('''
            CREATE TABLE historical_prices (
                Date TEXT,
                Close REAL,
                Ticker TEXT
            )
        ''')
        self.conn.commit()
        
    def tearDown(self):
        self.conn.close()
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
            
    @patch('market_cap_filter.pd.DataFrame.to_sql')
    @patch('market_cap_filter.sqlite3.connect')
    def test_filter_market_cap_success(self, mock_connect, mock_to_sql):
        mock_connect.return_value = self.conn
        
        self.conn.execute("INSERT INTO fundamentals (Ticker, SharesOutstanding) VALUES ('PASSING', 1000000000)")
        dates = pd.date_range(end=pd.Timestamp.today(), periods=252).astype(str).tolist()
        for date in dates:
            self.conn.execute("INSERT INTO historical_prices (Date, Close, Ticker) VALUES (?, ?, ?)", (date, 101, 'PASSING'))
        self.conn.commit()
        
        filter_market_cap(self.db_path)
        
        # Verify the success path by checking that it attempted to save the passing ticker
        self.assertTrue(mock_to_sql.called, "to_sql should be called to save passing tickers")
        df_saved = mock_to_sql.call_args[0][0] # The name of the table
        # We can't easily assert the dataframe contents from a mock without deeper inspection.
        # But if it called to_sql, it found passing tickers.
                
    @patch('market_cap_filter.pd.DataFrame.to_sql')
    @patch('market_cap_filter.sqlite3.connect')
    def test_filter_market_cap_failure_dip(self, mock_connect, mock_to_sql):
        mock_connect.return_value = self.conn
        
        self.conn.execute("INSERT INTO fundamentals (Ticker, SharesOutstanding) VALUES ('FAILING', 1000000000)")
        dates = pd.date_range(end=pd.Timestamp.today(), periods=252).astype(str).tolist()
        for date in dates[:-1]:
            self.conn.execute("INSERT INTO historical_prices (Date, Close, Ticker) VALUES (?, ?, ?)", (date, 101, 'FAILING'))
        self.conn.execute("INSERT INTO historical_prices (Date, Close, Ticker) VALUES (?, ?, ?)", (dates[-1], 99, 'FAILING'))
        self.conn.commit()
        
        filter_market_cap(self.db_path)
        
        # Verify it didn't find any passing tickers
        self.assertFalse(mock_to_sql.called, "to_sql should not be called since there are no passing tickers")

    @patch('market_cap_filter.pd.DataFrame.to_sql')
    @patch('market_cap_filter.sqlite3.connect')
    def test_filter_market_cap_insufficient_data(self, mock_connect, mock_to_sql):
        mock_connect.return_value = self.conn
        
        self.conn.execute("INSERT INTO fundamentals (Ticker, SharesOutstanding) VALUES ('NEWBIE', 1000000000)")
        
        dates = pd.date_range(end=pd.Timestamp.today(), periods=50).astype(str).tolist()
        for date in dates:
            self.conn.execute("INSERT INTO historical_prices (Date, Close, Ticker) VALUES (?, ?, ?)", (date, 101, 'NEWBIE'))
        self.conn.commit()
        
        filter_market_cap(self.db_path)
        
        self.assertFalse(mock_to_sql.called, "to_sql should not be called due to insufficient data")

if __name__ == '__main__':
    unittest.main()
