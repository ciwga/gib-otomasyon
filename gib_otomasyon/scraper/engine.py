"""
GİB e-Arşiv Portal tarama motoru.

Çoklu VKN desteği, yapılandırılabilir seçiciler, güvenli tıklama,
sayfalama ve modal/iframe yönetimi.
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Callable, Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
    StaleElementReferenceException,
)

from gib_otomasyon.config import AppConfig

logger = logging.getLogger(__name__)


class ScraperEngine:
    """
    GİB e-Arşiv Portal tarama motoru.

    Sorumluluklar:
    - Manuel giriş bekleme
    - Tarih/sorgu doldurma
    - Sayfa sayfa gezme
    - Çoklu VKN filtreleme
    - Modal/iframe üzerinden HTML kaydetme
    - Ağ (Network) üzerinden onay durumu verilerini (dispatch API) yakalama
    - Sunucu isteklerinin bitmesini dinamik olarak (Network Interceptor) bekleme
    """

    def __init__(self, driver: WebDriver, config: AppConfig) -> None:
        """
        ScraperEngine sınıfını başlatır.

        Args:
            driver (WebDriver): Selenium web sürücüsü.
            config (AppConfig): Uygulama yapılandırma nesnesi.
        """
        self.driver = driver
        self.config = config
        self.sel = config.selectors
        self.timing = config.timing

        self._downloaded_files: list[str] = []
        self._progress_callback: Optional[Callable[[str], None]] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_progress_callback(self, cb: Callable[[str], None]) -> None:
        """GUI/CLI ilerleme bildirimi için callback ayarla."""
        self._progress_callback = cb

    @property
    def downloaded_files(self) -> list[str]:
        return list(self._downloaded_files)

    def navigate_to_portal(self) -> None:
        """Portal sayfasını aç."""
        self.driver.get(self.config.base_url)
        self._emit(f"Portal açıldı: {self.config.base_url}")

    def wait_for_login(self) -> None:
        """
        Kullanıcının manuel giriş yapıp sorgulama ekranına gelmesini bekler.
        CLI modunda input() kullanır. GUI modunda callback ile bildirir.
        """
        self._emit(
            "Lütfen GİB portalına giriş yapın.\n"
            "Sol menüden 'Belgelerim > Giden Faturalar' ekranını açın.\n"
            "Sorgula butonu göründüğünde devam edin."
        )

    def fill_dates_and_query(self) -> bool:
        """Tarih alanlarını doldur ve ağ isteklerini bekleyerek sorgulat. Başarı durumunu döndürür."""
        try:
            try:
                self.driver.minimize_window()
                self._emit("Tarayıcı arka plana (simge durumuna) alındı. Bilgisayarınızı kullanmaya devam edebilirsiniz.")
            except Exception as e:
                logger.debug(f"Tarayıcı simge durumuna küçültülemedi: {e}")

            # Tarih inputları
            date_inputs = self.driver.find_elements(By.CSS_SELECTOR, self.sel.date_inputs_css)
            if len(date_inputs) < 2:
                date_inputs = self.driver.find_elements(
                    By.XPATH, self.sel.date_inputs_xpath_fallback
                )

            if len(date_inputs) >= 2:
                self.driver.execute_script(
                    "arguments[0].value = arguments[1]",
                    date_inputs[0], self.config.start_date,
                )
                self.driver.execute_script(
                    "arguments[0].value = arguments[1]",
                    date_inputs[1], self.config.end_date,
                )
                self._emit(f"Tarihler girildi: {self.config.start_date} — {self.config.end_date}")
            else:
                self._emit("⚠ Tarih alanları bulunamadı, lütfen manuel girin.")

            interceptor_js = """
            window.__gib_dispatch_data = window.__gib_dispatch_data || [];
            window.__active_ajax_count = window.__active_ajax_count || 0;
            
            // Kodun mükerrer enjekte edilmesini engelle
            if (!window.__network_patched) {
                window.__network_patched = true;
                
                var originalXhrOpen = XMLHttpRequest.prototype.open;
                var originalXhrSend = XMLHttpRequest.prototype.send;
                
                XMLHttpRequest.prototype.open = function(method, url) {
                    this._url = url;
                    return originalXhrOpen.apply(this, arguments);
                };
                
                XMLHttpRequest.prototype.send = function() {
                    // İstek tetiklendiğinde sayacı artır
                    window.__active_ajax_count++;
                    
                    this.addEventListener('loadend', function() {
                        // İstek bittiğinde (başarılı/hatalı fark etmez) sayacı azalt
                        window.__active_ajax_count--;
                        
                        if (this._url && this._url.includes('dispatch')) {
                            try {
                                var resp = JSON.parse(this.responseText);
                                if (resp.data && Array.isArray(resp.data)) {
                                    window.__gib_dispatch_data = window.__gib_dispatch_data.concat(resp.data);
                                }
                            } catch(e) {}
                        }
                    });
                    return originalXhrSend.apply(this, arguments);
                };
            }
            """
            try:
                self.driver.execute_script(interceptor_js)
                logger.debug("Ağ (Network) dinleyicisi ve XHR Interceptor başarıyla eklendi.")
            except Exception as js_err:
                logger.debug(f"XHR Interceptor eklenemedi: {js_err}")

            # Sorgula butonu — sırayla dene
            query_btn = self._find_first_element(self.sel.query_btn_xpath)
            if query_btn:
                self._safe_click(query_btn)
                self._emit("Sorgula butonuna tıklandı, sunucudan yanıt bekleniyor...")
                
                time.sleep(0.5)
                
                try:
                    wait = WebDriverWait(self.driver, 60)
                    # window.__active_ajax_count'un 0 olması demek arka plandaki tüm veri yüklemelerinin bittiği anlamına gelir
                    wait.until(lambda d: d.execute_script("return window.__active_ajax_count === 0;"))
                    self._emit("Sunucu yanıtı alındı, tablo işleniyor...")
                except TimeoutException:
                    logger.warning("Sunucu yanıtı zaman aşımına uğradı (60sn).")
                    self._emit("Sunucu yanıtı çok uzun sürdü, zorunlu olarak tablo kontrolüne geçiliyor...")
                
                time.sleep(self.timing.page_load_wait)
                return True

            self._emit("❌ Sorgula butonu bulunamadı.")
            return False

        except Exception as e:
            logger.error(f"Sorgulama hatası: {e}")
            self._emit(f"❌ Sorgulama hatası: {e}")
            return False

    def process_all_pages(self) -> list[str]:
        """
        Tüm sayfaları gez, hedef VKN'lere ait faturaları indir.
        VKN listesi boşsa tarih aralığındaki TÜM faturaları indirir.
        İndirilen dosya yollarını döndürür.
        """
        self._downloaded_files.clear()
        output_dir = Path(self.config.directories.output_html)
        output_dir.mkdir(parents=True, exist_ok=True)

        targets = self.config.target_vkns
        # Boş string elemanlarını temizle
        targets = [t.strip() for t in targets if t.strip()]
        self.config.target_vkns = targets

        if targets:
            self._emit(f"🔍 Filtre: {len(targets)} VKN → {', '.join(targets)}")
        else:
            self._emit("🔍 VKN filtresi YOK — tarih aralığındaki TÜM faturalar indirilecek.")

        page = 1
        while True:
            self._emit(f"📄 Sayfa {page} işleniyor...")
            self._process_page(output_dir)

            if self._has_next_page():
                if self._go_next_page():
                    page += 1
                    
                    time.sleep(0.5)
                    try:
                        wait = WebDriverWait(self.driver, 30)
                        wait.until(lambda d: d.execute_script("return window.__active_ajax_count === 0;"))
                    except TimeoutException:
                        pass
                    
                    time.sleep(self.timing.page_load_wait)
                else:
                    break
            else:
                break

        # İşlem bitiminde yakalanan JSON dispatch verilerini dışarı aktar
        try:
            dispatch_data = self.driver.execute_script("return window.__gib_dispatch_data;")
            if dispatch_data:
                status_file = output_dir / "status_data.json"
                
                # Önceden kayıtlı veri varsa mevcut olanla birleştir (veri kaybını önle)
                if status_file.exists():
                    try:
                        existing_data = json.loads(status_file.read_text(encoding="utf-8"))
                        dispatch_data.extend(existing_data)
                    except Exception as read_err:
                        logger.error(f"Eski durum verisi okunamadı: {read_err}")
                
                # ETTN numarasına göre tekilleştir (Mükerrerleri sil)
                unique_data: dict[str, dict] = {}
                for d in dispatch_data:
                    ettn = d.get("ettn")
                    if ettn:
                        unique_data[ettn] = d
                        
                final_data = list(unique_data.values())
                status_file.write_text(json.dumps(final_data, ensure_ascii=False, indent=4), encoding="utf-8")
                self._emit(f"✅ Fatura durum verileri kaydedildi: {len(final_data)} kayıt (İptal/Silinmiş kontrolü için kullanılacak)")
        except Exception as api_err:
            logger.error(f"Dispatch verisi kaydedilemedi: {api_err}")

        self._emit(f"✅ Tamamlandı! {len(self._downloaded_files)} fatura indirildi.")
        return self._downloaded_files

    # ------------------------------------------------------------------
    # Sayfa İşleme
    # ------------------------------------------------------------------
    def _process_page(self, output_dir: Path) -> None:
        """Mevcut sayfadaki satırları tara ve hedef faturaları indir."""
        rows = self.driver.find_elements(By.XPATH, self.sel.table_rows_xpath)
        if not rows:
            self._emit("Bu sayfada satır bulunamadı.")
            return

        self._emit(f"Sayfada {len(rows)} satır bulundu.")
        targets = self.config.target_vkns

        for i in range(len(rows)):
            # Stale element koruması
            current_rows = self.driver.find_elements(By.XPATH, self.sel.table_rows_xpath)
            if i >= len(current_rows):
                break

            row = current_rows[i]
            row_text = row.text.upper()

            # VKN filtresi — boşsa tüm faturaları al
            if targets and not any(t.upper() in row_text for t in targets):
                continue

            self._emit(f"🎯 Hedef fatura: {row.text[:50]}...")
            self._download_invoice(row, i, output_dir)

    def _download_invoice(self, row: WebElement, index: int, output_dir: Path) -> None:
        """Tek bir faturayı seç, modal aç, HTML kaydet, modal kapat."""
        try:
            # 1) Checkbox işaretle
            cb = row.find_element(By.CSS_SELECTOR, self.sel.checkbox_css)
            if not cb.is_selected():
                self._safe_click(cb)
                time.sleep(self.timing.after_click_wait)

            # 2) Görüntüle
            view_btn = self.driver.find_element(By.XPATH, self.sel.view_btn_xpath)
            self._safe_click(view_btn)

            # 3) Modal → HTML kaydet
            filename = f"fatura_{int(time.time())}_{index}.html"
            filepath = output_dir / filename
            self._handle_modal(filepath)

            # 4) Checkbox temizle
            self._uncheck_after_modal(index)

        except Exception as e:
            logger.error(f"Fatura indirme hatası (satır {index}): {e}")
            self._emit(f"⚠ Satır {index} hata: {e}")

    def _handle_modal(self, filepath: Path) -> None:
        """Modal/iframe içeriğini HTML olarak kaydet."""
        wait = WebDriverWait(self.driver, self.timing.modal_timeout)
        try:
            wait.until(EC.visibility_of_element_located((By.CLASS_NAME, self.sel.popup_class)))
            iframe = wait.until(EC.presence_of_element_located((By.CLASS_NAME, self.sel.iframe_class)))

            self.driver.switch_to.frame(iframe)
            time.sleep(self.timing.iframe_render_wait)

            html = self.driver.page_source
            filepath.write_text(html, encoding="utf-8")
            self._downloaded_files.append(str(filepath))
            self._emit(f"💾 Kaydedildi: {filepath.name}")

            self.driver.switch_to.default_content()
            self._close_modal(wait)

        except Exception as e:
            logger.error(f"Modal hatası: {e}")
            self.driver.switch_to.default_content()
            self._close_modal_force()

    def _close_modal(self, wait: WebDriverWait) -> None:
        """Normal modal kapatma."""
        try:
            btn = self.driver.find_element(By.CLASS_NAME, self.sel.close_btn_class)
            self._safe_click(btn)
            wait.until(EC.invisibility_of_element_located((By.CLASS_NAME, self.sel.popup_class)))
            time.sleep(self.timing.overlay_fade_wait)
        except Exception:
            self._close_modal_force()

    def _close_modal_force(self) -> None:
        """Zorla modal kapatma (JS ile)."""
        try:
            btn = self.driver.find_element(By.CLASS_NAME, self.sel.close_btn_class)
            self.driver.execute_script("arguments[0].click();", btn)
            time.sleep(self.timing.overlay_fade_wait)
        except Exception:
            pass

    def _uncheck_after_modal(self, index: int) -> None:
        """Modal kapandıktan sonra checkbox temizle."""
        try:
            rows = self.driver.find_elements(By.XPATH, self.sel.table_rows_xpath)
            if index < len(rows):
                cb = rows[index].find_element(By.CSS_SELECTOR, self.sel.checkbox_css)
                if cb.is_selected():
                    self._safe_click(cb)
                    time.sleep(self.timing.after_click_wait)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Sayfalama
    # ------------------------------------------------------------------
    def _has_next_page(self) -> bool:
        try:
            div = self.driver.find_element(By.CLASS_NAME, self.sel.paging_div_class)
            match = re.search(r"(\d+)\s*/\s*(\d+)", div.text)
            if match:
                curr, total = int(match.group(1)), int(match.group(2))
                self._emit(f"Sayfa: {curr}/{total}")
                return curr < total
        except Exception:
            pass
        return False

    def _go_next_page(self) -> bool:
        try:
            btn = self.driver.find_element(By.CSS_SELECTOR, self.sel.next_page_css)
            cls = btn.get_attribute("class") or ""
            if "disabled" in cls:
                return False
            self._safe_click(btn)
            return True
        except Exception as e:
            logger.error(f"Sonraki sayfa hatası: {e}")
            return False

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------
    def _safe_click(self, el: WebElement) -> None:
        """
        Tıklama — Focus çalınmasını (ekran esaretini) önlemek için SADECE JavaScript kullanılır.
        
        Açıklama:
        Geleneksel 'el.click()' metodu işletim sistemine native sinyal gönderdiği için
        tarayıcıyı zorla öne çıkarır ve ekranı kaydırır. 'execute_script' ile yapılan DOM
        tıklamaları ise tarayıcı simge durumundayken (minimized) bile %100 sessizce çalışır.
        """
        try:
            self.driver.execute_script("arguments[0].click();", el)
        except Exception as e:
            logger.error(f"JS Tıklama hatası (Göz ardı edildi, DOM tabanlı hata): {e}")
            try:
                el.click()
            except Exception:
                pass

    def _find_first_element(self, xpaths: list[str]) -> Optional[WebElement]:
        """Verilen XPath listesinden ilk bulunanı döndür."""
        for xpath in xpaths:
            try:
                return self.driver.find_element(By.XPATH, xpath)
            except NoSuchElementException:
                continue
        return None

    def _emit(self, msg: str) -> None:
        """İlerleme mesajı yayınla."""
        logger.info(msg)
        if self._progress_callback:
            self._progress_callback(msg)