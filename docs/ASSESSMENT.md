# Dataset assessment and method choices

## Dataset

121 rows, 10 columns, 2 Jan to 21 Dec 2026. After cleaning: 120 orders, 287,434.50 sales, 47,915.14 profit, 16.7% margin.

| Finding | Treatment |
|---|---|
| ORD-1015 is duplicated | One copy removed |
| ORD-1038 has no discount | Kept as unknown, left out of discount analysis |
| ORD-1108 is 35 desks at 3.1% margin; no other order exceeds 7 units | Kept in financials, left out of demand and (by default) sales forecasts |
| Products are technology, furniture and office supplies, not groceries | Shown as they are |
| Exactly 10 orders a month; each product sells only in alternate months | Likely synthetic. Forecast accuracy may not carry over to a real shop |
| No customer ID, name, phone or email. Customer Segment (Consumer, Corporate, Home Office) is a group, not a person | Segments are analysed; retention and RFM are switched off |
| No currency, stock, expenses or location | Not inferred |

## Forecast tests

Each month was predicted from earlier months only (7 test months). WAPE is total error as a share of actual sales.

| Method | Monthly sales | Units per product |
|---|---|---|
| Average so far | **19.6%** | 115.4% |
| Random forest | 20.6% | **39.6%** |
| 3-month average | 22.4% | 136.9% |
| Ridge regression | 24.4% | 49.7% |
| Last month | 28.2% | 200.4% |

The app uses the best method for each. The winner is chosen on the same months it is scored on, so its true error is probably a little higher.

## Rules of thumb used

- Competition level: under 2 grocery stores per km² is low, under 8 moderate, otherwise high.
- Fewer than 5 mapped shops: competition is shown as "Unclear", because the map is probably incomplete.
- Opportunity score: 60% scarcity, `1 / (1 + shops nearby)`, plus 40% own margin relative to the best category.
- Overstock: more than 120 days of cover.

These thresholds are judgement calls, not measured from data. They live in `vyapariq/market.py` and `vyapariq/inventory.py`.

## Suggested extra data

- `month, expense_type, amount` for net profit (not built yet)
- A customer ID on each sale for retention and RFM
- Real stock counts and supplier lead times
