"""
HTML → PDF dönüştürücü.

Çoklu backend desteği:
1. WeasyPrint (tercih edilen — Selenium gerektirmez, Termux uyumlu)
2. Playwright (hızlı, headless)
3. Selenium (fallback)

PDF birleştirme: pypdf.
"""

from __future__ import annotations

import base64
import logging
import re
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class PdfBackend(Enum):
    WEASYPRINT = "weasyprint"
    PLAYWRIGHT = "playwright"
    SELENIUM = "selenium"


# Backend algılama
def _detect_backend() -> PdfBackend:
    """Mevcut ortamda kullanılabilir en iyi backend'i algıla."""
    try:
        import weasyprint  # noqa: F401
        return PdfBackend.WEASYPRINT
    except ImportError:
        pass

    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return PdfBackend.PLAYWRIGHT
    except ImportError:
        pass

    try:
        from selenium import webdriver  # noqa: F401
        return PdfBackend.SELENIUM
    except ImportError:
        pass

    raise ImportError(
        "PDF dönüştürme için en az birini kurun:\n"
        "  pip install weasyprint        (Tercih edilen, hafif)\n"
        "  pip install playwright         (Hızlı, headless)\n"
        "  pip install selenium pypdf     (Fallback)"
    )


# ======================================================================
# HTML Ön İşleme (Tüm backend'ler için ortak)
# ======================================================================
_INJECT_CSS = """
<style>
  @page { size: A4; margin: 8mm; }
  body {
    margin: 0; padding: 8px;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 10px;
    width: 100%; box-sizing: border-box;
  }
  table { width: 100%; border-collapse: collapse; margin-bottom: 2px; }
  td, th { padding: 2px 4px; height: auto; }
  p { margin: 2px 0; }
  .lineTableBudgetTd { text-align: right; white-space: nowrap; }
  table, tr, td, th, div { page-break-inside: avoid; }
</style>
"""


def _sanitize_html(html: str) -> str:
    """HTML ön işleme: DOCTYPE, genişlik temizleme, CSS enjeksiyonu."""
    # DOCTYPE ekle
    if "<!doctype" not in html[:200].lower():
        html = "<!DOCTYPE html>\n" + html

    # Sabit genişlikleri temizle
    html = re.sub(r'width\s*=\s*["\']\d+["\']', '', html)

    # Gereksiz <br> tekrarları
    html = re.sub(r'(<br\s*/?>\s*){3,}', '<br><br>', html)

    # Gömülü margin temizle
    html = re.sub(r'style="[^"]*margin[^"]*"', '', html)

    # CSS enjekte et
    if "</head>" in html:
        html = html.replace("</head>", _INJECT_CSS + "</head>")
    elif "<body" in html:
        html = html.replace("<body", _INJECT_CSS + "<body")
    else:
        html = _INJECT_CSS + html

    return html


# ======================================================================
# Ana Sınıf
# ======================================================================
class PdfConverter:
    """
    HTML fatura dosyalarını PDF'e dönüştürür ve birleştirir.

    Kullanım:
        converter = PdfConverter()
        converter.convert_directory("html_dir", "pdf_dir")
        converter.merge_pdfs("pdf_dir", "birlesik.pdf")
    """

    def __init__(self, backend: Optional[PdfBackend] = None) -> None:
        self.backend = backend or _detect_backend()
        self._progress_cb: Optional[Callable[[str], None]] = None
        logger.info(f"PDF backend: {self.backend.value}")

    def set_progress_callback(self, cb: Callable[[str], None]) -> None:
        self._progress_cb = cb

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def convert_file(self, html_path: str | Path, pdf_path: str | Path) -> bool:
        """Tek bir HTML dosyasını PDF'e dönüştür."""
        html_path, pdf_path = Path(html_path), Path(pdf_path)
        pdf_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            html = html_path.read_text(encoding="utf-8")
            html = _sanitize_html(html)

            if self.backend == PdfBackend.WEASYPRINT:
                self._convert_weasyprint(html, pdf_path, html_path)
            elif self.backend == PdfBackend.PLAYWRIGHT:
                self._convert_playwright(html, pdf_path)
            else:
                self._convert_selenium(html, pdf_path, html_path)

            self._emit(f"✅ {html_path.name} → {pdf_path.name}")
            return True

        except Exception as e:
            logger.error(f"Dönüştürme hatası ({html_path.name}): {e}")
            self._emit(f"❌ {html_path.name}: {e}")
            return False

    def convert_directory(
        self,
        input_dir: str | Path,
        output_dir: str | Path,
        merge: bool = True,
        merged_name: str = "Tum_Faturalar.pdf",
    ) -> list[str]:
        """Bir dizindeki tüm HTML'leri PDF'e dönüştür."""
        in_dir, out_dir = Path(input_dir), Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        html_files = sorted(in_dir.glob("*.html"), key=lambda p: _natural_sort_key(p.name))
        if not html_files:
            self._emit("İşlenecek HTML dosyası bulunamadı.")
            return []

        self._emit(f"📄 {len(html_files)} dosya dönüştürülecek...")

        pdf_files: list[str] = []
        for hf in html_files:
            pdf_path = out_dir / hf.with_suffix(".pdf").name
            if self.convert_file(hf, pdf_path):
                pdf_files.append(str(pdf_path))

        if merge and pdf_files:
            merged = out_dir / merged_name
            self.merge_pdfs(pdf_files, str(merged))

        self._emit(f"🏁 {len(pdf_files)}/{len(html_files)} dosya dönüştürüldü.")
        return pdf_files

    def merge_pdfs(self, pdf_paths: list[str], output_path: str) -> bool:
        """PDF dosyalarını birleştir."""
        try:
            from pypdf import PdfWriter
            writer = PdfWriter()
            count = 0
            for p in pdf_paths:
                pp = Path(p)
                if pp.exists() and pp.stat().st_size > 0:
                    writer.append(str(pp))
                    count += 1

            if count > 0:
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                writer.write(output_path)
                writer.close()
                self._emit(f"📎 {count} PDF birleştirildi → {Path(output_path).name}")
                return True
            return False

        except ImportError:
            logger.error("pypdf kurulu değil: pip install pypdf")
            return False
        except Exception as e:
            logger.error(f"Birleştirme hatası: {e}")
            return False

    # ------------------------------------------------------------------
    # Backend Implementasyonları
    # ------------------------------------------------------------------
    def _convert_weasyprint(self, html: str, pdf_path: Path, html_path: Path) -> None:
        import weasyprint
        doc = weasyprint.HTML(string=html, base_url=str(html_path.parent))
        doc.write_pdf(str(pdf_path))

    def _convert_playwright(self, html: str, pdf_path: Path) -> None:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_content(html, wait_until="networkidle")
            page.pdf(path=str(pdf_path), format="A4", margin={
                "top": "8mm", "bottom": "8mm", "left": "8mm", "right": "8mm"
            })
            browser.close()

    def _convert_selenium(self, html: str, pdf_path: Path, html_path: Path) -> None:
        from gib_otomasyon.scraper.browser import BrowserManager
        from selenium.webdriver.common.print_page_options import PrintOptions

        # Geçici dosyaya sanitize edilmiş HTML yaz
        temp_html = html_path.with_suffix(".tmp.html")
        temp_html.write_text(html, encoding="utf-8")

        try:
            with BrowserManager(headless=True) as bm:
                driver = bm.driver
                driver.get(f"file://{temp_html.resolve()}")

                opts = PrintOptions()
                opts.format = "A4"
                opts.scale = 1.0
                opts.shrink_to_fit = False
                opts.margin_top = 0
                opts.margin_bottom = 0
                opts.margin_left = 0
                opts.margin_right = 0
                opts.background = True

                b64 = driver.print_page(opts)
                pdf_path.write_bytes(base64.b64decode(b64))
        finally:
            temp_html.unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------
    def _emit(self, msg: str) -> None:
        logger.info(msg)
        if self._progress_cb:
            self._progress_cb(msg)


def _natural_sort_key(s: str) -> list:
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]
