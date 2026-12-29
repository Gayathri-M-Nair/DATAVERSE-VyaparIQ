"""Forecasts chosen by walk-forward testing: a model is used only if it beats simple baselines."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .analytics import complete_months

MIN_MONTHS = 8
BASELINES = ["Average so far", "3-month average", "Last month"]
ML = ["Ridge regression", "Random forest"]


@dataclass
class Forecast:
    history: pd.Series          # monthly actuals used for training
    future: pd.DataFrame        # columns: forecast, low, high
    scores: pd.DataFrame        # per model: MAE, RMSE, WAPE %
    backtest: pd.DataFrame      # actual + one column per model
    best: str
    beats_average: bool


def _estimator(name: str):
    if name == "Ridge regression":
        return make_pipeline(StandardScaler(), Ridge(alpha=5.0))
    return RandomForestRegressor(n_estimators=150, min_samples_leaf=2, random_state=42)


def _features(hist: np.ndarray, t: int) -> list[float]:
    """Only values before t are used, so nothing leaks from the future."""
    return [hist[t - 1], hist[t - 2], hist[t - 3], hist[t - 3:t].mean(), hist[:t].mean()]


def _predict_panel(name: str, panel: np.ndarray) -> np.ndarray:
    """Next value for each row of a (series x months) panel. ML models pool all series."""
    n = panel.shape[1]
    if name == "Average so far":
        out = panel.mean(axis=1)
    elif name == "3-month average":
        out = panel[:, -3:].mean(axis=1)
    elif name == "Last month":
        out = panel[:, -1]
    else:
        X = [_features(row, t) for row in panel for t in range(3, n)]
        y = [row[t] for row in panel for t in range(3, n)]
        out = _estimator(name).fit(X, y).predict([_features(row, n) for row in panel])
    return np.clip(out, 0, None)


def _backtest(panel: np.ndarray, start: int) -> dict[str, np.ndarray]:
    n = panel.shape[1]
    return {m: np.column_stack([_predict_panel(m, panel[:, :t]) for t in range(start, n)])
            for m in BASELINES + ML}


def _score(actual: np.ndarray, preds: dict) -> pd.DataFrame:
    rows = {}
    for m, p in preds.items():
        e = actual - p
        rows[m] = {"MAE": np.abs(e).mean(), "RMSE": np.sqrt((e ** 2).mean()),
                   "WAPE %": np.abs(e).sum() / max(np.abs(actual).sum(), 1e-9) * 100}
    out = pd.DataFrame(rows).T.sort_values("MAE")
    out.index.name = "Model"
    return out


def _roll(name: str, panel: np.ndarray, horizon: int) -> np.ndarray:
    work = panel.copy()
    for _ in range(horizon):
        work = np.column_stack([work, _predict_panel(name, work)])
    return work[:, -horizon:]


def _training_rows(df: pd.DataFrame, exclude_bulk: bool) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    df = complete_months(df)
    months = pd.date_range(df["month"].min(), df["month"].max(), freq="MS")
    return (df[~df["bulk"]] if exclude_bulk else df), months


def sales_forecast(df: pd.DataFrame, target: str = "sales", horizon: int = 3,
                   exclude_bulk: bool = True) -> Forecast | None:
    rows, months = _training_rows(df, exclude_bulk)
    if len(months) < MIN_MONTHS:
        return None
    s = rows.groupby("month")[target].sum().reindex(months, fill_value=0).astype(float)
    panel = s.to_numpy()[None, :]
    start = max(5, len(months) - 12)
    preds = _backtest(panel, start)
    scores = _score(panel[:, start:], preds)
    best = scores.index[0]
    fut = _roll(best, panel, horizon)[0]
    spread = 1.28 * scores.loc[best, "RMSE"]  # about 80% if errors are roughly normal
    idx = pd.date_range(months[-1] + pd.DateOffset(months=1), periods=horizon, freq="MS")
    future = pd.DataFrame({"forecast": fut, "low": np.clip(fut - spread, 0, None), "high": fut + spread}, index=idx)
    bt = pd.DataFrame({m: p[0] for m, p in preds.items()}, index=months[start:])
    bt.insert(0, "Actual", panel[0, start:])
    return Forecast(s, future, scores, bt, best,
                    bool(best in ML and scores.loc[best, "MAE"] < scores.loc["Average so far", "MAE"]))


@dataclass
class DemandForecast:
    history: pd.DataFrame       # product x month units
    future: pd.DataFrame        # product x future month units
    scores: pd.DataFrame
    best: str


def product_demand(df: pd.DataFrame, horizon: int = 3) -> DemandForecast | None:
    """One pooled model over all products; bulk orders are always excluded."""
    rows, months = _training_rows(df, True)
    if len(months) < MIN_MONTHS:
        return None
    hist = (rows.pivot_table(index="product", columns="month", values="quantity", aggfunc="sum", fill_value=0)
            .reindex(columns=months, fill_value=0).astype(float))
    panel = hist.to_numpy()
    start = max(5, len(months) - 12)
    scores = _score(panel[:, start:], _backtest(panel, start))
    best = scores.index[0]
    idx = pd.date_range(months[-1] + pd.DateOffset(months=1), periods=horizon, freq="MS")
    return DemandForecast(hist, pd.DataFrame(_roll(best, panel, horizon), index=hist.index, columns=idx), scores, best)
