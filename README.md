# 🧾 GİB e-Arşiv Fatura Otomasyon

**Gelir İdaresi Başkanlığı e-Arşiv Portal** üzerinden fatura indirme, ayrıştırma, analiz, dönüştürme ve raporlama otomasyonu.

---

## ✨ Özellikler

| Özellik | Açıklama |
|---------|----------|
| 📥 **Fatura İndirme** | GİB portalından otomatik tarama ve HTML indirme |
| 🔍 **Çoklu VKN Desteği** | Virgülle ayrılmış birden fazla VKN/TCKN filtreleme |
| 📊 **Fatura Ayrıştırma** | HTML faturalarından satır kalemi, tutar, KDV çıkarma |
| 💰 **KDV Analizi** | KDV hariç/dahil toplam, KDV oranı dağılımı (%1, %10, %20) |
| 🏢 **VKN Bazlı Raporlama** | Alıcı kuruma göre gruplandırılmış özet |
| 📅 **Aylık Kırılım** | Dönemsel fatura analizi |
| 📦 **Ürün/Hizmet Analizi** | Satır kalemi bazlı gruplandırma |
| 📄 **Excel Rapor** | 6 sayfalık .xlsx rapor |
| 📋 **CSV Çıktı** | Excel uyumlu + veri seti formatında CSV |
| 📑 **JSON Çıktı** | Programatik erişim için JSON dışa aktarma |
| 📕 **PDF Dönüştürme** | 3 backend: WeasyPrint / Playwright / Selenium |
| 🖥️ **CLI Arayüz** | Alt komutlu komut satırı |
| 🪟 **GUI Arayüz** | tkinter tabanlı görsel arayüz |
| 📱 **Termux Desteği** | Android'de Selenium'suz çalışma |
| ⚙️ **YAML Konfigürasyon** | Portal değiştiğinde sadece config düzenlenir |

---

## 📁 Proje Yapısı

```
gib-otomasyon/
├── config.yaml                 # Yapılandırma (seçiciler, dizinler, zamanlama)
├── requirements.txt            # Bağımlılıklar
├── setup.py                    # pip install desteği
├── README.md
├── LICENSE
│
└── gib_otomasyon/
    ├── __init__.py
    ├── __main__.py             # Giriş noktası
    ├── models.py               # Veri modelleri (Invoice, LineItem, Summary)
    ├── config.py               # YAML konfigürasyon yönetimi
    │
    ├── scraper/                # Tarayıcı tabanlı fatura indirme
    │   ├── browser.py          #   Chrome WebDriver yönetimi
    │   └── engine.py           #   Tarama motoru (çoklu VKN, sayfalama)
    │
    ├── parser/                 # HTML fatura ayrıştırma
    │   └── html_parser.py      #   BeautifulSoup tabanlı (Selenium bağımsız!)
    │
    ├── converter/              # HTML → PDF dönüştürme
    │   └── pdf_converter.py    #   3 backend (WeasyPrint/Playwright/Selenium)
    │
    ├── analyzer/               # Fatura analiz motoru
    │   └── invoice_analyzer.py #   KDV, VKN, ürün, aylık kırılım
    │
    ├── reporter/               # Rapor oluşturucular
    │   ├── excel_report.py     #   6 sayfalık Excel rapor
    │   ├── csv_report.py       #   CSV (veri seti + Excel TR uyumlu)
    │   └── console_report.py   #   Rich tablolu konsol çıktı
    │
    ├── cli/                    # Komut satırı arayüzü
    │   └── app.py              #   argparse tabanlı alt komutlar
    │
    ├── gui/                    # Görsel arayüz
    │   └── app.py              #   tkinter tabanlı GUI
    │
    └── termux/                 # Android Termux modu
        └── app.py              #   Selenium bağımsız, interaktif menü
```

---

## 🚀 Kurulum

### PC / Mac / Linux (Tam Kurulum)

```bash
git clone https://github.com/ciwga/gib-otomasyon.git
cd gib-otomasyon
pip install -r requirements.txt
```

Veya pip ile:
```bash
pip install -e ".[full]"
```

### Sadece Analiz & Raporlama (Selenium Gerektirmez)

```bash
pip install beautifulsoup4 openpyxl pyyaml rich pypdf
```

### Termux (Android)

```bash
pkg install python
pip install beautifulsoup4 openpyxl pyyaml rich
# Opsiyonel PDF desteği:
# pip install weasyprint
```

---

## 📖 Kullanım

### CLI Modu

```bash
# Fatura indir (Selenium gerekir)
python -m gib_otomasyon scrape --start 01/01/2025 --end 31/12/2025 --vkn 1234567890

# Birden fazla VKN
python -m gib_otomasyon scrape --start 01/01/2025 --end 31/12/2025 --vkn "VKN1,VKN2,VKN3"

# VKN belirtilmezse TÜM faturalar indirilir
python -m gib_otomasyon scrape --start 01/01/2025 --end 31/12/2025

# Ayrıştır ve konsol raporu göster
python -m gib_otomasyon parse --input ./cikti/html_faturalar

# Tüm raporları oluştur (Excel + CSV + JSON + konsol)
python -m gib_otomasyon report --input ./cikti/html_faturalar --format all

# Sadece CSV
python -m gib_otomasyon report --input ./cikti/html_faturalar --format csv

# HTML → PDF dönüştür
python -m gib_otomasyon convert --input ./cikti/html_faturalar

# Tam iş akışı (indir → dönüştür → raporla)
python -m gib_otomasyon full --start 01/01/2025 --end 31/12/2025 --vkn 1234567890
```

> **Not:** `--vkn` parametresi opsiyoneldir. Boş bırakılırsa tarih aralığındaki **tüm** faturalar indirilir.

### GUI Modu

```bash
python -m gib_otomasyon --gui
```

GUI özellikleri:
- **Takvim seçici** — Tarih alanlarının yanındaki 📅 butonuna tıklayarak takvimden tarih seçebilirsiniz
- **VKN bilgi göstergesi** — VKN alanı boşken "TÜM faturalar indirilir" uyarısı gösterilir
- **Dizin seçiciler** — Gözat butonu ile klasör seçimi
- **Log paneli** — Gerçek zamanlı işlem izleme
- **Onay penceresi** — VKN boşken indirme başlatmadan önce onay ister

### Termux Modu

```bash
python -m gib_otomasyon --termux
```

---

## 📊 Rapor Çıktıları

### Excel Raporu (.xlsx) — 6 Sayfa

| Sayfa | İçerik |
|-------|--------|
| Özet | Genel toplamlar, KDV dağılımı, istatistikler |
| Fatura Listesi | Tüm faturaların detaylı listesi |
| Satır Kalemleri | Her faturanın her satırı ayrı ayrı |
| VKN Bazlı | Alıcıya göre gruplandırılmış özet |
| Aylık Kırılım | Ay bazlı fatura ve tutar kırılımı |
| Ürün Bazlı | Ürün/hizmet bazlı gruplandırma |

### CSV Raporu — 2 Ana Versiyon

| Dosya | Kullanım |
|-------|----------|
| `fatura_verileri.csv` | Standart CSV — pandas, R, veri bilimi |
| `fatura_verileri_excel_tr.csv` | UTF-8 BOM, noktalı virgül ayraçlı — Türkçe Excel |

**CSV Sütunları:**

| Sütun | Açıklama |
|-------|----------|
| Fatura Kesim Tarihi | DD/MM/YYYY formatında |
| Saati | HH:MM |
| Ay | Türkçe ay adı (Ocak, Şubat...) |
| Kurum Adı | Alıcı ünvan |
| Alıcı VKN/TCKN | 10/11 haneli |
| Fatura No | Fatura numarası |
| ETTN | e-Arşiv tekil tanımlayıcı |
| Ürün/Hizmet Açıklaması | Satır kalemi adı |
| Miktar | Adet/miktar |
| Birim | Adet, Kg, Lt, vb. |
| Birim Fiyat | Birim fiyatı |
| Tutar (KDV Hariç) | Satır matrahı |
| KDV Oranı (%) | 1, 10, 20 vb. |
| KDV Tutarı | Hesaplanan KDV |
| KDV'li Tutar | KDV dahil satır toplamı |

---

## ⚙️ Konfigürasyon

`config.yaml` dosyası ile portal HTML seçicileri, dizinler ve zamanlama ayarları yönetilir. **GİB portalı HTML yapısı değiştiğinde sadece bu dosyayı düzenlemek yeterlidir — kod değişikliği gerekmez.**

```yaml
selectors:
  date_inputs_css: "input.ui-inputfield"
  query_btn_xpath:
    - "//input[@value='Sorgula']"
    - "//button[contains(.,'Sorgula')]"
  table_rows_xpath: "//tr[@rowid]"
  popup_class: "cs-popup-window"
  # ... değişen seçiciyi güncelleyin
```

---

## 🔧 Portal Değişikliklerinde Bakım

GİB portalı HTML yapısını değiştirdiğinde:

1. Tarayıcıda portalı açın, F12 ile DevTools'u açın
2. Değişen elementin yeni CSS/XPath seçicisini bulun
3. `config.yaml` dosyasında ilgili seçiciyi güncelleyin
4. Hiçbir Python kodu değiştirmenize gerek yok!

---

## 📱 Termux Kullanım Senaryosu

1. PC'de `scrape` komutu ile HTML faturaları indirin
2. Faturaları Android'e aktarın (USB/cloud/`adb push`)
3. Termux'ta `python -m gib_otomasyon --termux` çalıştırın
4. Menüden analiz ve rapor oluşturun
5. Raporları `/sdcard/gib_raporlar/` altında bulun

---

## 🤝 Katkıda Bulunma

1. Fork yapın
2. Feature branch oluşturun (`git checkout -b feature/yeni-ozellik`)
3. Değişikliklerinizi commit edin
4. Pull request açın

---

## 📜 Lisans

MIT License — Detaylar için `LICENSE` dosyasına bakın.

