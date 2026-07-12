"""
CSV rapor oluşturucu.

Sütunlar:
- Fatura Kesim Tarihi
- Saat
- Ay
- Kurum Adı (Alıcı Ünvan)
- VKN
- Fatura No
- ETTN
- Ürün/Hizmet Açıklaması
- Miktar
- Birim
- Birim Fiyat
- Tutar (KDV Hariç)
- KDV Oranı (%)
- KDV Tutarı
- KDV'li Tutar

Encoding: UTF-8 BOM (Excel uyumlu) veya düz UTF-8.
Ayırıcı: ; (Türkçe Excel uyumu) veya , (uluslararası).

Kullanım alanları:
- Google Sheets'e import
- Microsoft Excel'e import
- LibreOffice Calc
- Veri seti olarak analiz / makine öğrenmesi
- Pivot tablo / filtreleme
"""

from __future__ import annotations

import csv
import logging
from decimal import Decimal
from io import StringIO
from pathlib import Path
from typing import Literal

from gib_otomasyon.models import Invoice

logger = logging.getLogger(__name__)


class CsvReporter:
    """
    Fatura verilerini CSV formatında dışa aktarır.

    Her fatura satırı (kalem) ayrı bir CSV satırı olur.
    Satır kalemi olmayan faturalar tek satır olarak yazılır.
    """

    HEADERS = [
        "Fatura Kesim Tarihi",
        "Saat",
        "Ay",
        "Kurum Adı",
        "VKN",
        "Fatura No",
        "ETTN",
        "Tip",
        "Durum",
        "Ürün/Hizmet Açıklaması",
        "Miktar",
        "Birim",
        "Birim Fiyat",
        "Tutar (KDV Hariç)",
        "KDV Oranı (%)",
        "KDV Tutarı",
        "KDV'li Tutar",
        "Tevkifat Tutarı",
        "Ödenecek",
    ]

    def __init__(self, invoices: list[Invoice]) -> None:
        self.invoices = invoices

    def generate(
        self,
        output_path: str | Path,
        delimiter: Literal[",", ";", "\t"] = ";",
        encoding: str = "utf-8-sig",
        decimal_separator: Literal[".", ","] = ",",
    ) -> bool:
        """
        CSV dosyası oluştur.

        Args:
            output_path: Çıktı dosya yolu (.csv)
            delimiter: Sütun ayırıcı (';' Türkçe Excel, ',' uluslararası, '\\t' TSV)
            encoding: 'utf-8-sig' (Excel BOM), 'utf-8' (düz)
            decimal_separator: Ondalık ayırıcı (',' Türkçe, '.' uluslararası)

        Returns:
            Başarı durumu
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            rows = self._build_rows(decimal_separator)

            with open(path, "w", newline="", encoding=encoding) as f:
                writer = csv.writer(f, delimiter=delimiter, quoting=csv.QUOTE_MINIMAL)
                writer.writerow(self.HEADERS)
                writer.writerows(rows)

            logger.info(
                f"CSV raporu oluşturuldu: {path} "
                f"({len(rows)} satır, ayırıcı='{delimiter}', encoding={encoding})"
            )
            return True

        except Exception as e:
            logger.error(f"CSV oluşturma hatası: {e}")
            return False

    def generate_google_sheets(self, output_path: str | Path) -> bool:
        """Google Sheets uyumlu CSV (virgül ayırıcı, nokta ondalık, UTF-8)."""
        return self.generate(
            output_path,
            delimiter=",",
            encoding="utf-8",
            decimal_separator=".",
        )

    def generate_excel_tr(self, output_path: str | Path) -> bool:
        """Türkçe Excel uyumlu CSV (noktalı virgül, virgül ondalık, UTF-8 BOM)."""
        return self.generate(
            output_path,
            delimiter=";",
            encoding="utf-8-sig",
            decimal_separator=",",
        )

    def generate_gib_style(self, output_path: str | Path) -> bool:
        """
        GİB fatura takip formatında basit CSV.

        Sütunlar: Fatura Tarihi | Ay | Kurum Adı | Fatura No | Ürün/Hizmet Açıklaması | Tutar (TL)

        Her satır kalemi ayrı satır. Tutar = KDV hariç tutar.
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        GIB_HEADERS = [
            "Fatura Tarihi", "Ay", "Kurum Adı", "Fatura No",
            "Ürün/Hizmet Açıklaması", "Tutar (TL)", "Durum", "Tevkifat",
        ]

        try:
            rows: list[list[str]] = []

            for inv in self.invoices:
                # Tarihi DD.MM.YYYY formatına çevir
                tarih = self._convert_date_format(inv.tarih)
                ay = self._extract_month_name_upper(inv.tarih)
                kurum = inv.alici_unvan or inv.alici_vkn or ""
                fatura_no = inv.fatura_no or ""

                if inv.satirlar:
                    for satir in inv.satirlar:
                        tutar_str = self._fmt_gib(satir.mal_hizmet_tutari)
                        durum = inv.onay_durumu.value if hasattr(inv.onay_durumu, 'value') else ""
                        tevk = self._fmt_gib(inv.tevkifat_tutari) if inv.tevkifat_tutari else ""
                        rows.append([
                            tarih, ay, kurum, fatura_no,
                            satir.mal_hizmet, tutar_str, durum, tevk,
                        ])
                else:
                    tutar_str = self._fmt_gib(inv.mal_hizmet_toplami)
                    durum = inv.onay_durumu.value if hasattr(inv.onay_durumu, 'value') else ""
                    tevk = self._fmt_gib(inv.tevkifat_tutari) if inv.tevkifat_tutari else ""
                    rows.append([tarih, ay, kurum, fatura_no, "", tutar_str, durum, tevk])

            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f, delimiter=",", quoting=csv.QUOTE_MINIMAL)
                writer.writerow(GIB_HEADERS)
                writer.writerows(rows)

            logger.info(f"GİB tarzı CSV oluşturuldu: {path} ({len(rows)} satır)")
            return True

        except Exception as e:
            logger.error(f"GİB CSV hatası: {e}")
            return False

    def to_string(self, delimiter: str = ",", decimal_separator: str = ".") -> str:
        """CSV'yi string olarak döndür (GUI preview, test vs.)."""
        rows = self._build_rows(decimal_separator)
        buf = StringIO()
        writer = csv.writer(buf, delimiter=delimiter, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(self.HEADERS)
        writer.writerows(rows)
        return buf.getvalue()

    # ------------------------------------------------------------------
    # İç metotlar
    # ------------------------------------------------------------------
    def _build_rows(self, decimal_sep: str = ",") -> list[list[str]]:
        rows: list[list[str]] = []

        for inv in self.invoices:
            ay = self._extract_month_name(inv.tarih)
            tip = inv.tip.value if hasattr(inv.tip, 'value') else str(inv.tip)
            durum = inv.onay_durumu.value if hasattr(inv.onay_durumu, 'value') else str(inv.onay_durumu)

            if inv.satirlar:
                for satir in inv.satirlar:
                    rows.append([
                        inv.tarih, inv.saat, ay, inv.alici_unvan, inv.alici_vkn,
                        inv.fatura_no, inv.ettn, tip, durum,
                        satir.mal_hizmet,
                        self._fmt(satir.miktar, decimal_sep), satir.birim,
                        self._fmt(satir.birim_fiyat, decimal_sep),
                        self._fmt(satir.mal_hizmet_tutari, decimal_sep),
                        self._fmt(satir.kdv_orani, decimal_sep),
                        self._fmt(satir.kdv_tutari, decimal_sep),
                        self._fmt(satir.kdv_dahil_tutar, decimal_sep),
                        self._fmt(inv.tevkifat_tutari, decimal_sep) if inv.tevkifat_tutari else "",
                        self._fmt(inv.odenecek_tutar, decimal_sep),
                    ])
            else:
                rows.append([
                    inv.tarih, inv.saat, ay, inv.alici_unvan, inv.alici_vkn,
                    inv.fatura_no, inv.ettn, tip, durum,
                    "(Toplam)", "", "", "",
                    self._fmt(inv.mal_hizmet_toplami, decimal_sep), "",
                    self._fmt(inv.hesaplanan_kdv, decimal_sep),
                    self._fmt(inv.vergiler_dahil_toplam, decimal_sep),
                    self._fmt(inv.tevkifat_tutari, decimal_sep) if inv.tevkifat_tutari else "",
                    self._fmt(inv.odenecek_tutar, decimal_sep),
                ])

        return rows

    @staticmethod
    def _fmt(value: Decimal, decimal_sep: str = ",") -> str:
        """Decimal → formatlı string."""
        if value == 0:
            return "0" + decimal_sep + "00"
        s = f"{value:.2f}"
        if decimal_sep == ",":
            s = s.replace(".", ",")
        return s

    @staticmethod
    def _extract_month_name(date_str: str) -> str:
        """Tarihten Türkçe ay adı çıkar."""
        months = {
            "01": "Ocak", "02": "Şubat", "03": "Mart", "04": "Nisan",
            "05": "Mayıs", "06": "Haziran", "07": "Temmuz", "08": "Ağustos",
            "09": "Eylül", "10": "Ekim", "11": "Kasım", "12": "Aralık",
        }
        if not date_str:
            return ""

        month_num = ""
        if "/" in date_str:
            parts = date_str.split("/")
            if len(parts) == 3:
                month_num = parts[1]
        elif "." in date_str:
            parts = date_str.split(".")
            if len(parts) == 3:
                month_num = parts[1]
        elif "-" in date_str:
            parts = date_str.split("-")
            if len(parts) >= 2:
                month_num = parts[1]

        return months.get(month_num.zfill(2), "")

    @staticmethod
    def _extract_month_name_upper(date_str: str) -> str:
        """Tarihten büyük harfli Türkçe ay adı çıkar (GİB formatı)."""
        months = {
            "01": "OCAK", "02": "ŞUBAT", "03": "MART", "04": "NİSAN",
            "05": "MAYIS", "06": "HAZİRAN", "07": "TEMMUZ", "08": "AĞUSTOS",
            "09": "EYLÜL", "10": "EKİM", "11": "KASIM", "12": "ARALIK",
        }
        if not date_str:
            return ""
        month_num = ""
        for sep in ["/", ".", "-"]:
            if sep in date_str:
                parts = date_str.split(sep)
                if len(parts) >= 2:
                    month_num = parts[1] if sep != "-" else parts[1]
                    break
        return months.get(month_num.zfill(2), "")

    @staticmethod
    def _convert_date_format(date_str: str) -> str:
        """DD/MM/YYYY → DD.MM.YYYY formatına çevir."""
        if not date_str:
            return ""
        return date_str.replace("/", ".")

    @staticmethod
    def _fmt_gib(value: Decimal) -> str:
        """GİB tarzı tutar: 1000 → '1000', 3333.33 → '3.333,33'"""
        if value == 0:
            return "0"
        # Tam sayı mı?
        if value == value.to_integral_value():
            return str(int(value))
        # Ondalıklı
        s = f"{value:.2f}"
        parts = s.split(".")
        # Binlik ayırıcı
        integer_part = parts[0]
        groups = []
        while len(integer_part) > 3:
            groups.insert(0, integer_part[-3:])
            integer_part = integer_part[:-3]
        groups.insert(0, integer_part)
        formatted = ".".join(groups)
        return f"{formatted},{parts[1]}"
