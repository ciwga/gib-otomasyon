"""
GİB e-Arşiv fatura HTML ayrıştırıcı.
"""

from __future__ import annotations

import json
import logging
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

from bs4 import BeautifulSoup, Tag

from gib_otomasyon.models import Invoice, LineItem, InvoiceType, InvoiceStatus

logger = logging.getLogger(__name__)


# ======================================================================
# Yardımcılar
# ======================================================================
def _parse_decimal(text: str) -> Decimal:
    """Türkçe sayı formatını Decimal'e çevir."""
    if not text:
        return Decimal("0")
    cleaned = text.strip()
    cleaned = re.sub(r'\s*(TL|₺|TRY)\s*$', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'^[%]\s*', '', cleaned)
    # "78.000" (tam sayı), "1.666,66666667", "15.600,00"
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    cleaned = re.sub(r"[^\d.\-]", "", cleaned)
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _text(el) -> str:
    if el is None:
        return ""
    text = el.get_text(strip=True) if isinstance(el, Tag) else str(el)
    return re.sub(r"\s+", " ", text).strip()


def _first_line(td: Tag) -> str:
    """Bir td'den <br> öncesi ilk satırı çıkar."""
    br = td.find("br")
    if br:
        parts = []
        for child in td.children:
            if child == br or (isinstance(child, Tag) and child.name == "br"):
                break
            if isinstance(child, str):
                parts.append(child.strip())
            elif isinstance(child, Tag):
                parts.append(child.get_text(strip=True))
        line = " ".join(p for p in parts if p).strip()
        # nbsp temizle
        line = line.replace("\xa0", " ").strip()
        if line and len(line) >= 3:
            return line
    return _text(td).replace("\xa0", " ").strip()


# ======================================================================
# Parser
# ======================================================================
class InvoiceHtmlParser:
    """GİB e-Arşiv fatura HTML dosyalarını ayrıştırır."""

    def parse_file(self, filepath: str | Path) -> Optional[Invoice]:
        path = Path(filepath)
        if not path.exists():
            return None
        try:
            html = path.read_text(encoding="utf-8")
            return self.parse_html(html, source_file=str(path))
        except Exception as e:
            logger.error(f"Dosya hatası ({path.name}): {e}")
            return None

    def parse_html(self, html: str, source_file: str = "") -> Optional[Invoice]:
        try:
            soup = BeautifulSoup(html, "html.parser")
            inv = Invoice(kaynak_html=source_file)

            meta = self._extract_metadata(html)
            kdv_rates = self._extract_kdv_rates(meta)
            self._apply_metadata(meta, inv)
            self._find_unvan(soup, inv)
            self._parse_line_items(soup, inv, kdv_rates)
            self._parse_totals(soup, inv)
            self._parse_tevkifat(soup, inv)
            self._parse_notes(soup, inv)
            
            # Saat bilgisini HTML üzerinden doğrudan çıkar
            self._parse_saat(soup, inv)

            return inv
        except Exception as e:
            logger.error(f"Parse hatası: {e}")
            return None

    def parse_directory(self, directory: str | Path) -> list[Invoice]:
        dirpath = Path(directory)
        if not dirpath.is_dir():
            logger.error(f"Dizin bulunamadı: {dirpath}")
            return []

        invoices = []
        html_files = sorted(dirpath.glob("*.html"))
        for f in html_files:
            inv = self.parse_file(f)
            if inv:
                invoices.append(inv)
                logger.info(f"Ayrıştırıldı: {f.name} → {inv.fatura_no}")
            else:
                logger.warning(f"Ayrıştırılamadı: {f.name}")

        logger.info(f"Toplam {len(invoices)}/{len(html_files)} fatura ayrıştırıldı.")

        # Dizin içerisinde scraper üzerinden kayıt edilen dispatch durumu (İptal/Silinmiş vs.) mevcutsa oku
        status_file = dirpath / "status_data.json"
        if status_file.exists() and invoices:
            try:
                status_data = json.loads(status_file.read_text(encoding="utf-8"))
                self.set_invoice_statuses(invoices, status_data)
                logger.info(f"Fatura durumları başarıyla güncellendi ({len(status_data)} API kaydı okundu).")
            except Exception as e:
                logger.error(f"Durum verisi (status_data.json) okunamadı veya eşleştirilemedi: {e}")

        return invoices

    # ==================================================================
    # 1. Metadata
    # ==================================================================
    def _extract_metadata(self, html: str) -> dict[str, str]:
        meta: dict[str, str] = {}
        for key, val in re.findall(r'"(\w[\w()]*?)"\s*:\s*"([^"]*)"', html):
            k = key.lower().strip()
            if k not in meta or not meta[k]:
                meta[k] = val.strip()

        # ETTN UUID
        m = re.search(r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}', html, re.I)
        if m and "ettn" not in meta:
            meta["ettn"] = m.group(0)

        # GIB fatura no
        m2 = re.search(r'GIB\d{13,16}', html)
        if m2 and "no" not in meta:
            meta["no"] = m2.group(0)

        return meta

    def _extract_kdv_rates(self, meta: dict[str, str]) -> list[Decimal]:
        rates = []
        for key in meta:
            m = re.match(r'(?:hesaplanankdv|kdvmatrah)\((\d+)\)', key, re.I)
            if m:
                r = Decimal(m.group(1))
                if r not in rates:
                    rates.append(r)
        return rates

    def _apply_metadata(self, meta: dict[str, str], inv: Invoice) -> None:
        inv.ettn = meta.get("ettn", "")
        inv.fatura_no = meta.get("no", "")

        raw_date = meta.get("tarih", "")
        if raw_date and "-" in raw_date:
            p = raw_date.split("-")
            if len(p) == 3:
                inv.tarih = f"{p[2]}/{p[1]}/{p[0]}"
        elif raw_date:
            inv.tarih = raw_date

        inv.saat = meta.get("saat", "")
        inv.tip = self._resolve_type(meta.get("tip", ""))
        inv.senaryo = meta.get("senaryo", "")
        inv.alici_vkn = meta.get("avkntckn", "").strip()
        inv.satici_vkn = meta.get("vkntckn", "").strip()

        if "malhizmettoplam" in meta:
            inv.mal_hizmet_toplami = _parse_decimal(meta["malhizmettoplam"])
        if "odenecek" in meta:
            inv.odenecek_tutar = _parse_decimal(meta["odenecek"])
        if "vergidahil" in meta:
            inv.vergiler_dahil_toplam = _parse_decimal(meta["vergidahil"])
        for k, v in meta.items():
            if k.startswith("hesaplanankdv"):
                inv.hesaplanan_kdv += _parse_decimal(v)

    # ==================================================================
    # 2. Ünvan — GİB HTML: <tr><td>SAYIN</td></tr> → sonraki satır = ünvan
    # ==================================================================
    def _find_unvan(self, soup: BeautifulSoup, inv: Invoice) -> None:
        for td in soup.find_all("td"):
            cell_text = _text(td).replace("\xa0", " ").strip()

            # Tam "SAYIN" olan hücre (tek başına bir satırda)
            if cell_text == "SAYIN":
                parent_tr = td.find_parent("tr")
                if parent_tr:
                    next_tr = parent_tr.find_next_sibling("tr")
                    if next_tr:
                        first_td = next_tr.find("td")
                        if first_td:
                            inv.alici_unvan = _first_line(first_td)
                            return

            # "SAYIN" yanında hücrede ünvan olan yapı
            if cell_text == "SAYIN":
                nxt = td.find_next_sibling("td")
                if nxt:
                    inv.alici_unvan = _first_line(nxt)
                    return

        # Fallback: VKN yakınında ünvan ara
        if not inv.alici_unvan and inv.alici_vkn:
            for td in soup.find_all("td"):
                if inv.alici_vkn in _text(td):
                    # Önceki satırda ünvan olabilir
                    parent_tr = td.find_parent("tr")
                    if parent_tr:
                        prev_tr = parent_tr.find_previous_sibling("tr")
                        if prev_tr:
                            first_td = prev_tr.find("td")
                            if first_td:
                                candidate = _first_line(first_td)
                                if candidate and len(candidate) > 3 and "VKN" not in candidate:
                                    inv.alici_unvan = candidate
                                    return

    # ==================================================================
    # 3. Satır Kalemleri — GİB 11 sütunlu tablo
    # ==================================================================
    def _parse_line_items(
        self, soup: BeautifulSoup, inv: Invoice, kdv_rates: list[Decimal]
    ) -> None:
        # "Sıra No" başlıklı tabloyu bul
        line_table = None
        for t in soup.find_all("table"):
            first_tr = t.find("tr")
            if first_tr and "Sıra No" in _text(first_tr):
                line_table = t
                break

        if not line_table:
            return

        rows = line_table.find_all("tr")
        if len(rows) < 2:
            return

        # Başlık satırı → kolon indekslerini belirle
        header_cells = [_text(c).lower() for c in rows[0].find_all(["td", "th"])]
        col = self._map_gib_columns(header_cells)

        default_kdv = kdv_rates[0] if len(kdv_rates) == 1 else Decimal("0")

        for row in rows[1:]:
            cells = row.find_all("td")
            if len(cells) < 5:
                continue

            # Boş satır kontrolü
            sira_text = _text(cells[col["sira"]]) if "sira" in col else ""
            mal_text = _text(cells[col["mal"]]) if "mal" in col else ""
            if not sira_text and not mal_text:
                continue

            item = LineItem()
            item.sira_no = int(_parse_decimal(sira_text) or 0)
            item.mal_hizmet = mal_text

            # Miktar + Birim (GİB: "1 Adet", "2 Kg" tek hücrede)
            if "miktar" in col:
                raw_miktar = _text(cells[col["miktar"]])
                item.miktar, item.birim = self._split_miktar_birim(raw_miktar)

            # Birim Fiyat
            if "fiyat" in col:
                item.birim_fiyat = _parse_decimal(_text(cells[col["fiyat"]]))

            # İskonto
            if "isk_tutar" in col:
                item.iskonto_tutari = _parse_decimal(_text(cells[col["isk_tutar"]]))

            # KDV Oranı
            if "kdv_oran" in col:
                item.kdv_orani = _parse_decimal(_text(cells[col["kdv_oran"]]))
            if item.kdv_orani == 0 and default_kdv > 0:
                item.kdv_orani = default_kdv

            # KDV Tutarı
            if "kdv_tutar" in col:
                item.kdv_tutari = _parse_decimal(_text(cells[col["kdv_tutar"]]))

            # Mal Hizmet Tutarı (KDV hariç)
            if "tutar" in col:
                item.mal_hizmet_tutari = _parse_decimal(_text(cells[col["tutar"]]))

            # Hesaplama fallback
            if item.mal_hizmet_tutari == 0 and item.birim_fiyat > 0:
                item.mal_hizmet_tutari = item.birim_fiyat * item.miktar
            if item.birim_fiyat == 0 and item.miktar > 0 and item.mal_hizmet_tutari > 0:
                item.birim_fiyat = (item.mal_hizmet_tutari / item.miktar).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            if item.kdv_tutari == 0 and item.kdv_orani > 0 and item.mal_hizmet_tutari > 0:
                item.kdv_tutari = (item.mal_hizmet_tutari * item.kdv_orani / 100).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

            # Diğer Vergiler (tevkifat bilgisi satır bazında)
            if "diger_vergi" in col and col["diger_vergi"] < len(cells):
                item.diger_vergiler = _text(cells[col["diger_vergi"]])

            if item.mal_hizmet or item.mal_hizmet_tutari > 0:
                inv.satirlar.append(item)

    def _map_gib_columns(self, headers: list[str]) -> dict[str, int]:
        """GİB 11 sütunlu tablo için kolon eşleme."""
        col: dict[str, int] = {}
        for i, h in enumerate(headers):
            hl = h.lower()
            if "sıra" in hl or "no" == hl:
                col.setdefault("sira", i)
            elif "mal" in hl and "hizmet" in hl and "tutar" in hl:
                col["tutar"] = i
            elif "mal" in hl or "hizmet" in hl or "açıklama" in hl:
                col.setdefault("mal", i)
            elif "miktar" in hl:
                col.setdefault("miktar", i)
            elif "birim fiyat" in hl or "fiyat" in hl:
                col.setdefault("fiyat", i)
            elif "kdv" in hl and "oran" in hl:
                col["kdv_oran"] = i
            elif "kdv" in hl and "tutar" in hl:
                col["kdv_tutar"] = i
            elif "iskonto" in hl and "tutar" in hl:
                col["isk_tutar"] = i
            elif "iskonto" in hl and "oran" in hl:
                col.setdefault("isk_oran", i)
            elif "diğer" in hl or "diger" in hl or "other" in hl:
                col["diger_vergi"] = i
        return col

    @staticmethod
    def _split_miktar_birim(raw: str) -> tuple[Decimal, str]:
        """'1 Adet' → (Decimal('1'), 'Adet'), '2,5 Kg' → (Decimal('2.5'), 'Kg')"""
        if not raw:
            return Decimal("1"), "Adet"
        raw = raw.replace("\xa0", " ").strip()
        # "1 Adet", "2 Kg", "1,5 Lt"
        m = re.match(r'^([\d.,]+)\s*(.*)$', raw)
        if m:
            miktar = _parse_decimal(m.group(1))
            birim = m.group(2).strip() or "Adet"
            return miktar, birim
        return Decimal("1"), raw or "Adet"

    # ==================================================================
    # 4. Toplamlar
    # ==================================================================
    def _parse_totals(self, soup: BeautifulSoup, inv: Invoice) -> None:
        # Budget tablosu
        for cell in soup.find_all(class_=re.compile(r"lineTableBudget", re.I)):
            parent = cell.find_parent("tr")
            if not parent:
                continue
            row_text = _text(parent).lower()
            tds = parent.find_all("td")
            val = Decimal("0")
            for td in reversed(tds):
                v = _parse_decimal(_text(td))
                if v != 0:
                    val = v
                    break
            if any(k in row_text for k in ["mal hizmet toplam", "ara toplam"]):
                if inv.mal_hizmet_toplami == 0:
                    inv.mal_hizmet_toplami = val
            elif any(k in row_text for k in ["hesaplanan kdv", "toplam vergi"]):
                if inv.hesaplanan_kdv == 0:
                    inv.hesaplanan_kdv = val
            elif "vergiler dahil" in row_text:
                if inv.vergiler_dahil_toplam == 0:
                    inv.vergiler_dahil_toplam = val
            elif "ödenecek" in row_text:
                if inv.odenecek_tutar == 0:
                    inv.odenecek_tutar = val
            # Tevkifat satırları
            elif "tevkifat" in row_text and "oran" not in row_text and "tabi" not in row_text and "üzerinden" not in row_text:
                if inv.tevkifat_tutari == 0:
                    inv.tevkifat_tutari = val

        # Satırlardan doğrula
        if inv.satirlar:
            s_top = sum(s.mal_hizmet_tutari for s in inv.satirlar)
            s_kdv = sum(s.kdv_tutari for s in inv.satirlar)
            if inv.mal_hizmet_toplami == 0:
                inv.mal_hizmet_toplami = s_top
            if inv.hesaplanan_kdv == 0:
                inv.hesaplanan_kdv = s_kdv
        if inv.vergiler_dahil_toplam == 0 and inv.mal_hizmet_toplami > 0:
            inv.vergiler_dahil_toplam = inv.mal_hizmet_toplami + inv.hesaplanan_kdv
        if inv.odenecek_tutar == 0:
            inv.odenecek_tutar = inv.vergiler_dahil_toplam

    # ==================================================================
    # 4b. Tevkifat
    # ==================================================================
    def _parse_tevkifat(self, soup: BeautifulSoup, inv: Invoice) -> None:
        """Tevkifat oranı, tutarı ve sebebini çıkar."""
        full_text = soup.get_text()

        # Tevkifat oranı
        rate_match = re.search(r'[Tt]evkifat\s*\(%?\s*([\d,]+)', full_text)
        if rate_match:
            inv.tevkifat_orani = _parse_decimal(rate_match.group(1))

        # Tevkifat tutarı
        if inv.tevkifat_tutari == 0:
            tutar_match = re.search(
                r'[Tt]evkifat\s*\([^)]*\)\s*[=:]?\s*([\d.,]+)\s*(?:TL)?',
                full_text
            )
            if tutar_match:
                inv.tevkifat_tutari = _parse_decimal(tutar_match.group(1))

        # Tevkifat sebebi
        sebep_match = re.search(r'Tevkifat\s+Sebebi\s*:\s*(.+?)(?:\[|$)', full_text)
        if sebep_match:
            inv.tevkifat_sebebi = sebep_match.group(1).strip()

    # ==================================================================
    # 4c. Fatura Saati
    # ==================================================================
    def _parse_saat(self, soup: BeautifulSoup, inv: Invoice) -> None:
        """HTML metninden fatura saatini (HH:MM veya HH:MM:SS) çıkarır."""
        if inv.saat:
            return
            
        for el in soup.find_all(["td", "span", "div", "th"]):
            text = _text(el)
            if "Fatura Tarihi" in text:
                parent = el.find_parent("tr")
                if parent:
                    full_text = _text(parent)
                    m = re.search(r'(\d{2}:\d{2}(?::\d{2})?)', full_text)
                    if m:
                        inv.saat = m.group(1)
                        return

    # ==================================================================
    # Onay Durumu (harici veri ile set)
    # ==================================================================
    def set_invoice_statuses(
        self, invoices: list[Invoice], status_data: list[dict]
    ) -> None:
        """
        GİB dispatch API'den gelen onay durumu verilerini faturalara uygula.
        """
        ettn_map = {d.get("ettn", ""): d for d in status_data}

        for inv in invoices:
            raw_data = ettn_map.get(inv.ettn)
            if not raw_data:
                # Fatura no ile de eşle
                for d in status_data:
                    if d.get("belgeNumarasi", "") == inv.fatura_no:
                        raw_data = d
                        break

            inv.onay_durumu = self._resolve_status(raw_data)

    @staticmethod
    def _resolve_status(raw_data: Optional[dict]) -> InvoiceStatus:
        """API'den dönen JSON sözlüğüne bakarak fatura durumunu çözer."""
        if not raw_data:
            return InvoiceStatus.BILINMIYOR

        raw_status = raw_data.get("onayDurumu", "").strip()
        raw_lower = raw_status.lower()

        # İptal/İtiraz sürecinde olanlar kontrolü
        if "onaylandı" in raw_lower:
            if "iptalItiraz" in raw_data or "talepDurum" in raw_data:
                return InvoiceStatus.IPTAL_ASAMASINDA
            return InvoiceStatus.ONAYLANDI

        if "silin" in raw_lower:
            return InvoiceStatus.SILINMIS
        if "iptal" in raw_lower:
            return InvoiceStatus.IPTAL
        if "onaylanmadı" in raw_lower:
            return InvoiceStatus.ONAYLANMADI
        if "bekle" in raw_lower:
            return InvoiceStatus.BEKLEMEDE

        return InvoiceStatus.BILINMIYOR

    # ==================================================================
    # 5. Notlar
    # ==================================================================
    def _parse_notes(self, soup: BeautifulSoup, inv: Invoice) -> None:
        parts = []
        for el in soup.find_all(["td", "div"]):
            text = _text(el)
            if text.startswith("Not:") or text.startswith("NOT:"):
                parts.append(text)
        inv.notlar = " | ".join(parts) if parts else ""

    # ==================================================================
    # Yardımcılar
    # ==================================================================
    @staticmethod
    def _resolve_type(text: str) -> InvoiceType:
        t = text.upper().replace("İ", "I").replace("Ş", "S")
        if "TEVKIFAT" in t:
            return InvoiceType.TEVKIFAT
        if "IADE" in t:
            return InvoiceType.IADE
        if "ISTISNA" in t:
            return InvoiceType.ISTISNA
        return InvoiceType.SATIS