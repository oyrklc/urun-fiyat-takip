#!/usr/bin/env python3
"""links.txt içindeki tüm ürün linklerini okuyup fiyat ve başlıkları prices.json dosyasına yazar."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "prices.json"
LINKS_FILE = BASE_DIR / "links.txt"
TR_TZ = timezone(timedelta(hours=3))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

STORE_MAP = {
    "trendyol.com": "Trendyol",
    "hepsiburada.com": "Hepsiburada",
    "amazon.com.tr": "Amazon",
    "amazon.com": "Amazon",
    "n11.com": "n11",
    "sneaksup.com": "Sneaks Up",
    "superstep.com": "SuperStep",
    "nike.com": "Nike",
    "adidas.com": "Adidas",
    "puma.com": "Puma",
    "boyner.com": "Boyner",
    "flo.com": "FLO",
    "decathlon.com": "Decathlon",
    "vatanbilgisayar.com": "Vatan Bilgisayar",
    "mediamarkt.com": "MediaMarkt",
    "teknosa.com": "Teknosa",
    "zara.com": "Zara",
    "lcw.com": "LC Waikiki",
    "defacto.com": "DeFacto",
}


def now_iso() -> str:
    return datetime.now(TR_TZ).isoformat(timespec="seconds")


def detect_store(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
        host = host.lower().removeprefix("www.")
        for key, name in STORE_MAP.items():
            if key in host:
                return name
        return host.split(".")[0].capitalize() if host else "Mağaza"
    except Exception:
        return "Mağaza"


def parse_price(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        val = float(value)
        return round(val, 2) if val > 0 else None

    text = str(value).strip()
    if not text:
        return None

    match = re.search(r"(\d{1,3}(?:[.\s]\d{3})*(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)", text)
    if not match:
        return None
    s = match.group(1).replace(" ", "")

    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") == 1 and len(s.split(".")[1]) == 3:
        s = s.replace(".", "")

    try:
        num = float(s)
    except ValueError:
        return None
    return round(num, 2) if num > 0 else None


def extract_title(soup: BeautifulSoup, fallback: str) -> str:
    for attrs in ({"property": "og:title"}, {"name": "twitter:title"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            title = tag["content"].strip()
            title = re.sub(r"\s*[-|–]\s*(Trendyol|Hepsiburada|Sneaks Up|n11|Amazon.*|Boyner).*$", "", title, flags=re.I)
            if title:
                return title[:90]
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
        title = re.sub(r"\s*[-|–]\s*(Trendyol|Hepsiburada|Sneaks Up|n11|Amazon.*|Boyner).*$", "", title, flags=re.I)
        if title:
            return title[:90]
    return fallback


def extract_from_json_ld(soup: BeautifulSoup) -> float | None:
    def search_obj(obj: Any) -> float | None:
        if isinstance(obj, dict):
            offers = obj.get("offers")
            if isinstance(offers, dict):
                for key in ("price", "lowPrice", "highPrice"):
                    p = parse_price(offers.get(key))
                    if p is not None:
                        return p
            elif isinstance(offers, list):
                for item in offers:
                    p = search_obj(item)
                    if p is not None:
                        return p
            for key in ("price", "lowPrice"):
                if key in obj:
                    p = parse_price(obj.get(key))
                    if p is not None:
                        return p
            for val in obj.values():
                p = search_obj(val)
                if p is not None:
                    return p
        elif isinstance(obj, list):
            for item in obj:
                p = search_obj(item)
                if p is not None:
                    return p
        return None

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text(strip=True)
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        price = search_obj(data)
        if price is not None:
            return price
    return None


def extract_from_meta(soup: BeautifulSoup) -> float | None:
    for attrs in (
        {"property": "product:price:amount"},
        {"property": "og:price:amount"},
        {"name": "twitter:data1"},
        {"itemprop": "price"},
    ):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            p = parse_price(tag["content"])
            if p is not None:
                return p
    return None


def extract_store_specific(url: str, html: str, soup: BeautifulSoup) -> float | None:
    lower = url.lower()

    if "trendyol.com" in lower:
        for pat in (
            r'"discountedPrice"\s*:\s*\{\s*"text"\s*:\s*"[^"]*"\s*,\s*"value"\s*:\s*([\d.]+)',
            r'"sellingPrice"\s*:\s*\{\s*"text"\s*:\s*"[^"]*"\s*,\s*"value"\s*:\s*([\d.]+)',
            r'"discountedPrice"\s*:\s*([\d.]+)',
            r'"sellingPrice"\s*:\s*([\d.]+)',
        ):
            m = re.search(pat, html)
            if m:
                p = parse_price(m.group(1))
                if p is not None:
                    return p
        el = soup.select_one(".prc-dsc, .prc-slg")
        if el:
            p = parse_price(el.get_text(" ", strip=True))
            if p is not None:
                return p

    if "hepsiburada.com" in lower:
        el = soup.select_one('[data-test-id="price-current-price"], .product-price-wrapper')
        if el:
            p = parse_price(el.get_text(" ", strip=True))
            if p is not None:
                return p

    if "amazon.com.tr" in lower:
        el = soup.select_one(".a-price .a-offscreen")
        if el:
            p = parse_price(el.get_text(" ", strip=True))
            if p is not None:
                return p

    if "sneaksup.com" in lower:
        for sel in (".product-price-new", ".product-price", "[data-price]", ".price-sales", ".new-price"):
            el = soup.select_one(sel)
            if el:
                candidate = el.get("data-price") or el.get_text(" ", strip=True)
                p = parse_price(candidate)
                if p is not None:
                    return p

    for sel in ("[itemprop='price']", ".product-price", ".current-price", ".sale-price"):
        el = soup.select_one(sel)
        if el:
            candidate = el.get("content") or el.get_text(" ", strip=True)
            p = parse_price(candidate)
            if p is not None:
                return p

    return None


def fetch_product(url: str, fallback_name: str, timeout: int = 20) -> tuple[float | None, str, str]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return None, fallback_name, f"Bağlantı hatası: {exc}"

    html = resp.text
    soup = BeautifulSoup(html, "html.parser")
    title = extract_title(soup, fallback_name)

    for method_name, extractor in (
        ("JSON-LD", lambda: extract_from_json_ld(soup)),
        ("Meta", lambda: extract_from_meta(soup)),
        ("Mağaza seçici", lambda: extract_store_specific(url, html, soup)),
    ):
        price = extractor()
        if price is not None:
            return price, title, f"{method_name} üzerinden okundu"

    return None, title, "Sayfa açıldı ama fiyat alanı bulunamadı."


def read_links() -> list[str]:
    if not LINKS_FILE.exists():
        return []
    links: list[str] = []
    seen: set[str] = set()
    for line in LINKS_FILE.read_text(encoding="utf-8").splitlines():
        url = line.strip()
        if not url or url.startswith("#"):
            continue
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if url not in seen:
            seen.add(url)
            links.append(url)
    return links


def update_all(dry_run: bool = False) -> dict[str, Any]:
    if DATA_FILE.exists():
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    else:
        data = {"isSample": False, "nextId": 0, "products": [], "history": []}

    existing_products = data.get("products") or []
    by_url = {(p.get("url") or "").strip(): p for p in existing_products if p.get("url")}
    next_id = max([int(p.get("id", -1)) for p in existing_products] + [int(data.get("nextId", 0)) - 1]) + 1

    links = read_links()
    if links:
        synced_products = []
        for url in links:
            if url in by_url:
                synced_products.append(by_url[url])
            else:
                synced_products.append(
                    {
                        "id": next_id,
                        "name": f"{detect_store(url)} Ürünü",
                        "store": detect_store(url),
                        "category": "Genel",
                        "url": url,
                        "price": None,
                        "previousPrice": None,
                        "note": "links.txt üzerinden eklendi",
                        "updatedAt": None,
                    }
                )
                next_id += 1
        data["products"] = synced_products
        data["nextId"] = next_id

    timestamp = now_iso()
    results = []
    any_changed = False

    for product in data.get("products", []):
        url = (product.get("url") or "").strip()
        fallback_name = product.get("name") or f"Ürün {product.get('id', 0) + 1}"
        if not url:
            continue

        new_price, title, info = fetch_product(url, fallback_name)
        if title and (not product.get("name") or product["name"].endswith("Ürünü")):
            product["name"] = title
            any_changed = True

        if new_price is None:
            results.append({"id": product.get("id"), "name": product["name"], "status": "error", "message": info})
            continue

        old_price = product.get("price")
        changed = old_price is None or abs(float(old_price) - new_price) >= 0.01

        if changed:
            any_changed = True
            product["previousPrice"] = old_price
            product["price"] = new_price
            product["updatedAt"] = timestamp
            data.setdefault("history", []).append(
                {
                    "id": f"auto-{product.get('id')}-{int(datetime.now(TR_TZ).timestamp())}",
                    "productId": product.get("id"),
                    "productName": product["name"],
                    "oldPrice": old_price,
                    "newPrice": new_price,
                    "note": f"Otomatik güncelleme ({info})",
                    "timestamp": timestamp,
                }
            )
            results.append({"id": product.get("id"), "name": product["name"], "status": "updated", "message": f"{old_price} -> {new_price} TL"})
        else:
            product["updatedAt"] = timestamp
            results.append({"id": product.get("id"), "name": product["name"], "status": "unchanged", "message": f"Değişiklik yok ({new_price} TL)"})

    data["lastCheckedAt"] = timestamp
    if not dry_run:
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"ok": True, "changed": any_changed, "checkedAt": timestamp, "results": results, "data": data}


def main() -> int:
    parser = argparse.ArgumentParser(description="links.txt ürünlerini kontrol edip prices.json dosyasını güncelle.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    summary = update_all(dry_run=args.dry_run)
    print(f"[{summary['checkedAt']}] Kontrol tamamlandı:")
    for item in summary["results"]:
        print(f" - {item['name']}: {item['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
