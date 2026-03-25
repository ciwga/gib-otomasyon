"""
Konfigürasyon yönetimi.

YAML tabanlı ayarlar: CSS/XPath seçicileri, dizinler, zaman aşımları vb.
Seçiciler değiştiğinde kod yerine sadece config.yaml düzenlenir.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"


@dataclass
class SelectorsConfig:
    """GİB portalı HTML seçicileri — bakım kolaylığı için harici."""
    # Tarih inputları
    date_inputs_css: str = "input.ui-inputfield"
    date_inputs_xpath_fallback: str = "//input[contains(@id,'date') or contains(@class,'date')]"

    # Sorgula butonu
    query_btn_xpath: list[str] = field(default_factory=lambda: [
        "//input[@value='Sorgula']",
        "//button[contains(.,'Sorgula')]",
        "//span[contains(.,'Sorgula')]/parent::button",
    ])

    # Tablo satırları
    table_rows_xpath: str = "//tr[@rowid]"

    # Checkbox
    checkbox_css: str = "td.csc-table-select input[type='checkbox']"

    # Görüntüle butonu
    view_btn_xpath: str = "//input[@value='Görüntüle']"

    # Modal / Popup
    popup_class: str = "cs-popup-window"
    iframe_class: str = "csc-iframe"
    close_btn_class: str = "cs-popup-close-btn"

    # Sayfalama
    paging_text_class: str = "csc-table-paging-text"
    paging_div_class: str = "csc-tale-paging-div"
    next_page_css: str = "span.csc-table-seek-next"


@dataclass
class DirectoryConfig:
    """Dizin ayarları."""
    output_html: str = "cikti/html_faturalar"
    output_pdf: str = "cikti/pdf_faturalar"
    output_reports: str = "cikti/raporlar"


@dataclass
class TimingConfig:
    """Zamanlama ayarları (saniye)."""
    page_load_wait: float = 5.0
    modal_timeout: float = 15.0
    iframe_render_wait: float = 2.0
    after_click_wait: float = 0.5
    overlay_fade_wait: float = 1.0


@dataclass
class AppConfig:
    """Ana uygulama konfigürasyonu."""
    # Portal
    base_url: str = "https://earsivportal.efatura.gov.tr/intragiris.html"

    # Filtreler
    start_date: str = ""
    end_date: str = ""
    target_vkns: list[str] = field(default_factory=list)

    # Alt konfigürasyonlar
    selectors: SelectorsConfig = field(default_factory=SelectorsConfig)
    directories: DirectoryConfig = field(default_factory=DirectoryConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)

    # PDF dönüştürme
    pdf_merge: bool = True
    pdf_merged_name: str = "Tum_Faturalar.pdf"

    # Tarayıcı
    headless_pdf: bool = True
    browser_maximized: bool = True

    @classmethod
    def from_yaml(cls, path: str | Path | None = None) -> "AppConfig":
        """YAML dosyasından config yükle."""
        config_path = Path(path) if path else DEFAULT_CONFIG_PATH
        if not config_path.exists():
            logger.info(f"Config dosyası bulunamadı ({config_path}), varsayılan ayarlar kullanılıyor.")
            return cls()

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception as e:
            logger.warning(f"Config okunamadı: {e}, varsayılanlar kullanılıyor.")
            return cls()

        return cls._from_dict(data)

    @classmethod
    def _from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        """Dict'ten config oluştur."""
        cfg = cls()

        # Düz alanlar
        for key in ("base_url", "start_date", "end_date", "pdf_merge",
                     "pdf_merged_name", "headless_pdf", "browser_maximized"):
            if key in data:
                setattr(cfg, key, data[key])

        # target_vkns — tekil string de kabul et
        if "target_vkns" in data:
            v = data["target_vkns"]
            cfg.target_vkns = v if isinstance(v, list) else [str(v)]

        # Selectors
        if "selectors" in data:
            sel = data["selectors"]
            for k, v in sel.items():
                if hasattr(cfg.selectors, k):
                    setattr(cfg.selectors, k, v)

        # Directories
        if "directories" in data:
            d = data["directories"]
            for k, v in d.items():
                if hasattr(cfg.directories, k):
                    setattr(cfg.directories, k, v)

        # Timing
        if "timing" in data:
            t = data["timing"]
            for k, v in t.items():
                if hasattr(cfg.timing, k):
                    setattr(cfg.timing, k, v)

        return cfg

    def to_yaml(self, path: str | Path) -> None:
        """Config'i YAML'a kaydet."""
        from dataclasses import asdict
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(asdict(self), f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    def ensure_directories(self) -> None:
        """Çıktı dizinlerini oluştur."""
        for d in (self.directories.output_html,
                  self.directories.output_pdf,
                  self.directories.output_reports):
            Path(d).mkdir(parents=True, exist_ok=True)
