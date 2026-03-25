"""
Tarayıcı yönetimi.

Chrome/Chromium WebDriver yaşam döngüsünü yönetir.
Platform algılama, driver bulma ve güvenli kapatma.
"""

from __future__ import annotations

import logging
import platform
import shutil
from typing import Optional

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.common.exceptions import WebDriverException

logger = logging.getLogger(__name__)

# Opsiyonel webdriver_manager
try:
    from webdriver_manager.chrome import ChromeDriverManager
except ImportError:
    ChromeDriverManager = None  # type: ignore


class BrowserManager:
    """Chrome WebDriver yaşam döngüsü yöneticisi."""

    def __init__(
        self,
        headless: bool = False,
        maximized: bool = True,
        window_size: str = "1024,1280",
    ) -> None:
        self.headless = headless
        self.maximized = maximized
        self.window_size = window_size
        self._driver: Optional[WebDriver] = None

    @property
    def driver(self) -> WebDriver:
        """Aktif driver referansı. Başlatılmamışsa hata verir."""
        if self._driver is None:
            raise RuntimeError("Tarayıcı henüz başlatılmadı. start() çağırın.")
        return self._driver

    @property
    def is_alive(self) -> bool:
        """Driver hâlâ aktif mi?"""
        if self._driver is None:
            return False
        try:
            _ = self._driver.title
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Yaşam Döngüsü
    # ------------------------------------------------------------------
    def start(self) -> WebDriver:
        """Tarayıcıyı başlat ve driver döndür."""
        options = self._build_options()
        service = self._resolve_service()
        try:
            self._driver = webdriver.Chrome(service=service, options=options)
            logger.info("Chrome başlatıldı.")
        except WebDriverException as e:
            logger.critical(f"Chrome başlatılamadı: {e}")
            raise
        return self._driver

    def stop(self) -> None:
        """Tarayıcıyı güvenli şekilde kapat."""
        if self._driver:
            try:
                self._driver.quit()
                logger.info("Tarayıcı kapatıldı.")
            except Exception as e:
                logger.warning(f"Tarayıcı kapatma uyarısı: {e}")
            finally:
                self._driver = None

    def __enter__(self) -> "BrowserManager":
        self.start()
        return self

    def __exit__(self, *args) -> None:
        self.stop()

    # ------------------------------------------------------------------
    # İç metotlar
    # ------------------------------------------------------------------
    def _build_options(self) -> ChromeOptions:
        opts = ChromeOptions()

        # Temel
        opts.add_argument("--disable-extensions")
        opts.add_argument("--disable-popup-blocking")
        opts.add_argument("--ignore-certificate-errors")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")

        if self.headless:
            opts.add_argument("--headless=new")
            opts.add_argument(f"--window-size={self.window_size}")
            opts.add_argument("--disable-gpu")
        elif self.maximized:
            opts.add_argument("--start-maximized")

        return opts

    def _resolve_service(self) -> ChromeService:
        system = platform.system()
        logger.info(f"Platform: {system}")

        # 1) Sistem PATH'inde chromedriver ara
        driver_path = shutil.which("chromedriver")
        if driver_path:
            logger.info(f"chromedriver bulundu: {driver_path}")
            return ChromeService(executable_path=driver_path)

        # 2) webdriver_manager fallback
        if ChromeDriverManager:
            logger.info("webdriver_manager ile otomatik indiriliyor...")
            return ChromeService(ChromeDriverManager().install())

        # 3) Hiçbiri bulunamadı
        if system == "Linux":
            raise RuntimeError(
                "chromedriver bulunamadı.\n"
                "Kur: sudo apt-get install chromium-driver\n"
                "Veya: pip install webdriver-manager"
            )
        raise RuntimeError(
            "chromedriver bulunamadı.\n"
            "Kur: pip install webdriver-manager"
        )
