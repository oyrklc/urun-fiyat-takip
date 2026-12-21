#!/usr/bin/env python3
"""Yerel web arayüzü + ürün ekleme/silme/canlı fiyat yenileme sunucusu."""

from __future__ import annotations

import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from update_prices import DATA_FILE, update_all

BASE_DIR = Path(__file__).resolve().parent


class PriceTrackerHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def end_headers(self):
        if self.path.startswith("/prices.json") or self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def _send_json(self, code: int, body: dict):
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        if self.path == "/api/refresh":
            try:
                summary = update_all(dry_run=False)
                self._send_json(200, summary)
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return

        if self.path == "/api/save":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8")
                parsed = json.loads(raw)
                if not isinstance(parsed, dict) or not isinstance(parsed.get("products"), list):
                    self._send_json(400, {"ok": False, "error": "Geçersiz veri biçimi"})
                    return
                DATA_FILE.write_text(json.dumps(parsed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                self._send_json(200, {"ok": True})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            return

        self.send_response(404)
        self.end_headers()


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), PriceTrackerHandler)
    print(f"Ürün Fiyat Karşılaştırıcı çalışıyor: http://127.0.0.1:{port}")
    print("Durdurmak için Ctrl+C tuşlarına bas.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatıldı.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
