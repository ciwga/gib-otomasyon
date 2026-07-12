"""
GİB e-Arşiv Otomasyon — Termux (Android) Modu.

Selenium gerektirmez! Sadece:
- HTML fatura ayrıştırma (BeautifulSoup)
- Analiz ve hesaplama
- Rapor oluşturma (Excel, CSV, JSON, konsol)
- PDF dönüştürme (WeasyPrint — Termux'ta kurulabilir)

Kullanım senaryosu:
1. HTML faturaları PC'den Termux'a aktar (USB/cloud/adb push)
2. Bu modül ile analiz et ve rapor oluştur
3. Raporları geri aktar veya Termux'ta görüntüle

Kurulum (Termux):
  pkg install python
  pip install beautifulsoup4 openpyxl pyyaml rich
  pip install weasyprint  # opsiyonel, PDF için
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

logger = logging.getLogger("gib_otomasyon")


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(message)s",
        datefmt="%H:%M:%S",
    )


def _banner() -> None:
    print("""
╔══════════════════════════════════════════════════╗
║   GİB e-Arşiv Fatura Otomasyon v1.0             ║
║   📱 Termux Modu (Selenium Bağımsız)            ║
╚══════════════════════════════════════════════════╝
    """)


def _menu() -> str:
    print("  [1] HTML Faturaları Ayrıştır & Konsol Raporu")
    print("  [2] Excel Raporu Oluştur (.xlsx)")
    print("  [3] CSV Raporu Oluştur (Veri Seti + Excel TR + GİB Takip)")
    print("  [4] JSON Çıktı Oluştur")
    print("  [5] PDF'e Dönüştür (WeasyPrint gerekir)")
    print("  [6] Hepsini Yap (Ayrıştır + Tüm Raporlar)")
    print("  [7] Fatura Dizini Değiştir")
    print("  [8] PDF Birleştir")
    print("  [0] Çıkış")
    print()
    return input("  Seçiminiz ▶ ").strip()


def _get_invoices(input_dir: str):
    """Fatura ayrıştır ve döndür."""
    from gib_otomasyon.parser.html_parser import InvoiceHtmlParser

    parser = InvoiceHtmlParser()
    invoices = parser.parse_directory(input_dir)
    if not invoices:
        print("  ❌ Ayrıştırılabilecek fatura bulunamadı.")
        print(f"     Dizin: {input_dir}")
        print(f"     İçerik: {list(Path(input_dir).glob('*'))[:5]}")
        return None
    return invoices


def main() -> None:
    _setup_logging()
    _banner()

    # Varsayılan dizinler
    input_dir = str(Path.home() / "gib_faturalar")
    output_dir = str(Path.home() / "gib_raporlar")

    # Termux'ta /sdcard erişimi kontrol et
    sdcard = Path("/sdcard/gib_faturalar")
    if sdcard.is_dir():
        input_dir = str(sdcard)
        output_dir = str(Path("/sdcard/gib_raporlar"))

    print(f"  📂 Fatura dizini: {input_dir}")
    print(f"  📂 Rapor dizini : {output_dir}")
    print()

    while True:
        choice = _menu()

        if choice == "0":
            print("  👋 Hoşça kal!")
            break

        elif choice == "7":
            new_dir = input("  Yeni fatura dizini: ").strip()
            if Path(new_dir).is_dir():
                input_dir = new_dir
                print(f"  ✅ Dizin değiştirildi: {input_dir}")
            else:
                print(f"  ❌ Dizin bulunamadı: {new_dir}")
            continue

        elif choice == "1":
            invoices = _get_invoices(input_dir)
            if invoices:
                from gib_otomasyon.reporter.console_report import ConsoleReporter
                ConsoleReporter(invoices).print_report()

        elif choice == "2":
            invoices = _get_invoices(input_dir)
            if invoices:
                Path(output_dir).mkdir(parents=True, exist_ok=True)
                from gib_otomasyon.reporter.excel_report import ExcelReporter
                path = Path(output_dir) / "fatura_raporu.xlsx"
                if ExcelReporter(invoices).generate(path):
                    print(f"  ✅ Excel: {path}")

        elif choice == "3":
            invoices = _get_invoices(input_dir)
            if invoices:
                Path(output_dir).mkdir(parents=True, exist_ok=True)
                from gib_otomasyon.reporter.csv_report import CsvReporter
                # Standart CSV
                p1 = Path(output_dir) / "fatura_verileri.csv"
                CsvReporter(invoices).generate_google_sheets(p1)
                print(f"  ✅ CSV (veri seti): {p1}")
                # Excel TR
                p2 = Path(output_dir) / "fatura_verileri_excel_tr.csv"
                CsvReporter(invoices).generate_excel_tr(p2)
                print(f"  ✅ CSV (Excel TR): {p2}")
                # GİB Takip
                p3 = Path(output_dir) / "GIB_eFATURA_Takip.csv"
                CsvReporter(invoices).generate_gib_style(p3)
                print(f"  ✅ CSV (GİB Takip): {p3}")

        elif choice == "4":
            invoices = _get_invoices(input_dir)
            if invoices:
                Path(output_dir).mkdir(parents=True, exist_ok=True)
                path = Path(output_dir) / "fatura_verileri.json"
                data = [inv.to_dict() for inv in invoices]
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"  ✅ JSON: {path}")

        elif choice == "5":
            try:
                from gib_otomasyon.converter.pdf_converter import PdfConverter
                pdf_dir = Path(output_dir) / "pdf"
                converter = PdfConverter()
                converter.convert_directory(input_dir, str(pdf_dir))
            except ImportError as e:
                print(f"  ❌ PDF bağımlılığı eksik: {e}")
                print("     Kur: pip install weasyprint")

        elif choice == "6":
            invoices = _get_invoices(input_dir)
            if invoices:
                Path(output_dir).mkdir(parents=True, exist_ok=True)

                # Konsol
                from gib_otomasyon.reporter.console_report import ConsoleReporter
                ConsoleReporter(invoices).print_report()

                # Excel
                from gib_otomasyon.reporter.excel_report import ExcelReporter
                ExcelReporter(invoices).generate(Path(output_dir) / "fatura_raporu.xlsx")

                # CSV
                from gib_otomasyon.reporter.csv_report import CsvReporter
                CsvReporter(invoices).generate_google_sheets(Path(output_dir) / "fatura_verileri.csv")
                CsvReporter(invoices).generate_excel_tr(Path(output_dir) / "fatura_verileri_excel_tr.csv")
                CsvReporter(invoices).generate_gib_style(Path(output_dir) / "GIB_eFATURA_Takip.csv")

                # JSON
                json_path = Path(output_dir) / "fatura_verileri.json"
                data = [inv.to_dict() for inv in invoices]
                json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

                # PDF (opsiyonel)
                try:
                    from gib_otomasyon.converter.pdf_converter import PdfConverter
                    PdfConverter().convert_directory(input_dir, str(Path(output_dir) / "pdf"))
                except ImportError:
                    print("  ⚠ WeasyPrint yok, PDF atlanıyor.")

                print(f"\n  ✅ Tüm raporlar hazır: {output_dir}")

        elif choice == "8":
            pdf_dir = input("  PDF dizini: ").strip()
            if not Path(pdf_dir).is_dir():
                print(f"  ❌ Dizin bulunamadı: {pdf_dir}")
            else:
                pdf_files = sorted(Path(pdf_dir).glob("*.pdf"))
                if len(pdf_files) < 2:
                    print(f"  ❌ En az 2 PDF gerekli, bulunan: {len(pdf_files)}")
                else:
                    out_name = input("  Çıktı dosya adı [Birlestirilmis.pdf]: ").strip() or "Birlestirilmis.pdf"
                    out_path = Path(pdf_dir) / out_name
                    try:
                        from pypdf import PdfWriter
                        writer = PdfWriter()
                        for f in pdf_files:
                            writer.append(str(f))
                            print(f"  + {f.name}")
                        writer.write(str(out_path))
                        writer.close()
                        print(f"  ✅ {len(pdf_files)} PDF birleştirildi → {out_path}")
                    except ImportError:
                        print("  ❌ pypdf kurulu değil: pip install pypdf")

        else:
            print("  ❓ Geçersiz seçim.")

        print()


if __name__ == "__main__":
    main()
