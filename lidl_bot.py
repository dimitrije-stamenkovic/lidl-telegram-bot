#!/usr/bin/env python3
"""Šalje nove Lidl Srbija ponude za izabrane brendove na Telegram kanal."""
import argparse
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# "PARKSIDE" pokriva i "PARKSIDE PERFORMANCE", ali ne i igračke "LUPILU × PARKSIDE".
DEFAULT_BRANDS = "PARKSIDE,LIVARNO,SILVERCREST,ERNESTO"

BASE_URL = "https://www.lidl.rs"
TZ = ZoneInfo("Europe/Belgrade")
STATE_FILE = Path(__file__).with_name("state.json")
PAGE_SIZE = 60  # API ne vraća više od 60 po stranici, šta god da se traži
MAX_CHARS = 4000  # Telegram limit je 4096
MAX_ITEMS = 40  # Telegram limit je 100 entiteta po poruci, a stavka troši 2


def request_json(url, data=None):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def search(query, offset):
    params = urllib.parse.urlencode({
        "q": query, "assortment": "RS", "locale": "sr_RS", "version": "v2.0.0",
        "fetchsize": PAGE_SIZE, "offset": offset,
    })
    for attempt in range(3):
        try:
            return request_json(f"{BASE_URL}/q/api/search?{params}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def brand_matches(name, brand):
    name, brand = name.upper(), brand.upper()
    return name == brand or name.startswith(brand + " ")


def parse_product(data):
    """Izdvaja potrebna polja. Cena je None ako je Lidl nije objavio."""
    price = data.get("price") or {}
    amount, old, note = price.get("price"), price.get("oldPrice"), ""
    if amount is None:
        # Neki proizvodi imaju samo Lidl Plus cenu.
        for region in (data.get("regionsPrices") or {}).values():
            plus = region.get("currentLidlPlusPrice") or {}
            plus_price = plus.get("price") or {}
            if plus_price.get("price") is not None:
                amount, old = plus_price["price"], plus_price.get("oldPrice")
                note = "uz Lidl Plus"
                break
    return {
        "code": str(data["productId"]),
        "name": data["fullTitle"],
        "url": BASE_URL + data["canonicalPath"],
        "price": amount,
        "old_price": old,
        "note": note,
        "start": data.get("storeStartDate"),
        "end": data.get("storeEndDate"),
    }


def fetch_products(brands):
    products = {}
    for brand in brands:
        offset = 0
        while True:
            page = search(brand, offset)
            for item in page.get("items", []):
                data = item.get("gridbox", {}).get("data", {})
                # Pretraga vraća i slične proizvode, zato se proverava brend.
                if brand_matches((data.get("brand") or {}).get("name") or "", brand):
                    product = parse_product(data)
                    products[product["code"]] = product
            offset += PAGE_SIZE
            if offset >= page["numFound"]:
                break
            time.sleep(1)
    return list(products.values())


def offer_key(product):
    # Isti proizvod u novom terminu je nova ponuda.
    return f"{product['code']}:{product['start']}"


def select_new(products, state, now):
    new = [p for p in products
           if offer_key(p) not in state and not (p["end"] and p["end"] < now)]
    return sorted(new, key=lambda p: (p["start"] or 0, p["name"]))


def format_price(value):
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return text.removesuffix(",00") + " din"


def format_dates(start, end):
    def day(ts):
        d = datetime.fromtimestamp(ts, TZ)
        return f"{d.day}.{d.month}.{d.year}."

    if start and end:
        first, last = day(start), day(end)
        return f"samo {first}" if first == last else f"od {first} do {last}"
    if start:
        return f"od {day(start)} (kraj nije naveden)"
    return f"do {day(end)}" if end else "trajanje nije navedeno"


def format_product(p):
    price = "cena nije objavljena"
    if p["price"] is not None:
        price = f"<b>{format_price(p['price'])}</b>"
        if p["note"]:
            price += f" {p['note']}"
        if p["old_price"]:
            price += f" (redovno {format_price(p['old_price'])})"
    return (f'<a href="{html.escape(p["url"])}">{html.escape(p["name"])}</a>\n'
            f"💰 {price}\n"
            f"📅 {format_dates(p['start'], p['end'])}")


def build_messages(products):
    """Deli proizvode u poruke: lista parova (tekst, proizvodi u poruci)."""
    messages, texts, batch = [], [], []
    for p in products:
        text = format_product(p)
        if batch and (len(batch) >= MAX_ITEMS
                      or len("\n\n".join([*texts, text])) > MAX_CHARS):
            messages.append(("\n\n".join(texts), batch))
            texts, batch = [], []
        texts.append(text)
        batch.append(p)
    if batch:
        messages.append(("\n\n".join(texts), batch))
    return messages


def send_message(token, chat_id, text):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
               "link_preview_options": {"is_disabled": True}}
    for _ in range(5):
        try:
            request_json(f"https://api.telegram.org/bot{token}/sendMessage", payload)
            return
        except urllib.error.HTTPError as err:
            body = err.read().decode(errors="replace")
            if err.code != 429:
                raise RuntimeError(f"Telegram greška {err.code}: {body}") from None
            time.sleep(json.loads(body)["parameters"]["retry_after"] + 1)
    raise RuntimeError("Telegram: previše zahteva, odustajem")


def load_state():
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}


def save_state(state, now):
    # Istekle ponude više nisu potrebne; one bez kraja (null) ostaju.
    active = {k: end for k, end in state.items() if end is None or end >= now}
    STATE_FILE.write_text(json.dumps(active, indent=1, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="ispiši poruke, ne šalji ništa i ne menjaj state.json")
    args = parser.parse_args()

    brands = [b.strip() for b in (os.environ.get("BRANDS") or DEFAULT_BRANDS).split(",")
              if b.strip()]
    if not args.dry_run:
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            sys.exit("Nedostaje TELEGRAM_BOT_TOKEN ili TELEGRAM_CHAT_ID.")

    products = fetch_products(brands)
    if not products:
        # Verovatnije je da je Lidl promenio API nego da nema nijedne ponude.
        sys.exit("Nije pronađen nijedan proizvod; proveri da li se Lidl API promenio.")

    now = time.time()
    state = load_state()
    new = select_new(products, state, now)
    messages = build_messages(new)
    print(f"Pronađeno: {len(products)}, novo: {len(new)}, poruka: {len(messages)}")

    for i, (text, batch) in enumerate(messages):
        if args.dry_run:
            print(f"\n--- poruka {i + 1} ---\n{text}")
            continue
        if i:
            time.sleep(3)  # Telegram dozvoljava oko 20 poruka u minuti po kanalu
        send_message(token, chat_id, text)
        # Čuva se posle svake poruke, da prekid ne izazove duplikate.
        state.update({offer_key(p): p["end"] for p in batch})
        save_state(state, now)


if __name__ == "__main__":
    main()
