"""
Excel rapor oluşturucu.

Sayfalar:
1. Özet — Genel toplamlar, KDV dağılımı, tevkifat, iptal/silinen
2. Fatura Listesi — Tüm faturalar (durum, tevkifat, saat dahil)
3. Satır Kalemleri — Detaylı satır bilgileri
4. VKN Bazlı — Alıcı gruplandırma
5. Aylık Kırılım — Dönemsel
6. Ürün Bazlı — Ürün/hizmet gruplandırma
7. Tevkifat — Tevkifatlı fatura detayları
"""

from __future__ import annotations

import logging
from decimal import Decimal
from pathlib import Path

from gib_otomasyon.analyzer.invoice_analyzer import InvoiceAnalyzer
from gib_otomasyon.models import Invoice

logger = logging.getLogger(__name__)


class ExcelReporter:

    def __init__(self, invoices: list[Invoice]) -> None:
        """
        Excel rapor oluşturucusunu başlatır.
        
        Args:
            invoices: Excel raporuna dahil edilecek fatura veri modelleri.
        """
        self.invoices = invoices
        self.analyzer = InvoiceAnalyzer(invoices)

    def generate(self, output_path: str | Path) -> bool:
        """Belirtilen dizine çok sayfalı Excel raporu üretir."""
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        except ImportError:
            logger.error("openpyxl kurulu değil: pip install openpyxl")
            return False

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.Workbook()

        # Stiller
        BLUE = "2E75B6"
        hdr_font = Font(name="Arial", bold=True, size=10, color="FFFFFF")
        hdr_fill = PatternFill(start_color=BLUE, end_color=BLUE, fill_type="solid")
        title_font = Font(name="Arial", bold=True, size=14, color=BLUE)
        sub_font = Font(name="Arial", bold=True, size=12)
        money = '#,##0.00 ₺'
        pct = '0.00"%"'
        thin = Border(
            left=Side(style="thin", color="D9D9D9"), right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"), bottom=Side(style="thin", color="D9D9D9"),
        )
        alt_fill = PatternFill(start_color="F2F7FB", end_color="F2F7FB", fill_type="solid")
        red_font = Font(name="Arial", color="C0392B", bold=True)
        green_font = Font(name="Arial", color="27AE60")

        center_wrap = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left_wrap = Alignment(horizontal="left", vertical="center", wrap_text=True)
        right_wrap = Alignment(horizontal="right", vertical="center", wrap_text=True)

        def hdr(ws, row, ncol):
            for c in range(1, ncol + 1):
                cell = ws.cell(row=row, column=c)
                cell.font = hdr_font
                cell.fill = hdr_fill
                cell.alignment = center_wrap
                cell.border = thin

        def rows_style(ws, r1, r2, ncol, money_cols=None):
            money_cols = money_cols or []
            for r in range(r1, r2 + 1):
                for c in range(1, ncol + 1):
                    cell = ws.cell(row=r, column=c)
                    cell.border = thin
                    cell.alignment = center_wrap if c in money_cols else left_wrap
                    if c in money_cols:
                        cell.number_format = money
                        cell.alignment = right_wrap
                    if (r - r1) % 2 == 1:
                        cell.fill = alt_fill

        stats = self.analyzer.statistics()
        summary = self.analyzer.summary()

        # ================ 1. ÖZET ================
        ws = wb.active
        ws.title = "Özet"
        ws.cell(row=1, column=1, value="GİB e-Arşiv Fatura Raporu").font = title_font
        ws.cell(row=2, column=1, value=f"Tarih: {summary.tarih_araligi[0]} — {summary.tarih_araligi[1]}")

        ws.cell(row=4, column=1, value="Genel Özet").font = sub_font
        hs = ["Metrik", "Değer"]
        for ci, h in enumerate(hs, 1):
            ws.cell(row=5, column=ci, value=h)
        hdr(ws, 5, 2)

        ozet = [
            ("Toplam Fatura", stats.get("toplam_fatura", 0), False),
            ("Aktif Fatura", stats.get("aktif_fatura", 0), False),
            ("İptal / Silinmiş", stats.get("iptal_silinen", 0), False),
            ("Toplam Satır Kalemi", stats.get("toplam_satir_kalemi", 0), False),
            ("Farklı Alıcı Sayısı", stats.get("farkli_alici_sayisi", 0), False),
            ("Tevkifatlı Fatura", stats.get("tevkifatli_fatura", 0), False),
            ("", "", False),
            ("Mal/Hizmet Toplamı (KDV Hariç)", float(stats.get("toplam_kdv_haric", 0)), True),
            ("Hesaplanan KDV", float(stats.get("toplam_kdv", 0)), True),
            ("Tevkifat Kesintisi (−)", float(stats.get("toplam_tevkifat", 0)), True),
            ("Net KDV (Satıcıya Kalan)", float(stats.get("toplam_net_kdv", 0)), True),
            ("Vergiler Dahil Toplam", float(stats.get("toplam_genel", 0)), True),
            ("Ödenecek Tutar", float(stats.get("toplam_odenecek", 0)), True),
            ("", "", False),
            ("Ortalama Fatura", float(stats.get("ortalama_fatura", 0)), True),
            ("En Büyük Fatura", float(stats.get("en_buyuk_fatura", 0)), True),
            ("En Küçük Fatura", float(stats.get("en_kucuk_fatura", 0)), True),
        ]

        for ri, (label, val, is_money) in enumerate(ozet, 6):
            ws.cell(row=ri, column=1, value=label).alignment = left_wrap
            c = ws.cell(row=ri, column=2, value=val)
            if is_money:
                c.number_format = money
                c.alignment = right_wrap
            else:
                c.alignment = center_wrap
            c.border = thin

        # KDV dağılımı
        kr = 6 + len(ozet) + 1
        ws.cell(row=kr, column=1, value="KDV Oranı Dağılımı").font = sub_font
        kh = ["KDV Oranı", "Matrah", "KDV Tutarı", "KDV Dahil"]
        for ci, h in enumerate(kh, 1):
            ws.cell(row=kr + 1, column=ci, value=h)
        hdr(ws, kr + 1, 4)

        kdv = self.analyzer.kdv_breakdown()
        for ri, (oran, vals) in enumerate(kdv.items(), kr + 2):
            ws.cell(row=ri, column=1, value=oran).alignment = center_wrap
            for ci, k in enumerate(["matrah", "kdv", "toplam"], 2):
                c = ws.cell(row=ri, column=ci, value=float(vals[k]))
                c.number_format = money
                c.alignment = right_wrap
                c.border = thin

        # Durum dağılımı
        sr = kr + 2 + len(kdv) + 1
        status = self.analyzer.status_summary()
        if any(v > 0 for k, v in status.items() if k != "Bilinmiyor"):
            ws.cell(row=sr, column=1, value="Fatura Durum Dağılımı").font = sub_font
            for ci, h in enumerate(["Durum", "Adet"], 1):
                ws.cell(row=sr + 1, column=ci, value=h)
            hdr(ws, sr + 1, 2)
            for ri, (durum, adet) in enumerate(status.items(), sr + 2):
                ws.cell(row=ri, column=1, value=durum).alignment = left_wrap
                c = ws.cell(row=ri, column=2, value=adet)
                c.alignment = center_wrap
                # Onaylanmayan, iptal edilen, silinen ve iptal aşamasında olanları kırmızıyla vurgula
                if any(x in durum for x in ["Silin", "İptal", "Onaylanmadı"]):
                    c.font = red_font

        ws.column_dimensions["A"].width = 35
        ws.column_dimensions["B"].width = 22
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions["D"].width = 18

        # ================ 2. FATURA LİSTESİ ================
        ws2 = wb.create_sheet("Fatura Listesi")
        fh = ["Fatura No", "ETTN", "Tarih", "Saat", "Alıcı VKN", "Alıcı Ünvan", "Tip", "Durum",
              "KDV Hariç", "KDV", "Tevkifat", "Net KDV", "Toplam", "Ödenecek", "Satır"]
        for ci, h in enumerate(fh, 1):
            ws2.cell(row=1, column=ci, value=h)
        hdr(ws2, 1, len(fh))

        for ri, inv in enumerate(self.invoices, 2):
            ws2.cell(row=ri, column=1, value=inv.fatura_no).alignment = center_wrap
            ws2.cell(row=ri, column=2, value=inv.ettn).alignment = center_wrap
            ws2.cell(row=ri, column=3, value=inv.tarih).alignment = center_wrap
            ws2.cell(row=ri, column=4, value=inv.saat).alignment = center_wrap
            ws2.cell(row=ri, column=5, value=inv.alici_vkn).alignment = center_wrap
            ws2.cell(row=ri, column=6, value=inv.alici_unvan).alignment = left_wrap
            ws2.cell(row=ri, column=7, value=inv.tip.value).alignment = center_wrap

            dc = ws2.cell(row=ri, column=8, value=inv.onay_durumu.value)
            dc.alignment = center_wrap
            if not inv.is_aktif:
                dc.font = red_font

            # Tutar sütunlarının indeksleri
            for ci, val in [(9, inv.mal_hizmet_toplami), (10, inv.hesaplanan_kdv),
                            (11, inv.tevkifat_tutari), (12, inv.net_kdv),
                            (13, inv.vergiler_dahil_toplam), (14, inv.odenecek_tutar)]:
                c = ws2.cell(row=ri, column=ci, value=float(val))
                c.number_format = money
                c.alignment = right_wrap

            ws2.cell(row=ri, column=15, value=len(inv.satirlar)).alignment = center_wrap

        if self.invoices:
            # money_cols indeksleri
            rows_style(ws2, 2, 1 + len(self.invoices), len(fh), money_cols=[9, 10, 11, 12, 13, 14])

        # Sütun genişlikleri
        for i, w in enumerate([18, 38, 12, 10, 12, 30, 10, 12, 15, 12, 12, 12, 15, 15, 6], 1):
            ws2.column_dimensions[chr(64 + i)].width = w

        # ================ 3. SATIR KALEMLERİ ================
        ws3 = wb.create_sheet("Satır Kalemleri")
        items = self.analyzer.all_line_items()
        sh = ["Fatura No", "Tarih", "Alıcı", "Sıra", "Mal/Hizmet", "Miktar", "Birim",
              "Birim Fiyat", "KDV %", "KDV Tutarı", "Tutar (KDV−)", "Tutar (KDV+)", "Diğer Vergiler"]
        for ci, h in enumerate(sh, 1):
            ws3.cell(row=1, column=ci, value=h)
        hdr(ws3, 1, len(sh))

        for ri, it in enumerate(items, 2):
            ws3.cell(row=ri, column=1, value=it["fatura_no"]).alignment = center_wrap
            ws3.cell(row=ri, column=2, value=it["fatura_tarihi"]).alignment = center_wrap
            ws3.cell(row=ri, column=3, value=it["alici_unvan"]).alignment = left_wrap
            ws3.cell(row=ri, column=4, value=it["sira_no"]).alignment = center_wrap
            ws3.cell(row=ri, column=5, value=it["mal_hizmet"]).alignment = left_wrap
            ws3.cell(row=ri, column=6, value=float(it["miktar"])).alignment = center_wrap
            ws3.cell(row=ri, column=7, value=it["birim"]).alignment = center_wrap
            for ci, k in [(8, "birim_fiyat"), (10, "kdv_tutari"), (11, "tutar_kdv_haric"), (12, "tutar_kdv_dahil")]:
                c = ws3.cell(row=ri, column=ci, value=float(it[k]))
                c.number_format = money
                c.alignment = right_wrap
            ws3.cell(row=ri, column=9, value=f"%{it['kdv_orani']}").alignment = center_wrap
            ws3.cell(row=ri, column=13, value=it.get("diger_vergiler", "")).alignment = left_wrap

        if items:
            rows_style(ws3, 2, 1 + len(items), len(sh), money_cols=[8, 10, 11, 12])
        for i, w in enumerate([18, 12, 25, 5, 35, 8, 8, 14, 8, 14, 14, 14, 25], 1):
            ws3.column_dimensions[chr(64 + i)].width = w

        # ================ 4. VKN BAZLI ================
        ws4 = wb.create_sheet("VKN Bazlı")
        vh = ["VKN - Ünvan", "Fatura", "KDV Hariç", "KDV", "Toplam"]
        for ci, h in enumerate(vh, 1):
            ws4.cell(row=1, column=ci, value=h)
        hdr(ws4, 1, len(vh))
        vkn = self.analyzer.by_vkn()
        for ri, (key, vals) in enumerate(vkn.items(), 2):
            ws4.cell(row=ri, column=1, value=key).alignment = left_wrap
            ws4.cell(row=ri, column=2, value=vals["fatura_sayisi"]).alignment = center_wrap
            for ci, k in [(3, "kdv_haric"), (4, "kdv"), (5, "toplam")]:
                c = ws4.cell(row=ri, column=ci, value=float(vals[k]))
                c.number_format = money
                c.alignment = right_wrap
        if vkn:
            rows_style(ws4, 2, 1 + len(vkn), 5, money_cols=[3, 4, 5])
        ws4.column_dimensions["A"].width = 42
        for l in "BCDE":
            ws4.column_dimensions[l].width = 18

        # ================ 5. AYLIK ================
        ws5 = wb.create_sheet("Aylık Kırılım")
        mh = ["Ay", "Fatura", "KDV Hariç", "KDV", "Toplam"]
        for ci, h in enumerate(mh, 1):
            ws5.cell(row=1, column=ci, value=h)
        hdr(ws5, 1, 5)
        monthly = self.analyzer.by_month()
        for ri, (key, vals) in enumerate(monthly.items(), 2):
            ws5.cell(row=ri, column=1, value=key).alignment = center_wrap
            ws5.cell(row=ri, column=2, value=vals["fatura_sayisi"]).alignment = center_wrap
            for ci, k in [(3, "kdv_haric"), (4, "kdv"), (5, "toplam")]:
                c = ws5.cell(row=ri, column=ci, value=float(vals[k]))
                c.number_format = money
                c.alignment = right_wrap
        if monthly:
            rows_style(ws5, 2, 1 + len(monthly), 5, money_cols=[3, 4, 5])
        for l in "ABCDE":
            ws5.column_dimensions[l].width = 18

        # ================ 6. ÜRÜN BAZLI ================
        ws6 = wb.create_sheet("Ürün Bazlı")
        ph = ["Ürün/Hizmet", "Miktar", "Tutar", "KDV", "Fatura"]
        for ci, h in enumerate(ph, 1):
            ws6.cell(row=1, column=ci, value=h)
        hdr(ws6, 1, 5)
        products = self.analyzer.line_items_grouped_by_product()
        for ri, (key, vals) in enumerate(products.items(), 2):
            ws6.cell(row=ri, column=1, value=key).alignment = left_wrap
            ws6.cell(row=ri, column=2, value=float(vals["toplam_miktar"])).alignment = center_wrap
            for ci, k in [(3, "toplam_tutar"), (4, "toplam_kdv")]:
                c = ws6.cell(row=ri, column=ci, value=float(vals[k]))
                c.number_format = money
                c.alignment = right_wrap
            ws6.cell(row=ri, column=5, value=vals["fatura_sayisi"]).alignment = center_wrap
        if products:
            rows_style(ws6, 2, 1 + len(products), 5, money_cols=[3, 4])
        ws6.column_dimensions["A"].width = 42
        for l in "BCDE":
            ws6.column_dimensions[l].width = 16

        # ================ 7. TEVKİFAT ================
        tevk = self.analyzer.tevkifat_summary()
        if tevk:
            ws7 = wb.create_sheet("Tevkifat")
            th = ["Fatura No", "Tarih", "Alıcı", "KDV Hariç", "Hesaplanan KDV",
                  "Tevkifat %", "Tevkifat Tutarı", "Net KDV", "Ödenecek", "Sebep"]
            for ci, h in enumerate(th, 1):
                ws7.cell(row=1, column=ci, value=h)
            hdr(ws7, 1, len(th))
            for ri, t in enumerate(tevk, 2):
                ws7.cell(row=ri, column=1, value=t["fatura_no"]).alignment = center_wrap
                ws7.cell(row=ri, column=2, value=t["tarih"]).alignment = center_wrap
                ws7.cell(row=ri, column=3, value=t["alici"]).alignment = left_wrap
                for ci, k in [(4, "kdv_haric"), (5, "hesaplanan_kdv"), (7, "tevkifat_tutari"),
                              (8, "net_kdv"), (9, "odenecek")]:
                    c = ws7.cell(row=ri, column=ci, value=float(t[k]))
                    c.number_format = money
                    c.alignment = right_wrap
                ws7.cell(row=ri, column=6, value=f"%{t['tevkifat_orani']}").alignment = center_wrap
                ws7.cell(row=ri, column=10, value=t["tevkifat_sebebi"]).alignment = left_wrap
            rows_style(ws7, 2, 1 + len(tevk), len(th), money_cols=[4, 5, 7, 8, 9])
            for i, w in enumerate([18, 12, 28, 14, 14, 10, 14, 14, 14, 40], 1):
                ws7.column_dimensions[chr(64 + i)].width = w

        try:
            wb.save(str(path))
            logger.info(f"Excel raporu oluşturuldu: {path}")
            return True
        except Exception as e:
            logger.error(f"Excel kaydetme hatası: {e}")
            return False