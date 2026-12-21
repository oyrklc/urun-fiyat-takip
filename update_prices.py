#!/usr/bin/env python3
"""prices.json içindeki tüm ürün linklerinin güncel fiyatlarını çekip günceller."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "prices.json"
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


def now_iso() -> str:
    return datetime.now(TR_TZ).isoformat(timespec="seconds")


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

    # Genel fiyat seçici yedek
    for sel in ("[itemprop='price']", ".product-price", ".current-price", ".sale-price"):
        el = soup.select_one(sel)
        if el:
            candidate = el.get("content") or el.get_text(" ", strip=True)
            p = parse_price(candidate)
            if p is not None:
                return p

    return None


def fetch_price(url: str, timeout: int = 20) -> tuple[float | None, str]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return None, f"Bağlantı hatası: {exc}"

    html = resp.text
    soup = BeautifulSoup(html, "html.parser")

    for method_name, extractor in (
        ("JSON-LD", lambda: extract_from_json_ld(soup)),
        ("Meta", lambda: extract_from_meta(soup)),
        ("Mağaza seçici", lambda: extract_store_specific(url, html, soup)),
    ):
        price = extractor()
        if price is not None:
            return price, f"{method_name} üzerinden okundu"

    return None, "Sayfa açıldı ama fiyat alanı bulunamadı (site koruması veya yapı değişikliği olabilir)."


def update_all(dry_run: bool = False) -> dict[str, Any]:
    if not DATA_FILE.exists():
        raise FileNotFoundError(f"Veri dosyası bulunamadı: {DATA_FILE}")

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    products = data.get("products")
    if products is None and isinstance(data.get("shoes"), list):
        products = data["shoes"]
        data["products"] = products

    timestamp = now_iso()
    results = []
    any_changed = False

    for product in products or []:
        url = (product.get("url") or "").strip()
        name = product.get("name") or f"Ürün {product.get('id', 0) + 1}"
        if not url:
            results.append({"id": product.get("id"), "name": name, "status": "skipped", "message": "URL boş"})
            continue

        new_price, info = fetch_price(url)
        if new_price is None:
            results.append({"id": product.get("id"), "name": name, "status": "error", "message": info})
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
                    "productName": name,
                    "oldPrice": old_price,
                    "newPrice": new_price,
                    "note": f"Otomatik güncelleme ({info})",
                    "timestamp": timestamp,
                }
            )
            results.append(
                {
                    "id": product.get("id"),
                    "name": name,
                    "status": "updated",
                    "oldPrice": old_price,
                    "newPrice": new_price,
                    "message": f"Fiyat güncellendi: {old_price} -> {new_price} TL",
                }
            )
        else:
            product["updatedAt"] = timestamp
            results.append(
                {
                    "id": product.get("id"),
                    "name": name,
                    "status": "unchanged",
                    "price": new_price,
                    "message": f"Değişiklik yok ({new_price} TL)",
                }
            )

    data["lastCheckedAt"] = timestamp
    if not dry_run:
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"ok": True, "changed": any_changed, "checkedAt": timestamp, "results": results, "data": data}


def main() -> int:
    parser = argparse.ArgumentParser(description="Ürün fiyatlarını kontrol et ve prices.json dosyasını güncelle.")
    parser.add_argument("--dry-run", action="store_true", help="Dosyayı değiştirmeden sadece sonucu yazdır.")
    args = parser.parse_args()

    summary = update_all(dry_run=args.dry_run)
    print(f"[{summary['checkedAt']}] Kontrol tamamlandı:")
    for item in summary["results"]:
        print(f" - {item['name']}: {item['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
