"""FastAPI backend.  Run:  python -m uvicorn main:app --reload"""
import threading
import time
from contextlib import asynccontextmanager

import requests
from fastapi import FastAPI, HTTPException

from database import connect, init_db, is_stale, needs_refresh
from fetcher import CURRENCY, PUBLIC_INDICATORS, refresh_all


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if needs_refresh():  # first run: download data automatically
        count, failed = refresh_all()
        print(f"First run: saved {count} rows. Failed: {failed or 'none'}")
    elif is_stale():  # keep year-by-year data fresh automatically
        threading.Thread(target=refresh_all, daemon=True).start()
    yield


app = FastAPI(title="Economy Dashboard API", lifespan=lifespan)

LATEST_SQL = """
SELECT o.country, o.indicator, o.value, o.year
FROM observations o
JOIN (SELECT country, indicator, MAX(year) AS y
      FROM observations GROUP BY country, indicator) m
  ON o.country = m.country AND o.indicator = m.indicator AND o.year = m.y
"""


def country_names():
    with connect() as db:
        return {r["code"]: r["name"] for r in db.execute("SELECT code, name FROM countries")}


# ---- live exchange rates (free, no key). Falls back to the World Bank rate. ----
_live = {"time": 0.0, "rates": {}, "date": ""}


def live_rates():
    if _live["rates"] and time.time() - _live["time"] < 3600:
        return _live
    try:
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=10)
        r.raise_for_status()
        data = r.json()
        if data.get("result") == "success":
            _live.update(time=time.time(), rates=data["rates"],
                         date=str(data.get("time_last_update_utc", ""))[:16])
    except (requests.RequestException, ValueError):
        pass
    return _live


@app.get("/api/years")
def years():
    """All years present in the database, newest first."""
    with connect() as db:
        rows = db.execute("SELECT DISTINCT year FROM observations ORDER BY year DESC").fetchall()
    return [r["year"] for r in rows]


@app.get("/api/latest")
def latest(year: int | None = None):
    """Latest available value (or a specific year's value) of every indicator for every country."""
    names = country_names()
    out = {c: {"code": c, "country": n, "currency": CURRENCY.get(c)}
           for c, n in names.items()}
    with connect() as db:
        rows = (
            db.execute(LATEST_SQL)
            if year is None
            else db.execute(
                "SELECT country, indicator, value, year FROM observations WHERE year = ?",
                (year,),
            )
        )
        for r in rows:
            if r["country"] in out and r["indicator"] in PUBLIC_INDICATORS:
                out[r["country"]][r["indicator"]] = round(r["value"], 2)
                out[r["country"]][r["indicator"] + "_year"] = r["year"]
    return list(out.values())


@app.get("/api/history/{code}/{indicator}")
def history(code: str, indicator: str):
    if code not in country_names() or indicator not in PUBLIC_INDICATORS:
        raise HTTPException(404, "Unknown country or indicator")
    with connect() as db:
        rows = db.execute(
            "SELECT year, value FROM observations "
            "WHERE country=? AND indicator=? ORDER BY year",
            (code, indicator),
        ).fetchall()
    return [{"year": r["year"], "value": round(r["value"], 2)} for r in rows]


@app.get("/api/series/{indicator}")
def series(indicator: str):
    """Every country's yearly values for one indicator (for trend charts)."""
    if indicator not in PUBLIC_INDICATORS:
        raise HTTPException(404, "Unknown indicator")
    names = country_names()
    with connect() as db:
        rows = db.execute(
            "SELECT country, year, value FROM observations "
            "WHERE indicator=? ORDER BY country, year", (indicator,)
        ).fetchall()
    return [{"code": r["country"], "country": names[r["country"]],
             "year": r["year"], "value": round(r["value"], 2)}
            for r in rows if r["country"] in names]


@app.get("/api/convert")
def convert(from_code: str, to_code: str, amount: float):
    """Amount is in the FROM country's currency.

    exchange_amount = plain currency swap (live rate when available).
    cost_equivalent_local = amount x PPP(to) / PPP(from): what you need in the
    new country to buy the same basket. It does not depend on exchange rates."""
    names = country_names()
    for code in (from_code, to_code):
        if code not in names:
            raise HTTPException(404, f"Unknown country {code}")
        if code not in CURRENCY:
            raise HTTPException(404, f"No currency set for {names[code]}")

    gdp_ppp, private_ppp, wb_rate = {}, {}, {"USA": 1.0}
    with connect() as db:
        for r in db.execute(LATEST_SQL):
            if r["indicator"] == "ppp_gdp":
                gdp_ppp[r["country"]] = r["value"]
            elif r["indicator"] == "ppp_private":
                private_ppp[r["country"]] = r["value"]
            elif r["indicator"] == "exchange_rate":
                wb_rate[r["country"]] = r["value"]
    ppp = {**gdp_ppp, **private_ppp}
    ppp.setdefault("USA", 1.0)

    live = live_rates()
    rates, live_used = {}, []
    for code in (from_code, to_code):
        cur = CURRENCY[code]
        if cur in live["rates"]:
            rates[code] = live["rates"][cur]
            live_used.append(code)
        elif code in wb_rate:
            rates[code] = wb_rate[code]

    missing = []
    for code in (from_code, to_code):
        if code not in rates:
            missing.append(f"exchange rate of {names[code]}")
        if code not in ppp:
            missing.append(f"price data (PPP) of {names[code]}")

    out = {"from_currency": CURRENCY[from_code], "to_currency": CURRENCY[to_code],
           "missing": missing}
    if len(rates) == 2:
        usd = amount / rates[from_code]
        out.update({
            "rate_from": round(rates[from_code], 4),
            "rate_to": round(rates[to_code], 4),
            "rate_source": "live" if len(live_used) == 2 else "World Bank yearly average",
            "rate_date": live["date"] if len(live_used) == 2 else "",
            "amount_in_usd": round(usd, 2),
            "exchange_amount": round(usd * rates[to_code], 2),
        })
    if from_code in ppp and to_code in ppp:
        ratio = ppp[to_code] / ppp[from_code]
        local = amount * ratio
        out["ppp_ratio"] = round(ratio, 4)
        out["cost_equivalent_local"] = round(local, 2)
        if out.get("exchange_amount"):
            out["cost_ratio"] = round(local / out["exchange_amount"], 4)
            out["cost_equivalent_usd"] = round(local / rates[to_code], 2)
    return out


@app.post("/api/refresh")
def refresh():
    """Re-download everything from the World Bank."""
    count, failed = refresh_all()
    return {"rows_saved": count, "failed": failed}
