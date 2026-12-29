# VyaparIQ
**KLWIC Business Analytics Hackathon**  
Theme: Empowering MSMEs through Data-Driven Intelligence

## Basic Details

**Team Name:** DATAVERSE

**Team Members:**
- Apoorva Raman - Adi Shankara Institute of Engineering and Technology
- Gayathri M Nair - Adi Shankara Institute of Engineering and Technology

**Hosted Project Link (if available):** [Link]

## Project Description
VyaparIQ is an AI-enabled business intelligence and decision-support prototype for Micro, Small and Medium Enterprises (MSMEs). It brings business performance analytics, sales forecasting, inventory insights and location-based market discovery into one interface, then turns available information into practical recommendations for business owners.

The current working prototype is configured for a small retail/general-store use case. Other industry categories are shown in the interface as planned extensions; their analytics workflows are not yet implemented.

## Problem Statement
Many MSMEs make decisions about pricing, inventory, sales and local competition using limited records and intuition. They may not have easy access to analytical tools that can summarise business performance, estimate future demand or help them understand the market around their business. This can contribute to excess stock, stock shortages, weak margins and missed local opportunities.

## Proposed Solution
VyaparIQ combines internal business data with publicly available geographical information to help an MSME owner understand both their own business and part of the local market environment.

The owner can use the included sample sales data or upload a CSV that follows the application's supported data structure, configure business details and location, review the analytics pages, and receive rule-based recommendations. Nearby businesses can be discovered using OpenStreetMap-based services where coverage and network access permit.

The platform distinguishes available data from estimates and sample inputs. It does not claim to know competitors' private sales, costs or profits.

## Key Features
- Business performance dashboard: Sales, profit, profit margin, order count, average order value and monthly performance visualisations.
- Sales and profit forecasting: Compares forecasting approaches using historical hold-out periods and displays a forecast with an indicative uncertainty range.
- Inventory intelligence: Supports user-entered stock levels, reorder thresholds and supplier lead times to identify stock risks and inform replenishment decisions.
- Customer/segment insights: Summarises the customer segments present in the sales data. Individual-level RFM and retention analysis requires genuine customer identifiers and repeat-purchase history.
- Local market discovery: Uses location search and OpenStreetMap data to show mapped nearby businesses and explore local business density. OpenStreetMap coverage may omit businesses, especially smaller shops.
- Business advisor: Provides recommendations using calculated application metrics through built-in rules. 
- CSV upload and data-quality checks: Allows a user to supply their own sales file and review data-quality information. 

## Technical Details
- **Languages:** Python
- **Frameworks and Libraries:** Streamlit, Pandas, NumPy, Scikit-learn, Plotly (and the mapping/geocoding libraries included in requirements.txt).
- **Database and Tools:** CSV files, OpenStreetMap services (Nominatim, Overpass and map tiles), optional Anthropic API integration.

### System Architecture
<img width="1254" height="1432" alt="image" src="https://github.com/user-attachments/assets/f16cef11-f66f-42ae-9ee0-034daf7d7ffa" />

## Data Analytics and AI
- **Dataset:**  VyaparIQ utilizes a structured retail transaction dataset comprising 121 records across 10 attributes, covering January to December 2026. The dataset includes transaction details, product categories, quantities sold, sales revenue, profit, discounts, geographical regions and customer segments. The data is processed to ensure consistency, remove duplicate records and prepare it for analytical processing and predictive modelling.
- **Data Analysis:** A comprehensive data analytics pipeline is developed using Python, Pandas and NumPy to perform data preprocessing, exploratory data analysis and statistical computation. The system analyses sales trends, revenue distribution, profitability, product performance, regional performance and customer-segment behaviour. Advanced aggregation techniques and statistical analysis are used to identify purchasing patterns, evaluate profit margins, examine discount effectiveness and detect unusual transaction patterns. Interactive visualisations are generated using Plotly to present business performance through intuitive dashboards and KPI indicators.
- **AI and Forecasting:** VyaparIQ integrates machine learning and statistical forecasting techniques using Scikit-learn. Five forecasting approaches are implemented and evaluated: Average Forecasting, Three-Month Moving Average, Last-Month Forecasting, Ridge Regression and Random Forest Regression. A walk-forward validation strategy is employed to evaluate predictive performance using Mean Absolute Error (MAE), Root Mean Squared Error (RMSE) and Weighted Absolute Percentage Error (WAPE). The best-performing method is automatically selected for future sales and product-demand predictions. Additionally, K-Means clustering is implemented to identify distinct order-purchasing patterns. An intelligent Business Advisor combines analytical results with a rule-based recommendation engine, with API integration for conversational business insights.
- **Insights and Recommendations:** The platform transforms analytical findings into actionable business intelligence. It identifies high-performing products, low-margin transactions, discount-related profitability patterns and emerging sales trends. Demand forecasts are integrated with inventory information to calculate reorder points, safety stock requirements and recommended replenishment quantities based on stock availability and supplier lead times. Customer-segment analysis highlights purchasing behaviour and segment-wise profitability. Location-based market intelligence leverages OpenStreetMap data to identify nearby businesses, evaluate geographical competition density and discover potential market opportunities. The Business Advisor brings these insights together to provide contextual recommendations that support informed decisions, improve operational efficiency and strengthen business profitability.

## Business Impact
VyaparIQ aims to make basic business intelligence more accessible to MSMEs that may not have dedicated analytics teams. By bringing sales summaries, forecasts, stock-risk indicators and local business discovery together, it can help owners identify questions worth investigating and make more informed operational decisions.

The prototype is designed to be extendable to other MSME sectors. Each additional sector would require its own validated data schema, relevant business metrics and suitable forecasting or optimisation logic.

## Installation and Setup

### Installation
Windows PowerShell
```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run
```bash
streamlit run app.py
```

Open the local URL printed by Streamlit (normally http://localhost:8501).

## Screenshots

### Dashboard
<img width="2494" height="1152" alt="image" src="https://github.com/user-attachments/assets/7ad4106e-f125-444b-b57f-4c6bd233138a" />
Business dashboard showing sales, profit, margin, order metrics and monthly charts.

## Key Features

### Business Location/Setup
<img width="2444" height="1154" alt="image" src="https://github.com/user-attachments/assets/c4d59d2c-fc73-4d87-bb2d-1d2b099f9e01" />
Local market page showing similar nearby businesses found through public map data.

### Customer Segmentation
<img width="2392" height="1154" alt="image" src="https://github.com/user-attachments/assets/b22d7b45-dc71-4936-99de-cce44ebc494a" />
Shows insights on which groups buy, how they buy and who comes back.

### Business Advisor
<img width="2526" height="1150" alt="image" src="https://github.com/user-attachments/assets/b619646b-df25-4a0d-84b9-2a0cbcf62981" />
Business advisor showing data-grounded recommendations and its current operating mode.


## Project Demo
https://drive.google.com/file/d/1QGbRSoJRceOCNJ4VBVoUBKo42Rsv2460/view?usp=drive_link

## Team Contributions
- Apoorva Raman: Business Analytics + AI Integration + Data Analysis
- Gayathri M Nair: Application Development + ML + Business Intelligence

---
Built at the KLWIC Business Analytics Hackathon.
