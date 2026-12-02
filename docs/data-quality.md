# ProfitLens – Dataset Validation & Data Quality Report

**Dataset Inspected:** `backend/data/Sample - Superstore.csv`  
**Validation Rules Applied:** `docs/project-rules.md` (read-only inspection; original dataset untouched; no dependencies installed; no application code written)

---

## Executive Summary

`Sample - Superstore.csv` is a clean, well-structured US retail order-line dataset covering **9,994 order line items** across **5,009 unique orders** from **January 3, 2014 to December 30, 2017**. Every cell is populated (**0 missing values**), date formats are 100% consistent, and order-level attributes are internally consistent.

However, several important data quality quirks and business limitations were found:
- **File encoding is Windows-1252 (`cp1252`)**, not UTF-8 (it fails strict UTF-8 decoding due to 624 non-ASCII bytes, mainly non-breaking spaces).
- **1 exact duplicate business record** (ignoring `Row ID`) and **7 split order-product lines** exist.
- **32 `Product ID` values map to multiple `Product Name`s**, and **16 generic `Product Name`s map to multiple `Product ID`s**.
- **438 `Postal Code` entries have 4 digits** (missing leading zeros for Northeastern US ZIP codes).
- **No cost or operating expense columns exist**, meaning the dataset supports **order-line sales and gross/order profit analytics**, not full company Net Profit & Loss (P&L) accounting.

---

## 1. Dataset Filename and File Size

| Property | Observed Value |
| :--- | :--- |
| **Filename** | `Sample - Superstore.csv` |
| **Location** | `backend/data/Sample - Superstore.csv` |
| **Exact Size (Bytes)** | `2,287,806` bytes |
| **Size (KB / MB)** | `2,234.19 KB` (`2.18 MB`) |
| **Detected Encoding** | `cp1252` (Windows-1252). Fails `utf-8` / `utf-8-sig` due to byte `0xA0` at byte offset 2944 (`624` total non-ASCII bytes across the file). |

---

## 2. Total Rows and Columns

| Metric | Count | Notes |
| :--- | :--- | :--- |
| **Total Columns** | `21` | All rows match the 21-column header (`0` malformed rows). |
| **Total Data Rows** | `9,994` | Plus `1` header row (`9,995` lines total). |
| **Granularity** | Order Line Item | Each row represents one product line inside a customer order. |

---

## 3. Column Names and Their Meanings

| # | Column Name | Meaning (Simple English) | Example Value |
| :-: | :--- | :--- | :--- |
| 1 | `Row ID` | Sequential row number from `1` to `9,994`. | `1` |
| 2 | `Order ID` | Unique identifier for a customer order (multiple rows can share one `Order ID`). | `CA-2016-152156` |
| 3 | `Order Date` | Date the order was placed by the customer. | `11/8/2016` |
| 4 | `Ship Date` | Date the order was shipped to the customer. | `11/11/2016` |
| 5 | `Ship Mode` | Delivery speed/service tier chosen for the order. | `Second Class` |
| 6 | `Customer ID` | Unique identifier for the customer. | `CG-12520` |
| 7 | `Customer Name` | Full name of the customer. | `Claire Gute` |
| 8 | `Segment` | Customer market segment (`Consumer`, `Corporate`, or `Home Office`). | `Consumer` |
| 9 | `Country` | Country of the order destination (`United States` for all rows). | `United States` |
| 10 | `City` | Destination city for the order. | `Henderson` |
| 11 | `State` | Destination US state (or District of Columbia). | `Kentucky` |
| 12 | `Postal Code` | Destination 5-digit US ZIP code (stored without leading zeros in some rows). | `42420` |
| 13 | `Region` | Broad US sales region (`West`, `East`, `Central`, or `South`). | `South` |
| 14 | `Product ID` | Product catalog identifier (includes category/sub-category prefix). | `FUR-BO-10001798` |
| 15 | `Category` | Top-level product group (`Office Supplies`, `Furniture`, or `Technology`). | `Furniture` |
| 16 | `Sub-Category` | Detailed product group under `Category` (17 groups total). | `Bookcases` |
| 17 | `Product Name` | Descriptive name of the product sold. | `Bush Somerset Collection Bookcase` |
| 18 | `Sales` | Net sales revenue (in USD) for that line item after discount. | `261.96` |
| 19 | `Quantity` | Number of units sold on that line item. | `2` |
| 20 | `Discount` | Discount fraction applied (`0` = 0%, `0.2` = 20%, up to `0.8` = 80%). | `0` |
| 21 | `Profit` | Profit or loss (in USD) earned on that line item (negative = loss). | `41.9136` |

---

## 4. Data Types

Because CSV stores all fields as plain text, each column needs an explicit target type when loaded into Python/PostgreSQL/SQLite/Pandas:

| Column(s) | Raw CSV Format | Recommended Target Type | Notes |
| :--- | :--- | :--- | :--- |
| `Row ID` | Digits (`1`–`9994`) | `Integer` | Unique contiguous sequence `1..9994`. |
| `Quantity` | Digits (`1`–`14`) | `Integer` | Whole units only (`0` non-integer values). |
| `Sales`, `Profit`, `Discount` | Numeric / decimal strings | `Decimal` / `Float` | Up to 4 decimal places observed in `Sales` and `Profit` (e.g., `41.9136`). |
| `Order Date`, `Ship Date` | `M/D/YYYY` string | `Date` | 100% match `%m/%d/%Y` format (`0` parse failures). |
| `Postal Code` | 4- or 5-digit string | `String (VARCHAR(5))` | **Do not store as Integer** — 438 East Coast ZIPs lose their leading `0` if treated as integers (e.g., `6824` → `06824`). |
| `Order ID`, `Customer ID`, `Product ID` | Alphanumeric codes | `String` | Identifier keys. |
| `Ship Mode`, `Segment`, `Country`, `Region`, `Category`, `Sub-Category` | Text labels | `String` / `Category` | Low-cardinality categorical dimensions (`1` to `17` unique values). |
| `Customer Name`, `City`, `State`, `Product Name` | Text strings | `String` | Trim whitespace and normalize non-breaking spaces (`0xA0`) in `Product Name`. |

---

## 5. Missing Values

- **Empty or whitespace-only cells:** `0` across all 21 columns (`0.00%` missing).
- **Placeholder strings (`NA`, `N/A`, `null`, `none`, `nan`):** `0` across all 21 columns.
- **Formatting caveat:** Although no values are missing, `16` rows contain trailing spaces in `Product Name` (for example, `'Iceberg Mobile Mega Data/Printer Cart '` and `'Anker Ultrathin Bluetooth Wireless Keyboard Aluminum Cover with Stand '`), and `427` bytes are non-breaking spaces (`0xA0` in `cp1252`).

---

## 6. Duplicate Records

| Check | Result | Details |
| :--- | :--- | :--- |
| **Duplicate `Row ID` values** | `0` | `Row ID` spans `1` to `9,994` with no gaps or repeats. |
| **Exact full-row duplicates (all 21 columns)** | `0` | Because `Row ID` is unique per row. |
| **Exact duplicates ignoring `Row ID`** | **`1` pair** (`1` extra row) | `Row ID 3406` and `Row ID 3407` are completely identical across all 20 business columns: Order `US-2014-150119` (`4/23/2014`, Columbus, Ohio), Product `FUR-CH-10002965`, Qty `2`, Sales `$281.372`, Discount `0.3`, Profit `-$12.0588`. |
| **Repeated `(Order ID, Product ID)` pairs** | **`8` pairs** (`8` extra rows) | Includes the 1 exact duplicate above (`US-2014-150119` / `FUR-CH-10002965`) plus **7 split line items** where the same order and product appear twice with different quantities and amounts (`CA-2016-129714`, `US-2016-123750`, `CA-2016-137043`, `CA-2017-152912`, `CA-2015-103135`, `CA-2017-118017`, `CA-2016-140571`). |

> **Recommendation:** During ETL/ingestion, flag `Row ID 3406/3407` for review (keep or deduplicate intentionally and document the choice), and **do not assume `(Order ID, Product ID)` is a unique primary key**—use `Row ID` as the line-item key or aggregate by `(Order ID, Product ID)`.

---

## 7. Invalid and Inconsistent Values

### Checks That Passed Cleanly
- **Negative or zero sales/quantities:** `0` rows have `Sales <= 0` or `Quantity <= 0`.
- **Out-of-range discounts:** `0` rows have `Discount < 0` or `Discount > 1`.
- **Date logic:** `0` rows have `Ship Date < Order Date` (shipping time ranges from `0` to `7` days).
- **Order-level integrity:** `0` `Order ID`s have conflicting `Order Date`, `Ship Date`, `Ship Mode`, `Customer ID`, `Segment`, or address fields.
- **Customer ID ↔ Name integrity:** `793` unique `Customer ID`s map cleanly 1-to-1 with `793` unique `Customer Name`s.
- **Product ID ↔ Category/Sub-Category integrity:** `0` `Product ID`s span more than one `(Category, Sub-Category)`.
- **State ↔ Region integrity:** `0` states span more than one `Region`.

### Inconsistencies Found
1. **Product ID ↔ Product Name Mismatch (Many-to-Many):**
   - `32` `Product ID`s are assigned to **2 different `Product Name`s** (for example, `FUR-FU-10004848` is used for both *"Howard Miller 13-3/4" Diameter Brushed Chrome Round Wall Clock"* and *"DAX Solid Wood Frames"*).
   - `16` generic `Product Name`s map to **multiple `Product ID`s** (for example, *"Staples"* has 10 different `Product ID`s; *"Staple envelope"* has 9; *"Easy-staple paper"* has 8).
   - As a result, there are `1,862` unique `Product ID`s vs. `1,850` unique `Product Name`s, and `25` `Product ID`s show multiple unit prices even when `Discount = 0`.
2. **Truncated 4-Digit Postal Codes:**
   - `438` rows have 4-character `Postal Code` strings (e.g., `6824` for Fairfield, CT; `7090` for Westfield, NJ) because leading zeros were stripped when previously saved as numbers.
3. **Postal Code Shared Across Two Cities:**
   - `1` postal code (`92024`) appears under both `San Diego` and `Encinitas` in `California` (`West`).
4. **Misleading `Order ID` Prefix (`CA-` vs `US-`):**
   - `8,308` rows have `Order ID` starting with `CA-` and `1,686` start with `US-`, even though `Country` is `United States` for all `9,994` rows (`CA-` does **not** indicate Canada).
5. **Encoding & Trailing Spaces:**
   - `cp1252` encoding with `624` non-ASCII bytes (`0xA0`, smart quotes, accented letters) and `16` `Product Name` values with trailing spaces.

---

## 8. Sales, Profit, Discount, and Quantity Analysis

### Overall Summary Statistics

| Metric | Sum | Mean | Median | Min | Q1 (25%) | Q3 (75%) | Max | Std Dev |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Sales (\$)** | `2,297,200.86` | `229.86` | `54.49` | `0.444` | `17.28` | `209.94` | `22,638.48` | `623.25` |
| **Profit (\$)** | `286,397.02` | `28.66` | `8.67` | `-6,599.98` | `1.73` | `29.36` | `8,399.98` | `234.26` |
| **Discount** | — | `15.62%` | `20.00%` | `0.00%` | `0.00%` | `20.00%` | `80.00%` | `20.65%` |
| **Quantity** | `37,873` | `3.79` | `3.00` | `1` | `2` | `5` | `14` | `2.23` |

- **Overall Profit Margin:** `12.47%` (`$286,397.02 / $2,297,200.86`)
- **Profitable rows (`Profit > 0`):** `8,058` (`80.63%`)
- **Break-even rows (`Profit == 0`):** `65` (`0.65%`)
- **Loss-making rows (`Profit < 0`):** `1,871` (`18.72%`) — nearly 1 in 5 line items loses money. **Note:** An order may contain multiple rows; a loss‑making order is any order that includes at least one loss‑making row.
- **Skewness & Outliers:** Both `Sales` and `Profit` are heavily right-skewed (mean Sales `$229.86` vs. median `$54.49`). Notable extremes include:
  - Highest Sale: `CA-2014-145317` (*Cisco TelePresence System EX90 Videoconferencing Unit*) — Sales `$22,638.48`, Discount `50%`, **Profit `-$1,811.08`**.
  - Highest Profit Gain: `CA-2016-118689` (*Canon imageCLASS 2200 Advanced Copier*) — Sales `$17,499.95`, Discount `0%`, **Profit `+$8,399.98`**.
  - Largest Loss: `CA-2016-108196` (*Cubify CubeX 3D Printer Double Head Print*) — Sales `$4,499.99`, Discount `70%`, **Profit `-$6,599.98`**.

### Profitability by Discount Tier

Discounts appear in `12` discrete levels (`4,798` rows with `0%` discount; `5,196` rows or `51.99%` with discount `> 0%`):

| Discount | Rows | Total Sales (\$) | Total Profit (\$) | Profit Margin | Loss-Making Rows |
| ---: | ---: | ---: | ---: | ---: | ---: |
| **0%** | 4,798 | 1,087,908.47 | +320,987.60 | +29.51% | 0 (0.0%) |
| **10%** | 94 | 54,369.35 | +9,029.18 | +16.61% | 4 (4.3%) |
| **15%** | 52 | 27,558.52 | +1,418.99 | +5.15% | 17 (32.7%) |
| **20%** | 3,657 | 764,594.37 | +90,337.31 | +11.82% | 502 (13.7%) |
| **30%** | 227 | 103,226.65 | -10,369.28 | -10.05% | 208 (91.6%) |
| **32%** | 27 | 14,493.46 | -2,391.14 | -16.50% | 27 (100.0%) |
| **40%** | 206 | 116,417.78 | -23,057.05 | -19.81% | 180 (87.4%) |
| **45%** | 11 | 5,484.97 | -2,493.11 | -45.45% | 11 (100.0%) |
| **50%** | 66 | 58,918.54 | -20,506.43 | -34.80% | 66 (100.0%) |
| **60%** | 138 | 6,644.70 | -5,944.66 | -89.46% | 138 (100.0%) |
| **70%** | 418 | 40,620.28 | -40,075.36 | -98.66% | 418 (100.0%) |
| **80%** | 300 | 16,963.76 | -30,539.04 | -180.03% | 300 (100.0%) |

**Reconciliation:** The row counts across all discount tiers sum to the full dataset (9,994 rows). Summing the `Total Sales` and `Total Profit` columns from the discount table yields `$2,297,200.86` and `$286,397.02` respectively, matching the overall dataset totals reported earlier.

> **Key Finding:** At `0%` discount, all observed transactions are profitable (`+$320,987.60` total). Higher discount tiers show increasing loss‑rate, but this relationship is correlational, not causal. The table below records the actual loss‑rate per discount tier; any future discount‑policy simulation should be treated as an assumption‑based scenario, not a guaranteed profit recovery. The row counts across discount tiers sum to the full dataset (9,994 rows) and the summed sales/profit values reconcile with the overall totals reported earlier.

---

## 9. Product, Category, and Region Information

### Dimension Cardinality
- **Country:** `1` (`United States`)
- **Regions:** `4` (`West`, `East`, `Central`, `South`)
- **States:** `49` (`48` contiguous US states + `District of Columbia`; **Alaska and Hawaii are not present**)
- **Cities / Postal Codes:** `531` cities / `631` postal codes
- **Customer Segments:** `3` (`Consumer`: 5,191 rows, `$1.16M` sales, `11.55%` margin; `Corporate`: 3,020 rows, `$706.1K` sales, `13.03%` margin; `Home Office`: 1,783 rows, `$429.7K` sales, `14.03%` margin)
- **Ship Modes:** `4` (`Standard Class`: 5,968 rows; `Second Class`: 1,945; `First Class`: 1,538; `Same Day`: 543)
- **Products:** `3` Categories, `17` Sub-Categories, `1,862` Product IDs, `1,850` Product Names

### Category Breakdown

| Category | Rows | Sales (\$) | Profit (\$) | Margin |
| :--- | ---: | ---: | ---: | ---: |
| **Technology** | 1,847 | 836,154.03 | +145,454.95 | +17.40% |
| **Office Supplies** | 6,026 | 719,047.03 | +122,490.80 | +17.04% |
| **Furniture** | 2,121 | 741,999.80 | +18,451.27 | +2.49% |

- **Top Profitable Sub-Categories:** `Copiers` (`+$55,617.82`, `37.20%` margin), `Phones` (`+$44,515.73`, `13.49%`), `Accessories` (`+$41,936.64`, `25.05%`), `Paper` (`+$34,053.57`, `43.39%`), `Binders` (`+$30,221.76`, `14.86%`).
- **Loss-Making Sub-Categories (3 of 17):** `Tables` (`-$17,725.48`, `-8.56%` margin), `Bookcases` (`-$3,472.56`, `-3.02%`), `Supplies` (`-$1,189.10`, `-2.55%`). `Machines` is barely positive (`+$3,384.76`, `1.79%`).

### Region Breakdown

| Region | Rows | Sales (\$) | Profit (\$) | Margin | Avg Discount |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **West** | 3,203 | 725,457.82 | +108,418.45 | +14.94% | 10.93% |
| **East** | 2,848 | 678,781.24 | +91,522.78 | +13.48% | 14.54% |
| **South** | 1,620 | 391,721.91 | +46,749.43 | +11.93% | 14.73% |
| **Central** | 2,323 | 501,239.89 | +39,706.36 | +7.92% | 24.04% |

- **Top Profitable States:** California (`+$76,381.39`), New York (`+$74,038.55`), Washington (`+$33,402.65`), Michigan (`+$24,463.19`), Virginia (`+$18,597.95`).
- **Biggest Loss-Making States:** Texas (`-$25,729.36`, `-15.12%` margin), Ohio (`-$16,971.38`, `-21.69%`), Pennsylvania (`-$15,559.96`, `-13.35%`), Illinois (`-$12,607.89`, `-15.73%`), North Carolina (`-$7,490.91`, `-13.47%`).

---

## 10. Historical Data Availability and Date Range

- **Order Date Range:** `2014-01-03` to `2017-12-30` (**4 full years**, **48 continuous months**, `1,237` distinct order dates).
- **Ship Date Range:** `2014-01-07` to `2018-01-05` (`1,334` distinct ship dates; average shipping time `3.96` days, median `4` days).

### Year-over-Year Performance

| Year | Order Lines | Unique Orders | Total Sales (\$) | Total Profit (\$) | Profit Margin | Units Sold |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **2014** | 1,993 | 969 | 484,247.50 | 49,543.97 | 10.23% | 7,581 |
| **2015** | 2,102 | 1,038 | 470,532.51 | 61,618.60 | 13.10% | 7,979 |
| **2016** | 2,587 | 1,315 | 609,205.60 | 81,795.17 | 13.43% | 9,837 |
| **2017** | 3,312 | 1,687 | 733,215.26 | 93,439.27 | 12.74% | 12,476 |

- **Growth:** Order volume grew `+74.1%` from 2014 (`969` orders) to 2017 (`1,687` orders), Sales grew `+51.4%`, and Profit grew `+88.6%`.
- **Seasonality:** Sales peak sharply in **September (`$307.6K`), November (`$352.5K`), and December (`$325.3K`)**, while **January (`$94.9K`) and February (`$59.8K`)** are the slowest months.

---

## 11. Possible Business Insights

1. **Aggressive Discounting Is a Significant Profit Driver:** High discounts (`30%`–`80%`) are strongly associated with higher loss‑making rates, though this is a correlation, not a proven causal effect. Reducing or capping discounts above `20%`—especially in `Binders` (average discount `37.23%`), `Machines` (`30.61%`), and `Tables` (`26.13%`)—may help improve margins.
2. **Furniture Needs Pricing & Shipping Review:** Despite generating `$742.0K` in sales (more than `Office Supplies`), `Furniture` yields only `2.49%` margin because `Tables` (`-$17,725.48`) and `Bookcases` (`-$3,472.56`) bleed cash.
3. **Central Region Margin Gap:** `Central` has more than double the average discount rate of `West` (`24.04%` vs `10.93%`), cutting its margin nearly in half (`7.92%` vs `14.94%`). States like Texas (`-$25.7K`) and Illinois (`-$12.6K`) drive heavy Central losses.
4. **High-Margin Engines:** `Technology` (`Copiers` at `37.20%` margin, `Accessories` at `25.05%`) and core `Office Supplies` (`Paper` at `43.39%`, `Labels` at `44.42%`, `Envelopes` at `42.27%`) generate the bulk of reliable profit.
5. **Q4 Holiday & Fiscal-Year Surge:** November and December consistently deliver peak sales, while high-margin `February` (`17.23%`) and `October` (`15.87%`) suggest lower promotional pressure outside peak months.

---

## 12. Dataset Limitations

| Limitation | Impact on ProfitLens |
| :--- | :--- |
| **No Cost of Goods Sold (COGS) or Expense Columns** | Cost is not stored explicitly (only implied as `Sales - Profit`), and operating expenses (rent, salaries, marketing, warehousing, actual shipping fees, taxes, returns/refunds) are completely absent. Therefore, this dataset **cannot produce a true GAAP/accounting Net P&L statement**. |
| **Dated Static Snapshot (2014–2017)** | Data ends on `2017-12-30` (and ships through `2018-01-05`). It reflects historical patterns rather than current 2026 market prices, inflation, or demand. |
| **Product ID / Name Ambiguity** | `32` `Product ID`s share multiple names and `16` generic names share multiple IDs, so product-level rankings should use `(Product ID, Product Name)` or group carefully. |
| **Single Country & Missing States** | Only `United States` orders are included, and `Alaska` and `Hawaii` have zero records. |
| **No Customer Demographics or Marketing Data** | No acquisition channel, campaign spend, customer age/company size, or return/refund flag is present. |
| **CSV Encoding & ZIP Formatting** | Requires `cp1252` decoding and 5-digit zero-padding on `Postal Code` before mapping or database loading. |

---

## 13. Feasible Analytics Features for ProfitLens

Based on the verified columns and quality checks, ProfitLens can reliably deliver:
1. **Executive Order-Line P&L Dashboard:** KPI cards for Total Sales, Order-Line Profit, Margin %, Total Orders, Units Sold, and Loss-Making Order Rate (with clear labeling that profit reflects order-line gross profit).
2. **Time-Series & Seasonality Explorer:** Monthly, quarterly, and yearly Sales vs. Profit trends with YoY growth comparisons across the 48-month history.
3. **Discount Impact & "What-If" Margin Simulator:** Breakdown of sales/profit across discount buckets (`0%` to `80%`) and interactive simulation of profit recovery if discounts are capped (e.g., max `20%`).
4. **Category, Sub-Category & Product Profitability Matrix:** Scatter/bar comparisons of Sales vs. Profit Margin to spotlight high-margin stars (`Copiers`, `Paper`) and loss leaders (`Tables`, `Bookcases`).
5. **Geographic Performance Map & State/Region Drilldown:** Regional and state-level profitability tables and maps (with normalized 5-digit ZIP codes).
6. **Customer Segment & Shipping Mode Analysis:** Margin and order-volume comparisons across `Consumer`, `Corporate`, `Home Office`, and shipping lead-time (`0`–`7` days) distribution.
7. **Loss-Making Orders & Data Anomaly Inspector:** Filterable view of the `1,871` negative-profit lines and flagged data-quality items (such as duplicate `Row ID 3406/3407`).

---

## 14. Feasibility of Future Profit and Loss Prediction

### Overall Verdict: **Partially Feasible (Good for Aggregated Sales & Order-Line Profit Trends; Not Feasible for Full Company Net P&L)**

1. **What IS Feasible:**
   - **Short- to Medium-Term Monthly Forecasting (Sales & Order-Line Profit):** With `48` continuous months (`2014-01` to `2017-12`) showing consistent upward growth and strong Q4 seasonality, classical time-series forecasting (e.g., Seasonal ARIMA, Holt-Winters / Exponential Smoothing, or Prophet-style trend + seasonality models) can reasonably forecast **monthly Sales and aggregated Order-Line Profit** for the next `3` to `12` months relative to the dataset timeline (and can be backtested cleanly by training on `2014–2016` and testing on `2017`).
   - **Scenario / Sensitivity Prediction:** Predicting line-item or category profit under different **Discount** policies is very feasible because `Discount` strongly governs profit margins in this dataset.

2. **What Is NOT Feasible (Blockers & Caveats):**
   - **True Net P&L Forecasting:** Without operating expenses, fixed overhead, marketing spend, returns, or tax rates, any model only predicts **gross/order-line profit**, not net business profit or loss.
   - **Direct Real-World 2026+ Forecasting:** Because the dataset stops in `December 2017`, forecasting into `2026+` using 2014–2017 data alone would be misleading. Predictions should either be presented as **historical backtests / relative horizon projections** (Months +1 to +12 after dataset end) or run on **user-uploaded recent CSV data** in a future phase.
   - **Individual SKU-Level Daily Forecasting:** `1,862` Product IDs across `9,994` rows average only ~`5.4` sales lines per product over 4 years, and `32` IDs have mixed product names—too sparse and noisy for reliable SKU-level daily predictions.

### Recommended Approach for ProfitLens
- Include a **Monthly Sales & Order-Line Profit Forecast** (using seasonal time-series modeling with confidence intervals, validated on 2017 holdout data) paired with a **Discount Policy What-If Simulator**, and display a clear UI disclaimer explaining that predictions cover **order-line gross profit** based on historical data rather than full accounting Net P&L.

---

## Assumptions, Limitations, and Blockers Summary

- **Assumptions:** `Sales` is treated as net line revenue after discount, and `Profit` as order-line profit in USD (standard Superstore convention, consistent with observed values).
- **Blockers for Future Phases:** None for building descriptive analytics and historical time-series forecasting. However, **ETL ingestion must explicitly handle `cp1252` decoding, 5-digit ZIP zero-padding, `Product Name` whitespace trimming, and the `Row ID 3406/3407` duplicate decision**.
- **Next Step:** Awaiting user approval before planning architecture or starting backend/frontend development.
