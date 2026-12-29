#!/usr/bin/env python3
"""Fetch open tenders from TED matching a design studio's CPV codes and write tenders.json.

Run twice a week (see update-tenders.yml). Keeps each tender's first_seen date between runs,
so the app can highlight new entries. Add more sources by writing another fetch_xxx() that
returns tenders in the same format and adding it to SOURCES.

NOTE: written from the TED Search API docs (POST /v3/notices/search, no authentication) but
not run against the live API yet. If a field name is rejected, the error message from TED
lists the valid ones: adjust FIELDS and the mapping in fetch_ted().
"""
import json, pathlib, datetime as dt, requests

OUT = pathlib.Path("tenders.json")
URL = "https://api.ted.europa.eu/v3/notices/search"
CPV = ["79822500", "79810000", "79820000", "79970000", "79341000", "79342000",
       "79952000", "79950000", "92312000", "92000000", "22000000", "22462000"]
BASE_FIELDS = ["publication-number", "notice-title", "buyer-name", "buyer-country",
               "buyer-city", "publication-date", "deadline-receipt-tender-date-lot",
               "classification-cpv"]
VALUE_FIELDS = ["estimated-value-lot", "estimated-value-cur-lot"]
A3 = {"PRT": "PT", "ESP": "ES", "FRA": "FR", "ITA": "IT", "DEU": "DE", "GBR": "UK", "IRL": "IE",
      "NLD": "NL", "BEL": "BE", "LUX": "LU", "AUT": "AT", "CHE": "CH", "DNK": "DK", "SWE": "SE",
      "NOR": "NO", "FIN": "FI", "ISL": "IS", "POL": "PL", "CZE": "CZ", "SVK": "SK", "HUN": "HU",
      "ROU": "RO", "BGR": "BG", "GRC": "GR", "HRV": "HR", "SVN": "SI", "EST": "EE", "LVA": "LV",
      "LTU": "LT", "MLT": "MT", "CYP": "CY", "SRB": "RS", "TUR": "TR"}


def txt(v):
    """Multilingual dicts and lists from TED -> one string (English first)."""
    if isinstance(v, dict):
        for k in ("eng", "ENG", "por", "POR"):
            if k in v:
                return txt(v[k])
        return txt(next(iter(v.values()), ""))
    if isinstance(v, list):
        return txt(v[0]) if v else ""
    return "" if v is None else str(v)


def num(v):
    try:
        return float(txt(v))
    except ValueError:
        return None


def fetch_ted():
    fields = BASE_FIELDS + VALUE_FIELDS
    query = f"classification-cpv IN ({' '.join(CPV)})"
    out, page = [], 1
    while page <= 10:
        body = {"query": query, "fields": fields, "page": page, "limit": 100,
                "scope": "ACTIVE", "paginationMode": "PAGE_NUMBER"}
        r = requests.post(URL, json=body, timeout=60)
        if r.status_code == 400 and page == 1 and VALUE_FIELDS[0] in fields:
            print("Value fields rejected, retrying without them:", r.text[:300])
            fields = BASE_FIELDS
            continue
        r.raise_for_status()
        notices = r.json().get("notices", [])
        if not notices:
            break
        for n in notices:
            pn = n["publication-number"]
            out.append({
                "id": "TED-" + pn,
                "title": txt(n.get("notice-title")),
                "buyer": txt(n.get("buyer-name")),
                "city": txt(n.get("buyer-city")),
                "country": A3.get(txt(n.get("buyer-country")), txt(n.get("buyer-country"))[:2]),
                "cpv": [str(c) for c in (n.get("classification-cpv") or [])][:5],
                "value": num(n.get("estimated-value-lot")),
                "currency": txt(n.get("estimated-value-cur-lot")) or "EUR",
                "deadline": txt(n.get("deadline-receipt-tender-date-lot"))[:10],
                "source": "TED",
                "url": f"https://ted.europa.eu/en/notice/-/detail/{pn}",
                "desc": "",
            })
        page += 1
    return out


SOURCES = [fetch_ted]  # add fetch_base_pt, fetch_uk, ... here

if __name__ == "__main__":
    today = dt.date.today().isoformat()
    old = {t["id"]: t for t in json.loads(OUT.read_text())["tenders"]} if OUT.exists() else {}
    tenders = []
    for src in SOURCES:
        try:
            tenders += src()
        except Exception as e:  # one broken source should not wipe the others
            print(f"{src.__name__} failed: {e}")
    for t in tenders:
        t["first_seen"] = old.get(t["id"], {}).get("first_seen", today)
    tenders = [t for t in tenders if t["deadline"] >= today]
    tenders.sort(key=lambda t: (t["first_seen"], t["deadline"]), reverse=True)
    OUT.write_text(json.dumps({"generated": dt.datetime.now(dt.timezone.utc).isoformat(),
                               "sources": ["TED"], "tenders": tenders}, ensure_ascii=False, indent=1))
    print(len(tenders), "tenders written")
