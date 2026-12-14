"""Downloads data for ALL countries from the World Bank API into SQLite."""
from datetime import date
import requests

from database import connect, mark_refreshed

BASE = "https://api.worldbank.org/v2"

# our name -> (World Bank indicator code, multiplier)
INDICATORS = {
    "inflation": ("FP.CPI.TOTL.ZG", 1),       # CPI inflation, % yoy
    "food_inflation": ("FP.CPI.FOOD.ZG", 1),  # food price inflation, % yoy
    "gdp_growth": ("NY.GDP.MKTP.KD.ZG", 1),   # GDP growth, % yoy
    "unemployment": ("SL.UEM.TOTL.ZS", 1),    # % of labour force
    "real_rate": ("FR.INR.RINR", 1),          # real interest rate, %
    "lending_rate": ("FR.INR.LEND", 1),       # lending interest rate, %
    "exchange_rate": ("PA.NUS.FCRF", 1),      # local currency units per 1 US$
    "ppp_private": ("PA.NUS.PRVT.PP", 1),     # PPP factor, private consumption
    "ppp_gdp": ("PA.NUS.PPP", 1),             # PPP factor, GDP (backup)
}

# price_level (cost index) is worked out from PPP and the exchange rate (US = 100)
PUBLIC_INDICATORS = [k for k in INDICATORS if not k.startswith("ppp_")] + ["price_level"]

# Currency codes for the converter (countries not listed are left out of it).
CURRENCY = {
    "USA": "USD", "GBR": "GBP", "JPN": "JPY", "CHN": "CNY", "IND": "INR",
    "BRA": "BRL", "TUR": "TRY", "ARG": "ARS", "NGA": "NGN", "MEX": "MXN",
    "CHE": "CHF", "CAN": "CAD", "AUS": "AUD", "NZL": "NZD", "KOR": "KRW",
    "RUS": "RUB", "ZAF": "ZAR", "SAU": "SAR", "ARE": "AED", "QAT": "QAR",
    "KWT": "KWD", "ISR": "ILS", "EGY": "EGP", "IDN": "IDR", "THA": "THB",
    "VNM": "VND", "PHL": "PHP", "MYS": "MYR", "SGP": "SGD", "HKG": "HKD",
    "PAK": "PKR", "BGD": "BDT", "LKA": "LKR", "NPL": "NPR", "KEN": "KES",
    "GHA": "GHS", "SWE": "SEK", "NOR": "NOK", "DNK": "DKK", "POL": "PLN",
    "CZE": "CZK", "HUN": "HUF", "ROU": "RON", "UKR": "UAH", "CHL": "CLP",
    "COL": "COP", "PER": "PEN",
    **{c: "EUR" for c in ("DEU", "FRA", "ITA", "ESP", "NLD", "BEL", "AUT", "IRL",
                          "PRT", "FIN", "GRC", "LUX", "SVK", "SVN", "EST", "LVA",
                          "LTU", "HRV", "CYP", "MLT")},
}


def fetch_pages(url, params=None):
    """Return every record of a World Bank list endpoint (follows the pages)."""
    records, page = [], 1
    while True:
        resp = requests.get(
            url,
            params={**(params or {}), "format": "json", "per_page": 20000, "page": page},
            timeout=60,
        )
        resp.raise_for_status()
        payload = resp.json()
        if len(payload) < 2 or not payload[1]:
            break
        records += payload[1]
        if page >= int(payload[0].get("pages", 1)):
            break
        page += 1
    return records


def refresh_countries():
    """Real countries only (regions and income groups are 'Aggregates')."""
    records = fetch_pages(f"{BASE}/country")
    rows = [(r["id"], r["name"], r["region"]["value"])
            for r in records if r["region"]["value"] != "Aggregates"]
    with connect() as db:
        db.executemany("INSERT OR REPLACE INTO countries VALUES (?, ?, ?)", rows)
    return len(rows)


def fetch_indicator(name, valid_codes):
    code, mult = INDICATORS[name]
    end_year = max(2026, date.today().year)
    records = fetch_pages(f"{BASE}/country/all/indicator/{code}", {"date": f"2012:{end_year}"})
    return [
        (r["countryiso3code"], name, int(r["date"]), r["value"] * mult)
        for r in records
        if r["value"] is not None and r["countryiso3code"] in valid_codes
    ]


def derive_price_level(db):
    """price level = PPP factor / exchange rate x 100 (the US comes out as 100)."""
    db.execute(
        "INSERT OR IGNORE INTO observations "
        "SELECT 'USA', 'exchange_rate', year, 1.0 FROM observations "
        "WHERE country = 'USA' AND indicator = 'ppp_gdp'"
    )
    for source in ("ppp_gdp", "ppp_private"):  # private consumption overrides GDP
        db.execute(
            """INSERT OR REPLACE INTO observations
               SELECT p.country, 'price_level', p.year, p.value / r.value * 100
               FROM observations p
               JOIN observations r ON r.country = p.country AND r.year = p.year
                                  AND r.indicator = 'exchange_rate'
               WHERE p.indicator = ? AND r.value > 0""",
            (source,),
        )


def refresh_all():
    """Download everything. Returns (rows_saved, list_of_failed_parts)."""
    failed = []
    try:
        refresh_countries()
    except (requests.RequestException, ValueError, KeyError) as exc:
        failed.append(f"countries: {exc}")
    with connect() as db:
        valid = {r["code"] for r in db.execute("SELECT code FROM countries")}
    if not valid:
        return 0, failed or ["countries: none downloaded"]

    rows = []
    for name in INDICATORS:
        try:
            rows += fetch_indicator(name, valid)
        except (requests.RequestException, ValueError, KeyError) as exc:
            failed.append(f"{name}: {exc}")
    if rows:
        with connect() as db:
            db.executemany(
                "INSERT OR REPLACE INTO observations VALUES (?, ?, ?, ?)", rows
            )
            derive_price_level(db)
        mark_refreshed()
    return len(rows), failed
