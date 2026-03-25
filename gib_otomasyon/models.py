"""
Veri modelleri — Fatura, Satır Kalemi, Özet ve Konfigürasyon sınıfları.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Optional


class InvoiceType(Enum):
    SATIS = "SATIŞ"
    IADE = "İADE"
    TEVKIFAT = "TEVKİFAT"
    ISTISNA = "İSTİSNA"
    OZELMATRAH = "ÖZEL MATRAH"
    IHRAC = "İHRAÇ"
    DIGER = "DİĞER"


class InvoiceStatus(Enum):
    """Fatura onay durumu (GİB portalından)."""
    ONAYLANDI = "Onaylandı"
    SILINMIS = "Silinmiş"
    IPTAL = "İptal"
    ONAYLANMADI = "Onaylanmadı"
    BEKLEMEDE = "Beklemede"
    IPTAL_ASAMASINDA = "İptal Aşamasında"
    BILINMIYOR = "Bilinmiyor"


@dataclass
class LineItem:
    """Tek bir fatura satırı."""
    sira_no: int = 0
    mal_hizmet: str = ""
    miktar: Decimal = Decimal("0")
    birim: str = "Adet"
    birim_fiyat: Decimal = Decimal("0")
    iskonto_orani: Decimal = Decimal("0")
    iskonto_tutari: Decimal = Decimal("0")
    kdv_orani: Decimal = Decimal("0")
    kdv_tutari: Decimal = Decimal("0")
    mal_hizmet_tutari: Decimal = Decimal("0")
    diger_vergiler: str = ""

    @property
    def kdv_dahil_tutar(self) -> Decimal:
        return (self.mal_hizmet_tutari + self.kdv_tutari).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


@dataclass
class Invoice:
    """Tek bir fatura."""
    ettn: str = ""
    fatura_no: str = ""
    tarih: str = ""
    saat: str = ""
    tip: InvoiceType = InvoiceType.SATIS
    senaryo: str = ""

    # Onay durumu
    onay_durumu: InvoiceStatus = InvoiceStatus.BILINMIYOR

    # Taraflar
    satici_vkn: str = ""
    satici_unvan: str = ""
    alici_vkn: str = ""
    alici_unvan: str = ""

    # Tutarlar
    mal_hizmet_toplami: Decimal = Decimal("0")
    toplam_iskonto: Decimal = Decimal("0")
    hesaplanan_kdv: Decimal = Decimal("0")
    vergiler_dahil_toplam: Decimal = Decimal("0")
    odenecek_tutar: Decimal = Decimal("0")

    # Tevkifat
    tevkifat_orani: Decimal = Decimal("0")
    tevkifat_tutari: Decimal = Decimal("0")
    tevkifat_sebebi: str = ""

    # Satır kalemleri
    satirlar: list[LineItem] = field(default_factory=list)

    # Notlar
    notlar: str = ""

    # Kaynak
    kaynak_html: str = ""
    kaynak_pdf: str = ""

    @property
    def is_aktif(self) -> bool:
        """
        Fatura aktif mi (KDV hesaplamalarına dahil edilmeli mi)?
        Onaylanmadı, Silinmiş, İptal ve İptal Aşamasında olanlar false döner.
        """
        return self.onay_durumu in (InvoiceStatus.ONAYLANDI, InvoiceStatus.BILINMIYOR)

    @property
    def is_tevkifatli(self) -> bool:
        return self.tip == InvoiceType.TEVKIFAT or self.tevkifat_tutari > 0

    @property
    def net_kdv(self) -> Decimal:
        """Tevkifat sonrası net KDV (satıcının aldığı)."""
        return self.hesaplanan_kdv - self.tevkifat_tutari

    @property
    def kdv_orani_dagilimi(self) -> dict[Decimal, Decimal]:
        dagilim: dict[Decimal, Decimal] = {}
        for s in self.satirlar:
            oran = s.kdv_orani
            dagilim[oran] = dagilim.get(oran, Decimal("0")) + s.kdv_tutari
        return dagilim

    def to_dict(self) -> dict:
        d = asdict(self)
        def convert(obj):
            if isinstance(obj, Decimal):
                return str(obj)
            if isinstance(obj, (InvoiceType, InvoiceStatus)):
                return obj.value
            return obj
        def walk(node):
            if isinstance(node, dict):
                return {k: walk(v) for k, v in node.items()}
            if isinstance(node, list):
                return [walk(i) for i in node]
            return convert(node)
        return walk(d)


@dataclass
class InvoiceSummary:
    """Fatura seti özet raporu."""
    toplam_fatura: int = 0
    aktif_fatura: int = 0
    iptal_silinen: int = 0
    toplam_mal_hizmet: Decimal = Decimal("0")
    toplam_iskonto: Decimal = Decimal("0")
    toplam_kdv: Decimal = Decimal("0")
    toplam_tevkifat: Decimal = Decimal("0")
    toplam_net_kdv: Decimal = Decimal("0")
    toplam_genel: Decimal = Decimal("0")
    toplam_odenecek: Decimal = Decimal("0")
    kdv_dagilimi: dict[str, Decimal] = field(default_factory=dict)
    vkn_bazli: dict[str, Decimal] = field(default_factory=dict)
    tarih_araligi: tuple[str, str] = ("", "")
    faturalar: list[Invoice] = field(default_factory=list)

    @classmethod
    def from_invoices(cls, faturalar: list[Invoice]) -> "InvoiceSummary":
        ozet = cls()
        ozet.toplam_fatura = len(faturalar)
        ozet.faturalar = faturalar

        tarihler = []
        for f in faturalar:
            if f.is_aktif:
                ozet.aktif_fatura += 1
                ozet.toplam_mal_hizmet += f.mal_hizmet_toplami
                ozet.toplam_iskonto += f.toplam_iskonto
                ozet.toplam_kdv += f.hesaplanan_kdv
                ozet.toplam_tevkifat += f.tevkifat_tutari
                ozet.toplam_net_kdv += f.net_kdv
                ozet.toplam_genel += f.vergiler_dahil_toplam
                ozet.toplam_odenecek += f.odenecek_tutar

                for oran, tutar in f.kdv_orani_dagilimi.items():
                    key = f"%{oran}"
                    ozet.kdv_dagilimi[key] = ozet.kdv_dagilimi.get(key, Decimal("0")) + tutar

                vkn_key = f"{f.alici_vkn} - {f.alici_unvan}"
                ozet.vkn_bazli[vkn_key] = ozet.vkn_bazli.get(vkn_key, Decimal("0")) + f.vergiler_dahil_toplam
            else:
                ozet.iptal_silinen += 1

            if f.tarih:
                tarihler.append(f.tarih)

        if tarihler:
            def _sort_key(d: str) -> str:
                """GG/AA/YYYY formatındaki tarihi sıralama için YYYYAAGG formatına çevirir."""
                parts = d.replace("-", "/").split("/")
                if len(parts) == 3:
                    return f"{parts[2]}{parts[1]}{parts[0]}"
                return d

            tarihler.sort(key=_sort_key)
            ozet.tarih_araligi = (tarihler[0], tarihler[-1])

        return ozet