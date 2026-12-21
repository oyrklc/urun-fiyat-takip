# Ürün Fiyat Karşılaştırıcı (Otomatik Güncelleme Paketi)

Bu paket, **ayakkabı, elektronik, giyim veya ev ürünü fark etmeksizin** istediğin kadar ürün linkini kaydedip fiyatları sohbet bildirimi olmadan **doğrudan uygulama içinde** güncel tutman için hazırlandı.

## Dosyalar
- `index.html`: Kategori filtreli, çoklu ürün destekli fiyat karşılaştırma ve grafik arayüzü.
- `prices.json`: Kayıtlı tüm ürünler, kategoriler, güncel fiyatlar ve geçmiş kayıtları.
- `update_prices.py`: `prices.json` içindeki tüm ürün linklerini kontrol edip değişen fiyatları kaydeden script (JSON-LD, Meta etiketleri ve Trendyol/Hepsiburada/Amazon/Sneaks Up seçicilerini destekler).
- `server.py`: Yerel web sunucusu + `/api/save` (ekleme/silme/düzenlemeleri doğrudan `prices.json` dosyasına yazar) + `/api/refresh` (canlı fiyat kontrolü).
- `.github/workflows/update-prices.yml`: Ücretsiz GitHub Actions otomasyonu (her 6 saatte bir fiyatları günceller).

## Seçenek 1: Bilgisayarında Çalıştırma
```bash
pip install -r requirements.txt
python server.py
```
Ardından tarayıcıda `http://127.0.0.1:8000` adresini aç. Yeni ürün eklediğinde veya sildiğinde `prices.json` otomatik güncellenir; **Şimdi Kontrol Et** butonu tüm linkleri anlık kontrol eder.

## Seçenek 2: Bilgisayar Kapalıyken Otomatik Güncelleme (GitHub Actions + Pages)
1. GitHub'da yeni bir depo oluştur ve bu klasördeki tüm dosyaları (`.github/` dahil) yükle.
2. **Settings → Pages** bölümünde `Deploy from a branch` → `main` / `(root)` seç.
3. **Actions** sekmesinde `Fiyatlari Otomatik Guncelle` iş akışı her 6 saatte bir tüm ürün linklerini kontrol edip `prices.json` dosyasını otomatik günceller.
