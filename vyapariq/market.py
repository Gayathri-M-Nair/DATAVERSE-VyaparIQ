"""Local market intelligence from OpenStreetMap, . Fictional shops appear only if chosen on the page."""
from __future__ import annotations

import math
import time

import numpy as np
import pandas as pd
import requests

from .data import DATA_DIR, DataError

DEMO_COMPETITORS = DATA_DIR / "demo" / "competitors_demo.csv"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
NOMINATIM = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "VyaparIQ-prototype/1.0"}
SOURCES = {"live": "OpenStreetMap (live)", "saved": "OpenStreetMap (saved copy)", "demo": "Demonstration data (fictional shops)", "none": "No competitor data", "upload": "Your uploaded observations"}

# offering -> OpenStreetMap shop tags
OFFERINGS = {
    "Grocery & general": ["supermarket", "convenience", "general", "grocery", "department_store", "wholesale"],
    "Fresh produce": ["greengrocer", "farm"],
    "Bakery & dairy": ["bakery", "dairy", "pastry"],
    "Stationery": ["stationery"],
    "Electronics": ["electronics", "computer", "mobile_phone"],
    "Furniture": ["furniture", "interior_decoration"],
}
CORE = "Grocery & general"
TAG_TO_OFFERING = {t: o for o, tags in OFFERINGS.items() for t in tags}
# words in the owner's own category names -> the matching external offering
CATEGORY_WORDS = {
    "Stationery": ["office suppl", "stationer"], "Electronics": ["technolog", "electronic"], "Furniture": ["furnitur"],
    "Fresh produce": ["produce", "vegetable", "fruit"], "Bakery & dairy": ["bakery", "dairy", "milk"],
    "Grocery & general": ["grocer", "staple", "snack", "beverage", "household", "personal care"],
}
CITIES = {"Ahmedabad": (23.0225, 72.5714), "Bengaluru": (12.9716, 77.5946), "Chennai": (13.0827, 80.2707),
          "Delhi": (28.6139, 77.2090), "Hyderabad": (17.3850, 78.4867), "Jaipur": (26.9124, 75.7873),
          "Kolkata": (22.5726, 88.3639), "Lucknow": (26.8467, 80.9462), "Mumbai": (19.0760, 72.8777),
          "Pune": (18.5204, 73.8567)}
THEMES = {"Price": ["price", "expensive", "costly", "cheap"], "Queues & service": ["queue", "slow", "rude", "wait"],
          "Availability": ["out of stock", "unavailable", "limited range"], "Freshness": ["stale", "not fresh", "wilted"],
          "Delivery": ["delivery"], "Opening hours": ["closes early", "closed"]}


class LiveDataError(RuntimeError):
    pass


def distance_m(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 6371000 * 2 * np.arcsin(np.sqrt(a))


def geocode(query: str) -> list[dict]:
    try:
        r = requests.get(NOMINATIM, params={"q": query, "format": "json", "limit": 5}, headers=HEADERS, timeout=12)
        r.raise_for_status()
        return [{"name": x["display_name"], "lat": float(x["lat"]), "lon": float(x["lon"])} for x in r.json()]
    except (requests.RequestException, ValueError, KeyError) as e:
        raise LiveDataError("Address search is unavailable right now.") from e


def overpass_query(lat: float, lon: float, radius: int) -> str:
    tags = "|".join(TAG_TO_OFFERING)
    return (f'[out:json][timeout:14];nwr["shop"~"^({tags})$"](around:{int(radius)},{lat:.6f},{lon:.6f});out center tags;')


def parse_overpass(payload: dict, lat: float, lon: float) -> pd.DataFrame:
    rows = []
    for el in payload.get("elements", []):
        t = el.get("tags", {})
        pos = el if "lat" in el else el.get("center", {})
        if "lat" not in pos or t.get("shop") not in TAG_TO_OFFERING:
            continue
        rows.append({"name": t.get("name") or t.get("brand") or f"Unnamed {t['shop'].replace('_', ' ')} (no name on the map)",
                     "offering": TAG_TO_OFFERING[t["shop"]], "shop_type": t["shop"].replace("_", " "),
                     "lat": pos["lat"], "lon": pos["lon"], "opening_hours": t.get("opening_hours"),
                     "website": t.get("website") or t.get("contact:website"), "delivery": t.get("delivery"),
                     "brand": t.get("brand"), "address": _address(t),
                     "osm_url": f"https://www.openstreetmap.org/{el['type']}/{el['id']}" if {"type", "id"} <= set(el) else None, "rating": np.nan, "review_count": np.nan, "price_index": np.nan, "review_text": None})
    return _finish(pd.DataFrame(rows, columns=COLUMNS), lat, lon)


COLUMNS = ["name", "offering", "shop_type", "lat", "lon", "address", "osm_url", "opening_hours", "website", "delivery", "brand",
           "rating", "review_count", "price_index", "review_text"]


def _address(t: dict) -> str | None:
    street = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x)
    return ", ".join(x for x in (street, t.get("addr:suburb"), t.get("addr:postcode")) if x) or None


def from_saved(records: list[dict], lat: float, lon: float) -> pd.DataFrame:
    return _finish(pd.DataFrame(records).reindex(columns=COLUMNS), lat, lon)


def _finish(c: pd.DataFrame, lat, lon) -> pd.DataFrame:
    c = c.copy()
    c["distance_m"] = distance_m(lat, lon, c["lat"].astype(float), c["lon"].astype(float)) if len(c) else pd.Series(dtype=float)
    return c.sort_values("distance_m").reset_index(drop=True)


def fetch_live(lat: float, lon: float, radius: int, pause: float = 10, limit: float = 50) -> pd.DataFrame:
    """Try each public server twice. They are often busy for a few seconds and ask callers to wait 10."""
    err, start = None, time.monotonic()
    for attempt, url in enumerate(OVERPASS * 2):
        if attempt == len(OVERPASS):
            time.sleep(pause)
        if time.monotonic() - start > limit:
            break
        try:
            r = requests.post(url, data={"data": overpass_query(lat, lon, radius)}, headers=HEADERS, timeout=(5, 15))
            r.raise_for_status()
            payload = r.json()
            if "remark" in payload and not payload.get("elements"):
                raise ValueError(payload["remark"])
            return parse_overpass(payload, lat, lon)
        except (requests.RequestException, ValueError) as e:
            err = e
    raise LiveDataError("OpenStreetMap could not be reached.") from err


def load_demo(lat: float, lon: float, radius: int) -> pd.DataFrame:
    """Fictional stores placed around the chosen point by metre offsets."""
    d = pd.read_csv(DEMO_COMPETITORS, comment="#")
    d["lat"] = lat + d["north_m"] / 111320
    d["lon"] = lon + d["east_m"] / (111320 * math.cos(math.radians(lat)))
    d = _finish(d.reindex(columns=COLUMNS), lat, lon)
    return d[d["distance_m"] <= radius].reset_index(drop=True)


def load_upload(source, lat: float, lon: float, radius: int) -> pd.DataFrame:
    try:
        d = pd.read_csv(source, comment="#")
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
        raise DataError(f"The competitor file could not be read ({e}).") from e
    d.columns = [str(c).strip().lower().replace(" ", "_") for c in d.columns]
    if {"name", "offering", "lat", "lon"} - set(d.columns):
        raise DataError("Competitor file needs the columns: name, offering, lat, lon.")
    unknown = set(d["offering"].dropna()) - set(OFFERINGS)
    if unknown:
        raise DataError(f"Unknown offering: {', '.join(map(str, unknown))}. Use one of: {', '.join(OFFERINGS)}.")
    d = d.reindex(columns=COLUMNS)
    for c in ["lat", "lon", "rating", "review_count", "price_index"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = _finish(d.dropna(subset=["lat", "lon", "offering"]), lat, lon)
    return d[d["distance_m"] <= radius].reset_index(drop=True)


def competition(c: pd.DataFrame, radius: int) -> dict:
    core = c[c["offering"] == CORE]
    density = len(core) / (math.pi * (radius / 1000) ** 2)
    level = "Low" if density < 2 else "Moderate" if density < 8 else "High"
    listed = int(c["opening_hours"].notna().sum())
    out = {"direct_competitors": len(core), "all_shops": len(c), "radius_m": radius, "low_coverage": len(c) < 5, "density_per_km2": round(density, 1), "level": level,
           "nearest_name": core.iloc[0]["name"] if len(core) else None,
           "nearest_m": round(float(core.iloc[0]["distance_m"])) if len(core) else None,
           "with_opening_hours": listed, "with_website": int(c["website"].notna().sum()),
           "with_delivery": int(c["delivery"].astype("string").str.lower().eq("yes").sum())}
    rated = core[core["rating"].notna()]
    if len(rated):
        out["avg_rating"] = round(float(rated["rating"].mean()), 1)
    priced = core[core["price_index"].notna()]
    if len(priced):
        out["avg_price_index"] = round(float(priced["price_index"].mean()))
    return out


def review_themes(c: pd.DataFrame) -> pd.Series:
    text = c["review_text"].dropna().astype(str).str.lower()
    counts = {k: sum(any(w in t for w in ws) for t in text) for k, ws in THEMES.items()}
    return pd.Series(counts, dtype=int).loc[lambda s: s > 0].sort_values(ascending=False)


def match_category(category: str) -> str | None:
    low = str(category).lower()
    return next((o for o, ws in CATEGORY_WORDS.items() if any(w in low for w in ws)), None)


def opportunities(c: pd.DataFrame, categories: pd.DataFrame) -> pd.DataFrame:
    """Join external scarcity with the owner's own category margins.

    score = 60% scarcity (1 / (1 + shops nearby)) + 40% own margin relative to the best category.
    Offerings the owner has never sold get the scarcity part only.
    """
    own: dict[str, list] = {}
    for cat in categories.index:
        o = match_category(cat)
        if o:
            own.setdefault(o, []).append(cat)
    best_margin = max(categories["margin_pct"].max(), 1e-9)
    rows = []
    for o in OFFERINGS:
        near = c[c["offering"] == o]
        cats = own.get(o, [])
        sub = categories.loc[cats]
        margin = float(sub["profit"].sum() / sub["sales"].sum() * 100) if cats else None
        scarcity = 1 / (1 + len(near))
        score = 60 * scarcity + (40 * max(margin, 0) / best_margin if cats else 0)
        gap = "None mapped" if len(near) == 0 else "Few" if len(near) <= 2 else "Well served"
        rows.append({"offering": o, "nearby": len(near), "nearest_m": round(float(near["distance_m"].min())) if len(near) else None,
                     "supply": gap, "own_category": ", ".join(map(str, cats)) or None, "own_margin_pct": margin,
                     "own_profit": float(sub["profit"].sum()) if cats else None, "score": round(score)})
    return pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)
