# VyaparIQ

Business intelligence for small shops: sales analytics, forecasts, inventory, customer insight, local competitors and an advisor that ties them together.

## Run it

You need Python 3.11 or newer. Open a terminal in this folder.

**Windows**

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

**macOS or Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

It opens at http://localhost:8501. Enter a business name, pick a city and open the dashboard.

## Optional: Claude for the advisor

The advisor works without a key, using built-in rules. For free-form conversation, copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`, or paste a key under **AI settings**. With a key, a summary of your figures and the nearby shop list's totals is sent to Anthropic with each question.

The default model is `claude-opus-5-6`, which needs 30-day data retention on the Anthropic account. Set `VYAPARIQ_MODEL` to use another one.

## What is real and what is demonstration

| Data | Source |
|---|---|
| Sales, profit, products, segments | Real rows from `data/sales_dataset.csv`, or your upload |
| Stock levels, lead times | Marked **Sample** until you edit or upload them, then marked **Yours**. Tracked value by value |
| Competitors | Live OpenStreetMap. If it can't be reached, the last real result for that location, or none. **Fictional** shops appear only if you choose "Demonstration data" |
| Ratings, prices, reviews | Only what you add yourself. OpenStreetMap has none, and none are invented |
| Retention, RFM | Off unless your file has a customer ID or name. The bundled dataset has neither |
| Advisor answers | Marked "Rule-based answer" or "AI answer from Claude". Without a key, no AI is involved |

Sample stock and fictional shops are labelled on screen and never reach the advisor or its recommended actions.

## Before a demo

1. Open **Local market** for your demo location while online. The real result is saved, so it still shows if the connection drops later. The public servers are sometimes busy; press **Try again**.
2. Enter stock for a few products on **Inventory**, so the advisor can give restocking advice.

## Your own files

- **Sales** (required): Order ID, Order Date, Product, Quantity, Sales, Profit. Optional: Category, Region, Discount, Customer Segment, Customer ID or Customer Name.
- **Inventory**: product, stock_on_hand, lead_time_days. Optional: on_order, reorder_threshold.
- **Competitors**: name, offering, lat, lon. Optional: rating, review_count, price_index, review_text, opening_hours, website, delivery.

Uploads and the business profile are saved in `user_data/`. Delete that folder to start again. The app is built for one user on one computer; don't host it publicly as it is.

## Layout

```
app.py              navigation
views/              one file per page
vyapariq/           data, analytics, forecast, inventory, customers, market, facts, advisor
data/               sales dataset, demo/ holds the sample stock and fictional shops
tests/              pytest
docs/ASSESSMENT.md  dataset findings and method choices
```

Run the tests with `python -m pytest`.

Map data © OpenStreetMap contributors.
