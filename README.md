# 📈 NSE Stock Market Checker

A robust Python-based screener designed to filter all stocks listed on the National Stock Exchange (NSE) of India based on strict fundamental and technical criteria. This tool automates the process of identifying high-quality, consistently performing companies by analyzing historical market capitalization and long-term price action.

---

## 🚀 Project Objective
The application fetches, processes, and analyzes data for ~2,000+ NSE-listed equities to identify stocks that meet the following custom conditions:
1. **Market Capitalization:** Must consistently maintain a market cap above **₹10,000 Crores** for at least the last 1 year.
2. **Price Action:** Must demonstrate a **consistent up-trend** over the last 5 years.

This automation drastically reduces the manual effort required by fundamental and technical traders to build high-conviction watchlists.

---

## 🛠️ Tech Stack & Architecture
- **Language:** Python 3.10+
- **Data Processing:** `pandas`, `numpy`
- **Data Acquisition:** `requests`, `yfinance`
- **Local Storage:** `sqlite3` (Caching to optimize speeds and prevent redundant API calls).

### Workflow:
1. **Symbol Extraction:** Securely downloads the official Master List of equities from the NSE Archives (`EQUITY_L.csv`).
2. **Historical Data:** Iteratively fetches 5 years of daily closing prices via Yahoo Finance.
3. **Fundamental Data:** Fetches up-to-date Outstanding Shares and Current Prices to compute dynamic Market Caps.
4. **Analysis & Filtering:** Runs algorithmic checks (e.g., trailing 252-day market cap checks and 5-year linear regression slope checks).

---

## 💻 Setup and Execution

To run this screener locally, follow these steps:

### 1. Prerequisites
Ensure you have Python 3.10+ and Git installed on your system.

### 2. Clone the Repository
```bash
git clone https://github.com/Maitrey1111/stock-market-checker.git
cd stock-market-checker
```

### 3. Setup Virtual Environment
It is highly recommended to use a virtual environment.
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS/Linux
python3 -m venv venv
source venv/bin/activate
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt
```

### 5. Running the Pipeline
The project is built to run in sequential stages. *(Note: Processing all 2,000+ tickers takes 1-2 hours due to built-in rate-limiting to maintain ethical scraping practices).*

```bash
# Step 1: Extract and clean the master list of NSE tickers
python src/extract_symbols.py

# Step 2: Fetch 5-year historical prices (Saves to local SQLite DB)
python src/fetch_historical_data.py

# Step 3: Fetch Fundamental Data (Shares Outstanding & Prices)
python src/fetch_fundamentals.py
```
*Note: A `test_run.py` script is included if you wish to test the pipeline on a small sample of 5 tickers before running the full batch.*

---

## ⚖️ Legal Disclaimer & Ethical Compliance

**This project is 100% legal, ethical, and operates strictly within the bounds of publicly available information.**

1. **No Unauthorized Access:** The initial list of equities is downloaded from the official, publicly hosted NSE Archives page, intended for public consumption and analysis. We do not bypass authentication, scrape hidden portals, or violate terms of service.
2. **Respect for Rate Limits:** All historical and fundamental data is sourced using the widely accepted `yfinance` Python library. This library interacts with Yahoo Finance's unauthenticated, public API endpoints.
3. **Ethical Polling:** To ensure zero strain on external servers, the scripts are deliberately throttled. A randomized delay (`time.sleep`) mechanism and batch processing are strictly enforced. We prioritize platform stability over scraping speed.
4. **Local Caching:** Once data is fetched, it is cached locally in an SQLite database. This drastically minimizes the number of outgoing HTTP requests upon subsequent runs, demonstrating responsible network citizenship.
5. **No Financial Advice:** This tool is for educational and programmatic research purposes only. The filtering logic provided does not constitute professional financial advice. Always consult with a registered financial advisor before making investment decisions.