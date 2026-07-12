"""
Tarayıcı yönetimi.

Chrome/Chromium WebDriver yaşam döngüsünü yönetir.
Platform algılama, tarayıcı bulma (Chrome veya Edge fallback) ve güvenli kapatma.
Global hafıza (cache) sayesinde sonraki işlemlerde gereksiz hataları engeller.
"""

from __future__ import annotations

import os
import sys
import subprocess

try:
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r", encoding="utf-8")
except Exception:
    pass

if sys.platform == "win32":
    _original_popen = subprocess.Popen
    def _safe_popen(*args: Any, **kwargs: Any) -> subprocess.Popen:
        kwargs['creationflags'] = kwargs.get('creationflags', 0) | 0x08000000
        if kwargs.get('stdin') is None:
            kwargs['stdin'] = subprocess.DEVNULL
        if kwargs.get('stdout') is None:
            kwargs['stdout'] = subprocess.DEVNULL
        if kwargs.get('stderr') is None:
            kwargs['stderr'] = subprocess.DEVNULL
        return _original_popen(*args, **kwargs)
    subprocess.Popen = _safe_popen  # type: ignore
# ==============================================================================

import logging
import platform
import shutil
from typing import Optional, Any

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.common.exceptions import WebDriverException

logger = logging.getLogger(__name__)

os.environ['SE_AVOID_STATS'] = 'true'

class BrowserManager:
    """
    Chrome/Edge WebDriver yaşam döngüsü yöneticisi.
    
    Sistemde Chrome yoksa bekleme yapmadan otomatik olarak Microsoft Edge'e geçiş yapar.
    Başarılı olan tarayıcıyı global hafızada tutarak uygulamayı hızlandırır.
    Harici webdriver_manager bağımlılığından tamamen arındırılmıştır.
    """
    
    _preferred_browser: Optional[str] = None

    def __init__(
        self,
        headless: bool = False,
        maximized: bool = True,
        window_size: str = "1024,1280",
    ) -> None:
        """
        BrowserManager sınıfını yapılandırır ve başlatır.
        """
        self.headless: bool = headless
        self.maximized: bool = maximized
        self.window_size: str = window_size
        self._driver: Optional[WebDriver] = None

    @property
    def driver(self) -> WebDriver:
        if self._driver is None:
            raise RuntimeError("Tarayıcı henüz başlatılmadı. start() çağırın.")
        return self._driver

    @property
    def is_alive(self) -> bool:
        if self._driver is None:
            return False
        try:
            _ = self._driver.title
            return True
        except Exception:
            return False

    @staticmethod
    def _is_chrome_installed() -> bool:
        """Sistemde Google Chrome'un fiziksel olarak var olup olmadığını denetler (Short-Circuit)."""
        system: str = platform.system()
        if system == "Windows":
            paths: list[str] = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe")
            ]
            return any(os.path.exists(p) for p in paths)
        elif system == "Linux":
            cmds: list[str] = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]
            return any(shutil.which(cmd) is not None for cmd in cmds)
        elif system == "Darwin":
            return os.path.exists("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        return False

    def start(self) -> WebDriver:
        """Tarayıcıyı zeki geçiş algoritması ile başlatır."""
        if BrowserManager._preferred_browser == "edge":
            try:
                return self._start_edge()
            except Exception as edge_err:
                logger.warning(f"Edge başlatılamadı, Chrome deneniyor... Sebep: {edge_err}")
                return self._start_chrome()
        
        else:
            if not self._is_chrome_installed():
                logger.warning("🚫 Sistemde Google Chrome bulunamadı. Boşuna sürücü indirmeden anında Edge'e geçiliyor...")
                try:
                    return self._start_edge()
                except Exception as fatal_e:
                    raise RuntimeError("Sisteminizde ne Google Chrome ne de Microsoft Edge bulunabildi!") from fatal_e

            try:
                return self._start_chrome()
            except Exception as chrome_err:
                logger.warning(f"Chrome başlatılamadı, Edge tarayıcısına geçiliyor... Sebep: {chrome_err}")
                try:
                    return self._start_edge()
                except Exception as fatal_e:
                    raise RuntimeError("Sisteminizde ne Google Chrome ne de Microsoft Edge bulunabildi!") from fatal_e

    def _start_chrome(self) -> WebDriver:
        logger.info("🔍 Google Chrome başlatılıyor, ayarlar yükleniyor...")
        opts: ChromeOptions = self._build_chrome_options()
        service: ChromeService = ChromeService(log_output=subprocess.DEVNULL)
        self._driver = webdriver.Chrome(service=service, options=opts)
        
        BrowserManager._preferred_browser = "chrome"
        logger.info("✅ Google Chrome başarıyla başlatıldı.")
        return self._driver

    def _start_edge(self) -> WebDriver:
        logger.info("🔍 Microsoft Edge başlatılıyor, ayarlar yükleniyor...")
        opts: EdgeOptions = self._build_edge_options()
        service: EdgeService = EdgeService(log_output=subprocess.DEVNULL)
        self._driver = webdriver.Edge(service=service, options=opts)
        
        BrowserManager._preferred_browser = "edge"
        logger.info("✅ Microsoft Edge başarıyla başlatıldı.")
        return self._driver

    def stop(self) -> None:
        """Tarayıcıyı güvenli kapatır ve süreçleri öldürür."""
        if self._driver:
            try:
                self._driver.quit()
                logger.info("Tarayıcı kapatıldı.")
            except Exception as e:
                logger.warning(f"Tarayıcı kapatma uyarısı: {e}")
            finally:
                self._driver = None

    def __enter__(self) -> BrowserManager:
        self.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.stop()

    def _build_chrome_options(self) -> ChromeOptions:
        opts = ChromeOptions()
        opts.add_argument("--disable-extensions")
        opts.add_argument("--disable-popup-blocking")
        opts.add_argument("--ignore-certificate-errors")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-notifications")
        opts.add_argument("--no-first-run")
        opts.add_argument("--disable-blink-features=AutomationControlled")

        if self.headless:
            opts.add_argument("--headless=new")
            opts.add_argument(f"--window-size={self.window_size}")
            opts.add_argument("--disable-gpu")
        elif self.maximized:
            opts.add_argument("--start-maximized")

        return opts

    def _build_edge_options(self) -> EdgeOptions:
        opts = EdgeOptions()
        opts.add_argument("--disable-extensions")
        opts.add_argument("--disable-popup-blocking")
        opts.add_argument("--ignore-certificate-errors")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-notifications")
        
        if self.headless:
            opts.add_argument("--headless=new")
            opts.add_argument(f"--window-size={self.window_size}")
            opts.add_argument("--disable-gpu")
        elif self.maximized:
            opts.add_argument("--start-maximized")

        return opts