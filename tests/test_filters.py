import unittest
import pandas as pd
import numpy as np
import os
import sys

# Add src to path so we can import the modules
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))

from trend_filter import check_uptrend

class TestFilters(unittest.TestCase):
    
    def test_check_uptrend_perfect_line(self):
        """Test that a perfectly linearly increasing stock prices passes the trend filter."""
        # Create 500 days of strictly increasing prices (e.g., y = 2x + 10)
        days = 500
        y = [2 * x + 10 for x in range(days)]
        df = pd.DataFrame({'Close': y})
        
        is_uptrend, r_sq = check_uptrend(df)
        
        self.assertTrue(is_uptrend, "A perfect linear uptrend should pass.")
        self.assertGreater(r_sq, 0.99, "A perfect linear uptrend should have R^2 near 1.0.")
        
    def test_check_uptrend_downtrend(self):
        """Test that a stock in a downtrend fails the filter."""
        # Create 500 days of strictly decreasing prices (e.g., y = -2x + 1000)
        days = 500
        y = [-2 * x + 1000 for x in range(days)]
        df = pd.DataFrame({'Close': y})
        
        is_uptrend, r_sq = check_uptrend(df)
        
        self.assertFalse(is_uptrend, "A downtrend should fail.")
        # Note: R^2 could be high for a perfect downtrend, but slope is < 0 so it fails.
        
    def test_check_uptrend_flat_noisy(self):
        """Test that a flat, noisy stock fails because R^2 will be too low."""
        # Create 500 days of prices oscillating around 100
        days = 500
        # Set seed for deterministic test
        np.random.seed(42)
        y = 100 + np.random.normal(0, 10, days)
        df = pd.DataFrame({'Close': y})
        
        is_uptrend, r_sq = check_uptrend(df)
        
        self.assertFalse(is_uptrend, "A flat noisy trend should fail.")
        self.assertLess(r_sq, 0.3, "A flat noisy trend should have low R^2.")
        
    def test_check_uptrend_insufficient_data(self):
        """Test that less than 500 days of data returns False."""
        df = pd.DataFrame({'Close': [100, 101, 102]}) # Only 3 days
        
        is_uptrend, r_sq = check_uptrend(df)
        self.assertFalse(is_uptrend, "Insufficient data should fail the filter.")

if __name__ == '__main__':
    unittest.main()
