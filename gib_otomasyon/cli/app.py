"""
GİB e-Arşiv Otomasyon — CLI Arayüzü.

Alt komutlar:
  scrape   — Portal'dan fatura indir (Selenium gerektirir)
  parse    — HTML faturalarını ayrıştır ve analiz et
  convert  — HTML → PDF dönüştür
  report   — Ayrıştırılmış faturalardan rapor oluştur (Excel + CSV + konsol)
  full     — Tam iş akışı (scrape → parse → convert → report)

Kullanım:
  python -m gib_otomasyon scrape --start 01/01/2025 --end 31/12/2025 --vkn 1234567890
  python -m gib_otomasyon parse --input ./html_faturalar
  python -m gib_otomasyon convert --input ./html_faturalar --output ./pdf_faturalar
  python -m gib_otomasyon report --input ./html_faturalar --format all
  python -m gib_otomasyon full --start 01/01/2025 --end 31/12/2025 --vkn 1234567890
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from gib_otomasyon.config import AppConfig

logger = logging.getLogger("gib_otomasyon")


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s │ %(levelname)-7s │ %(message)s",
        datefmt="%H:%M:%S",
    )


# ======================================================================
# Alt Komutlar
# ======================================================================
def cmd_scrape(args: argparse.Namespace, config: AppConfig) -> None:
    """Portal'dan fatura indir."""
    try:
        from gib_otomasyon.scraper.browser import BrowserManager
        from gib_otomasyon.scraper.engine import ScraperEngine
    except ImportError:
        print("❌ Selenium kurulu değil. Kur: pip install selenium webdriver-manager")
        sys.exit(1)

    config.start_date = args.start
    config.end_date = args.end
    if args.vkn:
        config.target_vkns = [v.strip() for v in args.vkn.split(",") if v.strip()]
    else:
        config.target_vkns = []
    config.ensure_directories()

    bm = BrowserManager(headless=False, maximized=True)
    try:
        driver = bm.start()
        engine = ScraperEngine(driver, config)
        engine.navigate_to_portal()

        print("\n" + "=" * 60)
        print("  GİB PORTAL GİRİŞİ")
        print("=" * 60)
        print(f"  Tarih : {config.start_date} — {config.end_date}")
        if config.target_vkns:
            print(f"  VKN   : {', '.join(config.target_vkns)}")
        else:
            print("  VKN   : Belirtilmedi → TÜM faturalar indirilecek")
        print("-" * 60)
        print("  1. Tarayıcıda GİB portalına giriş yapın")
        print("  2. 'Belgelerim > Giden Faturalar' ekranını açın")
        print("  3. Hazır olduğunuzda buraya gelip ENTER basın")
        print("=" * 60)
        input("\n  Hazır olunca ENTER... ")

        engine.fill_dates_and_query()
        files = engine.process_all_pages()

        print(f"\n✅ {len(files)} fatura indirildi → {config.directories.output_html}")

    except KeyboardInterrupt:
        print("\n⚠ Kullanıcı tarafından iptal edildi.")
    finally:
        bm.stop()


def cmd_parse(args: argparse.Namespace, config: AppConfig) -> None:
    """HTML faturalarını ayrıştır ve konsol raporu göster."""
    from gib_otomasyon.parser.html_parser import InvoiceHtmlParser
    from gib_otomasyon.reporter.console_report import ConsoleReporter

    input_dir = args.input or config.directories.output_html
    parser = InvoiceHtmlParser()
    invoices = parser.parse_directory(input_dir)

    if not invoices:
        print("❌ Ayrıştırılabilecek fatura bulunamadı.")
        return

    ConsoleReporter(invoices).print_report()


def cmd_convert(args: argparse.Namespace, config: AppConfig) -> None:
    """HTML → PDF dönüştür."""
    from gib_otomasyon.converter.pdf_converter import PdfConverter

    input_dir = args.input or config.directories.output_html
    output_dir = args.output or config.directories.output_pdf
    merge = not args.no_merge

    converter = PdfConverter()
    converter.convert_directory(input_dir, output_dir, merge=merge)


def cmd_report(args: argparse.Namespace, config: AppConfig) -> None:
    """Faturalardan rapor oluştur."""
    from gib_otomasyon.parser.html_parser import InvoiceHtmlParser
    from gib_otomasyon.reporter.console_report import ConsoleReporter
    from gib_otomasyon.reporter.excel_report import ExcelReporter
    from gib_otomasyon.reporter.csv_report import CsvReporter

    input_dir = args.input or config.directories.output_html
    output_dir = Path(args.output or config.directories.output_reports)
    output_dir.mkdir(parents=True, exist_ok=True)

    parser = InvoiceHtmlParser()
    invoices = parser.parse_directory(input_dir)

    if not invoices:
        print("❌ Ayrıştırılabilecek fatura bulunamadı.")
        return

    fmt = args.format.lower()

    # Konsol her zaman
    ConsoleReporter(invoices).print_report()

    if fmt in ("excel", "all"):
        excel_path = output_dir / "fatura_raporu.xlsx"
        ExcelReporter(invoices).generate(excel_path)
        print(f"📊 Excel raporu: {excel_path}")

    if fmt in ("csv", "all"):
        # Standart CSV (Google Sheets / veri seti uyumlu)
        csv_path = output_dir / "fatura_verileri.csv"
        CsvReporter(invoices).generate_google_sheets(csv_path)
        print(f"📄 CSV (veri seti): {csv_path}")

        # Excel TR uyumlu CSV
        csv_tr_path = output_dir / "fatura_verileri_excel_tr.csv"
        CsvReporter(invoices).generate_excel_tr(csv_tr_path)
        print(f"📄 CSV (Excel TR): {csv_tr_path}")

        # GİB Fatura Takip formatı
        gib_path = output_dir / "GIB_eFATURA_Takip.csv"
        CsvReporter(invoices).generate_gib_style(gib_path)
        print(f"📄 CSV (GİB Takip): {gib_path}")

    if fmt in ("json", "all"):
        import json
        json_path = output_dir / "fatura_verileri.json"
        data = [inv.to_dict() for inv in invoices]
        json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"📄 JSON: {json_path}")


def cmd_full(args: argparse.Namespace, config: AppConfig) -> None:
    """Tam iş akışı: scrape → parse → convert → report."""
    cmd_scrape(args, config)

    convert_args = argparse.Namespace(
        input=config.directories.output_html,
        output=config.directories.output_pdf,
        no_merge=False,
    )
    cmd_convert(convert_args, config)

    report_args = argparse.Namespace(
        input=config.directories.output_html,
        output=config.directories.output_reports,
        format="all",
    )
    cmd_report(report_args, config)


def cmd_merge(args: argparse.Namespace, config: AppConfig) -> None:
    """PDF dosyalarını birleştir."""
    try:
        from pypdf import PdfWriter
    except ImportError:
        print("❌ pypdf kurulu değil. Kur: pip install pypdf")
        sys.exit(1)

    input_path = args.input
    output_path = args.output

    # Input: dizin mi yoksa virgülle ayrılmış dosyalar mı?
    pdf_files: list[str] = []
    p = Path(input_path)
    if p.is_dir():
        pdf_files = sorted(str(f) for f in p.glob("*.pdf"))
    else:
        # Virgülle ayrılmış dosya listesi
        pdf_files = [f.strip() for f in input_path.split(",") if f.strip()]

    pdf_files = [f for f in pdf_files if Path(f).exists() and Path(f).suffix.lower() == ".pdf"]

    if len(pdf_files) < 2:
        print(f"❌ En az 2 PDF dosyası gerekli. Bulunan: {len(pdf_files)}")
        return

    print(f"📎 {len(pdf_files)} PDF birleştiriliyor...")
    writer = PdfWriter()
    for f in pdf_files:
        writer.append(f)
        print(f"  + {Path(f).name}")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    writer.write(output_path)
    writer.close()
    print(f"✅ Birleştirildi → {output_path}")
    report_args = argparse.Namespace(
        input=config.directories.output_html,
        output=config.directories.output_reports,
        format="all",
    )
    cmd_report(report_args, config)


# ======================================================================
# Argparse
# ======================================================================
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gib-otomasyon",
        description="GİB e-Arşiv Fatura Otomasyon Aracı",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Örnekler:\n"
            "  gib-otomasyon scrape --start 01/01/2025 --end 31/12/2025 --vkn 1234567890\n"
            "  gib-otomasyon parse --input ./html_faturalar\n"
            "  gib-otomasyon convert --input ./html_faturalar\n"
            "  gib-otomasyon report --input ./html_faturalar --format all\n"
            "  gib-otomasyon full --start 01/01/2025 --end 31/12/2025 --vkn VKN1,VKN2\n"
        ),
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Detaylı log")
    parser.add_argument("-c", "--config", type=str, default=None, help="Config dosyası yolu")

    sub = parser.add_subparsers(dest="command", help="Alt komut")

    # scrape
    p_scrape = sub.add_parser("scrape", help="Portal'dan fatura indir")
    p_scrape.add_argument("--start", required=True, help="Başlangıç tarihi (DD/MM/YYYY)")
    p_scrape.add_argument("--end", required=True, help="Bitiş tarihi (DD/MM/YYYY)")
    p_scrape.add_argument("--vkn", type=str, default="", help="Hedef VKN/TCKN (virgülle çoklu). Boş bırakılırsa TÜM faturalar indirilir")

    # parse
    p_parse = sub.add_parser("parse", help="HTML faturalarını ayrıştır")
    p_parse.add_argument("--input", "-i", type=str, help="HTML dizini")

    # convert
    p_convert = sub.add_parser("convert", help="HTML → PDF dönüştür")
    p_convert.add_argument("--input", "-i", type=str, help="HTML dizini")
    p_convert.add_argument("--output", "-o", type=str, help="PDF dizini")
    p_convert.add_argument("--no-merge", action="store_true", help="PDF birleştirme")

    # report
    p_report = sub.add_parser("report", help="Rapor oluştur")
    p_report.add_argument("--input", "-i", type=str, help="HTML dizini")
    p_report.add_argument("--output", "-o", type=str, help="Rapor dizini")
    p_report.add_argument("--format", "-f", choices=["console", "excel", "csv", "json", "all"],
                          default="all", help="Rapor formatı (varsayılan: all)")

    # full
    p_full = sub.add_parser("full", help="Tam iş akışı")
    p_full.add_argument("--start", required=True, help="Başlangıç tarihi (DD/MM/YYYY)")
    p_full.add_argument("--end", required=True, help="Bitiş tarihi (DD/MM/YYYY)")
    p_full.add_argument("--vkn", type=str, default="", help="Hedef VKN/TCKN (virgülle çoklu). Boş bırakılırsa TÜM faturalar indirilir")

    # merge
    p_merge = sub.add_parser("merge", help="PDF dosyalarını birleştir")
    p_merge.add_argument("--input", "-i", type=str, required=True, help="PDF dizini veya PDF dosyaları (virgülle)")
    p_merge.add_argument("--output", "-o", type=str, default="Birlestirilmis.pdf", help="Çıktı PDF dosyası")

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        sys.exit(0)

    _setup_logging(args.verbose)
    config = AppConfig.from_yaml(args.config)

    commands = {
        "scrape": cmd_scrape,
        "parse": cmd_parse,
        "convert": cmd_convert,
        "report": cmd_report,
        "full": cmd_full,
        "merge": cmd_merge,
    }

    handler = commands.get(args.command)
    if handler:
        handler(args, config)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
