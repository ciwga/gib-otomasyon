"""Konsol rapor — Rich varsa renkli tablo, yoksa düz metin."""

from __future__ import annotations

from decimal import Decimal
from gib_otomasyon.analyzer.invoice_analyzer import InvoiceAnalyzer
from gib_otomasyon.models import Invoice

try:
    from rich.console import Console
    from rich.table import Table
    HAS_RICH = True
except ImportError:
    HAS_RICH = False


def _m(val: Decimal) -> str:
    return f"{val:,.2f} ₺".replace(",", "X").replace(".", ",").replace("X", ".")


class ConsoleReporter:
    def __init__(self, invoices: list[Invoice]) -> None:
        self.invoices = invoices
        self.analyzer = InvoiceAnalyzer(invoices)

    def print_report(self) -> None:
        stats = self.analyzer.statistics()
        if not stats:
            print("Analiz edilecek fatura yok.")
            return
        if HAS_RICH:
            self._rich(stats)
        else:
            self._plain(stats)

    def _rich(self, s: dict) -> None:
        c = Console()
        t = Table(title="📊 GİB e-Arşiv Fatura Özeti", header_style="bold cyan", border_style="blue")
        t.add_column("Metrik", style="bold")
        t.add_column("Değer", justify="right", style="green")

        t.add_row("Toplam Fatura", str(s.get("toplam_fatura", 0)))
        t.add_row("Aktif Fatura", str(s.get("aktif_fatura", 0)))
        t.add_row("İptal / Silinmiş", f"[red]{s.get('iptal_silinen', 0)}[/red]")
        t.add_row("Tevkifatlı Fatura", str(s.get("tevkifatli_fatura", 0)))
        t.add_row("Farklı Alıcı", str(s.get("farkli_alici_sayisi", 0)))
        t.add_row("─" * 30, "─" * 20)
        t.add_row("KDV Hariç Toplam", _m(s.get("toplam_kdv_haric", Decimal("0"))))
        t.add_row("Hesaplanan KDV", _m(s.get("toplam_kdv", Decimal("0"))))
        t.add_row("Tevkifat Kesintisi (−)", f"[yellow]{_m(s.get('toplam_tevkifat', Decimal('0')))}[/yellow]")
        t.add_row("Net KDV", _m(s.get("toplam_net_kdv", Decimal("0"))))
        t.add_row("Genel Toplam", _m(s.get("toplam_genel", Decimal("0"))))
        t.add_row("Ödenecek Tutar", f"[bold green]{_m(s.get('toplam_odenecek', Decimal('0')))}[/bold green]")
        c.print(t)

        # KDV dağılımı
        kdv = self.analyzer.kdv_breakdown()
        if kdv:
            t2 = Table(title="💰 KDV Dağılımı", header_style="bold cyan", border_style="blue")
            t2.add_column("Oran"); t2.add_column("Matrah", justify="right")
            t2.add_column("KDV", justify="right"); t2.add_column("Toplam", justify="right")
            for o, v in kdv.items():
                t2.add_row(o, _m(v["matrah"]), _m(v["kdv"]), _m(v["toplam"]))
            c.print(t2)

        # Tevkifat
        tevk = self.analyzer.tevkifat_summary()
        if tevk:
            t3 = Table(title="⚖️ Tevkifatlı Faturalar", header_style="bold cyan", border_style="blue")
            t3.add_column("Fatura No"); t3.add_column("Alıcı", max_width=30)
            t3.add_column("KDV", justify="right"); t3.add_column("Tevkifat %")
            t3.add_column("Tevkifat", justify="right"); t3.add_column("Net KDV", justify="right")
            for tv in tevk:
                t3.add_row(tv["fatura_no"], tv["alici"], _m(tv["hesaplanan_kdv"]),
                           f"%{tv['tevkifat_orani']}", _m(tv["tevkifat_tutari"]), _m(tv["net_kdv"]))
            c.print(t3)

    def _plain(self, s: dict) -> None:
        print("=" * 55)
        print("  GİB e-Arşiv Fatura Özeti")
        print("=" * 55)
        print(f"  Toplam Fatura      : {s.get('toplam_fatura', 0)}")
        print(f"  Aktif              : {s.get('aktif_fatura', 0)}")
        print(f"  İptal/Silinmiş     : {s.get('iptal_silinen', 0)}")
        print(f"  Tevkifatlı         : {s.get('tevkifatli_fatura', 0)}")
        print("-" * 55)
        print(f"  KDV Hariç          : {_m(s.get('toplam_kdv_haric', Decimal('0')))}")
        print(f"  Hesaplanan KDV     : {_m(s.get('toplam_kdv', Decimal('0')))}")
        print(f"  Tevkifat (−)       : {_m(s.get('toplam_tevkifat', Decimal('0')))}")
        print(f"  Net KDV            : {_m(s.get('toplam_net_kdv', Decimal('0')))}")
        print(f"  Genel Toplam       : {_m(s.get('toplam_genel', Decimal('0')))}")
        print(f"  Ödenecek           : {_m(s.get('toplam_odenecek', Decimal('0')))}")
        print("=" * 55)
