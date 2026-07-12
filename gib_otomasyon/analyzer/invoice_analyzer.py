"""
Fatura analiz motoru.

- Sadece aktif (Onaylandı/Bilinmiyor) faturaları KDV hesaplamalarına dahil eder
- İptal/Silinmiş faturaları ayrı sayar
- Tevkifat detayları (oran, tutar, sebep)
- KDV dağılımı, VKN bazlı, aylık, ürün bazlı analizler
"""

from __future__ import annotations

import logging
from collections import defaultdict
from decimal import Decimal
from typing import Any

from gib_otomasyon.models import Invoice, InvoiceSummary, InvoiceStatus

logger = logging.getLogger(__name__)


class InvoiceAnalyzer:

    def __init__(self, invoices: list[Invoice]) -> None:
        self.invoices = invoices

    @property
    def aktif(self) -> list[Invoice]:
        return [i for i in self.invoices if i.is_aktif]

    @property
    def iptal_silinen(self) -> list[Invoice]:
        return [i for i in self.invoices if not i.is_aktif]

    def summary(self) -> InvoiceSummary:
        return InvoiceSummary.from_invoices(self.invoices)

    def kdv_breakdown(self) -> dict[str, dict[str, Decimal]]:
        result: dict[str, dict[str, Decimal]] = {}
        for inv in self.aktif:
            for s in inv.satirlar:
                key = f"%{s.kdv_orani}"
                if key not in result:
                    result[key] = {"matrah": Decimal("0"), "kdv": Decimal("0"), "toplam": Decimal("0")}
                result[key]["matrah"] += s.mal_hizmet_tutari
                result[key]["kdv"] += s.kdv_tutari
                result[key]["toplam"] += s.kdv_dahil_tutar
        return dict(sorted(result.items()))

    def by_vkn(self) -> dict[str, dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for inv in self.aktif:
            key = f"{inv.alici_vkn} - {inv.alici_unvan}".strip(" -") or "Bilinmeyen"
            if key not in groups:
                groups[key] = {"fatura_sayisi": 0, "kdv_haric": Decimal("0"),
                               "kdv": Decimal("0"), "toplam": Decimal("0"), "faturalar": []}
            groups[key]["fatura_sayisi"] += 1
            groups[key]["kdv_haric"] += inv.mal_hizmet_toplami
            groups[key]["kdv"] += inv.hesaplanan_kdv
            groups[key]["toplam"] += inv.vergiler_dahil_toplam
            groups[key]["faturalar"].append(inv)
        return dict(sorted(groups.items(), key=lambda x: x[1]["toplam"], reverse=True))

    def all_line_items(self) -> list[dict[str, Any]]:
        items = []
        for inv in self.aktif:
            for s in inv.satirlar:
                items.append({
                    "fatura_no": inv.fatura_no, "fatura_tarihi": inv.tarih,
                    "alici_vkn": inv.alici_vkn, "alici_unvan": inv.alici_unvan,
                    "sira_no": s.sira_no, "mal_hizmet": s.mal_hizmet,
                    "miktar": s.miktar, "birim": s.birim, "birim_fiyat": s.birim_fiyat,
                    "iskonto_tutari": s.iskonto_tutari,
                    "kdv_orani": s.kdv_orani, "kdv_tutari": s.kdv_tutari,
                    "tutar_kdv_haric": s.mal_hizmet_tutari,
                    "tutar_kdv_dahil": s.kdv_dahil_tutar,
                    "diger_vergiler": s.diger_vergiler,
                })
        return items

    def line_items_grouped_by_product(self) -> dict[str, dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = defaultdict(lambda: {
            "toplam_miktar": Decimal("0"), "toplam_tutar": Decimal("0"),
            "toplam_kdv": Decimal("0"), "fatura_sayisi": 0,
        })
        for inv in self.aktif:
            for s in inv.satirlar:
                key = s.mal_hizmet or "Belirtilmemiş"
                groups[key]["toplam_miktar"] += s.miktar
                groups[key]["toplam_tutar"] += s.mal_hizmet_tutari
                groups[key]["toplam_kdv"] += s.kdv_tutari
                groups[key]["fatura_sayisi"] += 1
        return dict(sorted(groups.items(), key=lambda x: x[1]["toplam_tutar"], reverse=True))

    def by_month(self) -> dict[str, dict[str, Any]]:
        months: dict[str, dict[str, Any]] = {}
        for inv in self.aktif:
            mk = self._extract_month(inv.tarih)
            if mk not in months:
                months[mk] = {"fatura_sayisi": 0, "kdv_haric": Decimal("0"),
                              "kdv": Decimal("0"), "toplam": Decimal("0")}
            months[mk]["fatura_sayisi"] += 1
            months[mk]["kdv_haric"] += inv.mal_hizmet_toplami
            months[mk]["kdv"] += inv.hesaplanan_kdv
            months[mk]["toplam"] += inv.vergiler_dahil_toplam
        return dict(sorted(months.items()))

    def tevkifat_summary(self) -> list[dict[str, Any]]:
        """Tevkifatlı faturaların özeti."""
        result = []
        for inv in self.aktif:
            if inv.is_tevkifatli:
                result.append({
                    "fatura_no": inv.fatura_no, "tarih": inv.tarih,
                    "alici": inv.alici_unvan, "tip": inv.tip.value,
                    "kdv_haric": inv.mal_hizmet_toplami,
                    "hesaplanan_kdv": inv.hesaplanan_kdv,
                    "tevkifat_orani": inv.tevkifat_orani,
                    "tevkifat_tutari": inv.tevkifat_tutari,
                    "net_kdv": inv.net_kdv,
                    "odenecek": inv.odenecek_tutar,
                    "tevkifat_sebebi": inv.tevkifat_sebebi,
                })
        return result

    def status_summary(self) -> dict[str, int]:
        """Onay durumu dağılımı."""
        counts: dict[str, int] = {}
        for inv in self.invoices:
            key = inv.onay_durumu.value
            counts[key] = counts.get(key, 0) + 1
        return counts

    def statistics(self) -> dict[str, Any]:
        aktif = self.aktif
        if not aktif:
            return {"toplam_fatura": len(self.invoices), "aktif_fatura": 0,
                    "iptal_silinen": len(self.iptal_silinen)}

        totals = [inv.vergiler_dahil_toplam for inv in aktif]
        return {
            "toplam_fatura": len(self.invoices),
            "aktif_fatura": len(aktif),
            "iptal_silinen": len(self.iptal_silinen),
            "toplam_satir_kalemi": sum(len(inv.satirlar) for inv in aktif),
            "toplam_kdv_haric": sum(inv.mal_hizmet_toplami for inv in aktif),
            "toplam_kdv": sum(inv.hesaplanan_kdv for inv in aktif),
            "toplam_tevkifat": sum(inv.tevkifat_tutari for inv in aktif),
            "toplam_net_kdv": sum(inv.net_kdv for inv in aktif),
            "toplam_genel": sum(totals),
            "toplam_odenecek": sum(inv.odenecek_tutar for inv in aktif),
            "ortalama_fatura": sum(totals) / len(totals),
            "en_buyuk_fatura": max(totals),
            "en_kucuk_fatura": min(totals),
            "farkli_alici_sayisi": len(set(inv.alici_vkn for inv in aktif if inv.alici_vkn)),
            "tevkifatli_fatura": sum(1 for inv in aktif if inv.is_tevkifatli),
        }

    @staticmethod
    def _extract_month(date_str: str) -> str:
        if not date_str:
            return "Bilinmeyen"
        for sep in ["/", ".", "-"]:
            if sep in date_str:
                p = date_str.split(sep)
                if len(p) == 3:
                    if sep == "-":
                        return f"{p[0]}-{p[1]}"
                    return f"{p[2]}-{p[1]}"
        return "Bilinmeyen"
