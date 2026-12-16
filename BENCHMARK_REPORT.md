# Benchmark: Without Clarification vs. With Clarification Engine

- **Without Clarification Accuracy:** 58.3%
- **With Clarification Engine Accuracy:** **91.7%** (+33.4%)

| ID | Test Case | Without Clarification | With Clarification | Asked Question? |
| :--- | :--- | :---: | :---: | :---: |
| TC-01 | Unique Customers vs. Orders (Sao Paulo) | FAIL | **FAIL** | Yes |
| TC-02 | Historical Date Trap (Last Month) | FAIL | **PASS** | Yes |
| TC-03 | 2017 Revenue & Order Status | FAIL | **PASS** | Yes |
| TC-04 | City vs. State (Rio de Janeiro) | PASS | **PASS** | Yes |
| TC-05 | Top Categories Ranking & English Translation | PASS | **PASS** | Yes |
| TC-06 | All Payment Methods Breakdown | PASS | **PASS** | Yes |
| TC-07 | Direct Clear Prompt (Should Skip Clarification) | PASS | **PASS** | No |
| TC-08 | Late Delivery Percentage | PASS | **PASS** | Yes |
| TC-09 | Join Fan-Out Trap (Multi-Item Payment Inflation) | PASS | **PASS** | Yes |
| TC-10 | Repeat Customer Retention Rate (CTE & Granularity) | PASS | **PASS** | No |
| TC-11 | Average Late Delivery Delay by Seller State | FAIL | **PASS** | Yes |
| TC-12 | 2018 Month-over-Month Revenue Growth (Window Function) | FAIL | **PASS** | Yes |
