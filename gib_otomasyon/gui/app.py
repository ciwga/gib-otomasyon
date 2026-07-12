"""
GİB e-Arşiv Otomasyon — PyQt6 GUI Arayüzü.

Özellikler:
- Fatura indirme (scrape) — tarih takvim seçici + VKN giriş
- VKN boş bırakılırsa TÜM faturalar indirilir
- HTML → PDF dönüştürme
- Ayrıştırma ve analiz
- Excel / CSV / JSON rapor oluşturma
- İlerleme çubuğu ve log paneli
- Dosya/dizin seçiciler
"""

from __future__ import annotations

import calendar
import logging
import os
import sys
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Optional, Callable, Any, List

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QLineEdit, QPushButton, QCheckBox,
    QTabWidget, QProgressBar, QTextEdit, QDialog, QFileDialog, QGroupBox
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QObject, qInstallMessageHandler, QtMsgType
)
from PyQt6.QtGui import QIcon, QTextCursor

from gib_otomasyon.config import AppConfig

# Modül seviyesinde loglayıcı kurulumu yapılarak logların konsol ve UI arasına dağıtımı sağlanır.
logger = logging.getLogger(__name__)


def qt_message_handler(mode: QtMsgType, context: Any, message: str) -> None:
    """
    İşletim sistemi seviyesindeki gereksiz Qt uyarılarını filtreler.
    
    Özellikle Linux (Wayland) ortamındaki zararsız DBus portal uyarılarını gizler.
    Bunun dışındaki anlamlı Qt mesajlarını ise standart loglama sistemine yönlendirir.
    
    Args:
        mode (QtMsgType): Gelen mesajın ciddiyet seviyesi.
        context (Any): Hatanın kaynağı (dosya, satır vb. - loglamada opsiyonel).
        message (str): Qt motorundan gelen ham mesaj metni.
    """
    if "org.freedesktop.portal.Error.Failed" in message or "qt.qpa.services" in message:
        return

    if mode == QtMsgType.QtWarningMsg:
        logger.debug(f"Qt Uyarısı: {message}")
    elif mode == QtMsgType.QtCriticalMsg:
        logger.error(f"Qt Kritik: {message}")
    elif mode == QtMsgType.QtFatalMsg:
        logger.critical(f"Qt Ölümcül: {message}")


def get_resource_path(relative_path: str) -> Path:
    """
    PyInstaller ile derlenmiş EXE dosyalarındaki geçici dizin yolunu veya
    normal geliştirme ortamındaki dosya yolunu güvenli bir şekilde çözer.
    
    Args:
        relative_path (str): Varlığın (asset) göreceli yolu.
        
    Returns:
        Path: Dosyanın işletim sistemindeki mutlak yolu.
    """
    try:
        base_path: str = sys._MEIPASS  # type: ignore
    except AttributeError:
        base_path = os.path.abspath(".")

    return Path(base_path) / relative_path


def setup_windows_dpi_and_appid() -> None:
    """
    Windows görev çubuğunda (taskbar) Python logosu çıkmasını engeller.
    PyQt6 yüksek çözünürlüklü (High-DPI) ekranları otomatik algılar;
    ancak AppID ataması Windows görev çubuğu pencerelerinin gruplanması için gereklidir.
    """
    if sys.platform.startswith("win"):
        try:
            import ctypes
            myappid: str = 'gib.otomasyon.gui.1.1'
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception as e:
            logger.debug(f"Windows AppID ayarları uygulanamadı: {e}")


# ======================================================================
# Modern ve Kusursuz Hizalı Dialog (Uyarı/Mesaj) Sınıfları
# ======================================================================
class AlignedMessageBox(QDialog):
    """Metinlerin kusursuz sola hizalandığı özel, modern mesaj kutusu."""
    
    def __init__(self, parent: QWidget, title: str, message: str, is_error: bool = False) -> None:
        """
        Mesaj kutusunu başlatır ve hizalamaları kilitler.
        
        Args:
            parent (QWidget): Pencerenin üst bileşeni.
            title (str): Dialog penceresinin başlığı.
            message (str): Gösterilecek çok satırlı veya tek satırlı metin.
            is_error (bool): Hata durumunda metin rengini kırmızıya çevirir.
        """
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)
        
        self.setStyleSheet("QDialog { background-color: #E2E8F0; }")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        
        fg_col = "#C0392B" if is_error else "#1E293B"
        
        lbl = QLabel(message)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {fg_col}; font-family: 'Segoe UI'; font-size: 10pt;")
        layout.addWidget(lbl)
        
        layout.addSpacing(15)
        
        btn = QPushButton("Tamam")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("background-color: #2C3E50; color: #94A3B8; padding: 10px 20px; border-radius: 4px;")
        btn.clicked.connect(self._close_dialog)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        self.exec()

    def _close_dialog(self) -> None:
        """Dialog penceresini güvenli bir şekilde kapatır."""
        self.accept()


class AlignedConfirmBox(QDialog):
    """Metinlerin kusursuz sola hizalandığı özel, modern onay kutusu (Yes/No)."""
    
    def __init__(self, parent: QWidget, title: str, message: str) -> None:
        """
        Onay kutusunu başlatır ve sonucu takip eder.
        
        Args:
            parent (QWidget): Pencerenin üst bileşeni.
            title (str): Dialog penceresinin başlığı.
            message (str): Gösterilecek soru/onay metni.
        """
        super().__init__(parent)
        self.result: bool = False
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)
        
        self.setStyleSheet("QDialog { background-color: #E2E8F0; }")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        
        lbl = QLabel(message)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #1E293B; font-family: 'Segoe UI'; font-size: 10pt;")
        layout.addWidget(lbl)
        
        layout.addSpacing(15)
        
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        btn_yes = QPushButton("Evet")
        btn_yes.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_yes.setStyleSheet("background-color: #2C3E50; color: #94A3B8; padding: 8px 15px; border-radius: 4px;")
        btn_yes.clicked.connect(self._yes)
        btn_layout.addWidget(btn_yes)
        
        btn_no = QPushButton("Hayır")
        btn_no.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_no.setStyleSheet("background-color: #CBD5E0; color: #1E293B; padding: 8px 15px; border-radius: 4px;")
        btn_no.clicked.connect(self._no)
        btn_layout.addWidget(btn_no)
        
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        
        self.exec()
        
    def _yes(self) -> None:
        """Kullanıcı onay verdiğinde sonucu True yapar ve kapatır."""
        self.result = True
        self.accept()
        
    def _no(self) -> None:
        """Kullanıcı reddettiğinde sonucu False yapar ve kapatır."""
        self.result = False
        self.reject()


# ======================================================================
# Takvim Popup Widget
# ======================================================================
_TR_MONTHS = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]
_TR_DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


class CalendarPopup(QDialog):
    """Açılır takvim penceresi — tarih seçimi için."""

    def __init__(
        self,
        parent: QWidget,
        target_var: QLineEdit,
        date_format: str = "%d/%m/%Y",
    ) -> None:
        """
        Takvim açılır penceresini (popup) kurumsal temaya uygun olarak başlatır.

        Args:
            parent (QWidget): Pencerenin üst (bağlı olduğu) bileşeni.
            target_var (QLineEdit): Seçilen tarihin yazılacağı QLineEdit değişkeni.
            date_format (str, optional): Çıktılanacak tarih biçimi. Varsayılan "%d/%m/%Y".
        """
        super().__init__(parent)
        self.target_var: QLineEdit = target_var
        self.date_format: str = date_format
        self.selected_date: Optional[date] = None

        self.setWindowTitle("Tarih Seç")
        self.setFixedSize(350, 360)
        self.setModal(True)
        self.setStyleSheet("QDialog { background-color: #E2E8F0; }")

        try:
            dt = datetime.strptime(target_var.text().strip(), date_format)
            self._year: int = dt.year
            self._month: int = dt.month
        except (ValueError, AttributeError):
            today = date.today()
            self._year = today.year
            self._month = today.month

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 15, 10, 15)
        self._build()
        self._render_days()
        self._center_on_parent(parent)
        
        self.exec()

    def _close_dialog(self) -> None:
        """Güvenli kapatıcı."""
        self.accept()

    def _center_on_parent(self, parent: QWidget) -> None:
        """
        Açılan takvim penceresini ana ekranın ortasına yakın konumlandırır.
        """
        if parent:
            pg = parent.geometry()
            x = pg.x() + 60
            y = pg.y() + 60
            self.move(x, y)

    def _build(self) -> None:
        """Takvimin üst gezinti, gün adları başlıkları ve alt buton bileşenlerini inşa eder."""
        nav_layout = QHBoxLayout()
        
        btn_prev_y = QPushButton("◀◀")
        btn_prev_y.setFixedSize(38, 38)
        btn_prev_y.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; padding: 0px;")
        btn_prev_y.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_prev_y.clicked.connect(self._prev_year)
        
        btn_prev_m = QPushButton("◀")
        btn_prev_m.setFixedSize(38, 38)
        btn_prev_m.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; padding: 0px;")
        btn_prev_m.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_prev_m.clicked.connect(self._prev_month)
        
        self._lbl_header = QLabel("")
        self._lbl_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_header.setStyleSheet("font-weight: bold; font-size: 11pt; color: #1E293B;")
        
        btn_next_m = QPushButton("▶")
        btn_next_m.setFixedSize(38, 38)
        btn_next_m.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; padding: 0px;")
        btn_next_m.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_next_m.clicked.connect(self._next_month)
        
        btn_next_y = QPushButton("▶▶")
        btn_next_y.setFixedSize(38, 38)
        btn_next_y.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; padding: 0px;")
        btn_next_y.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_next_y.clicked.connect(self._next_year)
        
        nav_layout.addWidget(btn_prev_y)
        nav_layout.addWidget(btn_prev_m)
        nav_layout.addWidget(self._lbl_header, 1)
        nav_layout.addWidget(btn_next_m)
        nav_layout.addWidget(btn_next_y)
        self.main_layout.addLayout(nav_layout)
        
        header_layout = QGridLayout()
        header_layout.setSpacing(2)
        for i, d in enumerate(_TR_DAYS):
            lbl = QLabel(d)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            color = "#C0392B" if i >= 5 else "#2D3748"
            lbl.setStyleSheet(f"font-weight: bold; font-size: 9pt; color: {color};")
            header_layout.addWidget(lbl, 0, i)
        self.main_layout.addLayout(header_layout)
        
        self._day_frame = QWidget()
        self._day_layout = QGridLayout(self._day_frame)
        self._day_layout.setSpacing(4)
        self._day_layout.setContentsMargins(0, 5, 0, 5)
        self.main_layout.addWidget(self._day_frame, 1)
        
        bottom_layout = QHBoxLayout()
        btn_today = QPushButton("Bugün")
        btn_today.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; padding: 6px 10px;")
        btn_today.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_today.clicked.connect(self._select_today)
        
        btn_clear = QPushButton("Temizle")
        btn_clear.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; padding: 6px 10px;")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.clicked.connect(self._clear)
        
        btn_close = QPushButton("Kapat")
        btn_close.setStyleSheet("background-color: #2C3E50; color: #94A3B8; border-radius: 4px; padding: 6px 10px;")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.clicked.connect(self._close_dialog)
        
        bottom_layout.addWidget(btn_today)
        bottom_layout.addWidget(btn_clear)
        bottom_layout.addStretch()
        bottom_layout.addWidget(btn_close)
        self.main_layout.addLayout(bottom_layout)

    def _render_days(self) -> None:
        """Seçili olan ay ve yıla göre takvim gün butonlarını modern ve mat renklerle çizer."""
        self._lbl_header.setText(f"{_TR_MONTHS[self._month - 1]} {self._year}")

        while self._day_layout.count():
            child = self._day_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        cal = calendar.monthcalendar(self._year, self._month)
        today = date.today()

        for r, week in enumerate(cal):
            for c, day in enumerate(week):
                if day == 0:
                    lbl = QLabel("")
                    self._day_layout.addWidget(lbl, r, c)
                else:
                    is_today = (day == today.day and self._month == today.month and self._year == today.year)
                    btn = QPushButton(str(day))
                    btn.setFixedSize(38, 38)
                    btn.setCursor(Qt.CursorShape.PointingHandCursor)
                    
                    if is_today:
                        btn.setStyleSheet("background-color: #2C3E50; color: #94A3B8; border-radius: 4px; font-size: 10pt; padding: 0px;")
                    else:
                        btn.setStyleSheet("background-color: #CBD5E0; color: #1E293B; border-radius: 4px; font-size: 10pt; padding: 0px;")
                    
                    btn.clicked.connect(lambda checked, d=day: self._select_day(d))
                    self._day_layout.addWidget(btn, r, c)

    def _select_day(self, day: int) -> None:
        """Belirli bir gün tıklandığında tarihi atar ve pencereyi imha eder."""
        self.selected_date = date(self._year, self._month, day)
        self.target_var.setText(self.selected_date.strftime(self.date_format))
        self._close_dialog()

    def _select_today(self) -> None:
        """Doğrudan bugünün tarihini seçer ve atar."""
        t = date.today()
        self.selected_date = t
        self.target_var.setText(t.strftime(self.date_format))
        self._close_dialog()

    def _clear(self) -> None:
        """Tarih alanını boşaltır ve kapatır."""
        self.target_var.setText("")
        self._close_dialog()

    def _prev_month(self) -> None:
        if self._month == 1:
            self._month = 12
            self._year -= 1
        else:
            self._month -= 1
        self._render_days()

    def _next_month(self) -> None:
        if self._month == 12:
            self._month = 1
            self._year += 1
        else:
            self._month += 1
        self._render_days()

    def _prev_year(self) -> None:
        self._year -= 1
        self._render_days()

    def _next_year(self) -> None:
        self._year += 1
        self._render_days()


# ======================================================================
# Signal Dispatcher ve Log Handler (PyQt6 Thread-Safe Mimari)
# ======================================================================
class GuiSignalDispatcher(QObject):
    """Arka plan thread'lerinden ana GUI thread'ine güvenli fonksiyon aktarımı sağlar."""
    dispatch = pyqtSignal(object)
    
    def __init__(self) -> None:
        super().__init__()
        self.dispatch.connect(self._execute)
        
    def _execute(self, func: Callable[..., Any]) -> None:
        func()


class LogSignal(QObject):
    """Log kayıtlarını arka plan süreçlerinden GUI'ye aktarır."""
    append_text = pyqtSignal(str)


class TextHandler(logging.Handler):
    """Log mesajlarını PyQt QTextEdit widget'ına yönlendir."""

    def __init__(self, text_widget: QTextEdit) -> None:
        """
        Metin tabanlı log yönlendiricisini başlatır.

        Args:
            text_widget (QTextEdit): Log kaydının aktarılacağı standart metin bileşeni.
        """
        super().__init__()
        self.text_widget: QTextEdit = text_widget
        self.signaler = LogSignal()
        self.signaler.append_text.connect(self._append)

    def emit(self, record: logging.LogRecord) -> None:
        """
        Gelen log kaydını asenkron olarak ana thread arayüzüne basar.

        Args:
            record (logging.LogRecord): Loglama sistemi kayıt nesnesi.
        """
        msg = self.format(record) + "\n"
        self.signaler.append_text.emit(msg)

    def _append(self, msg: str) -> None:
        """Log alanını geçici olarak yazılabilir yapıp mesajı ekler."""
        cursor = self.text_widget.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(msg)
        self.text_widget.setTextCursor(cursor)
        self.text_widget.ensureCursorVisible()


# ======================================================================
# Ana GUI
# ======================================================================
class GibOtomasyonGUI:
    """Ana GUI penceresi."""

    def __init__(self) -> None:
        """
        Uygulama pencerelerini, modern kurumsal temayı, renk şemalarını,
        font ailelerini ve stil konfigürasyonlarını hazırlar.
        """
        self.config: AppConfig = AppConfig.from_yaml()
        
        self.root = QMainWindow()
        self.root.setWindowTitle("GİB e-Arşiv Fatura Otomasyon")
        
        self.root.resize(900, 700)
        self.root.setMinimumSize(600, 500)
        
        self.root.closeEvent = self._on_closing
        
        self.dispatcher = GuiSignalDispatcher()

        icon_png_path = get_resource_path("assets/icon.png")
        icon_ico_path = get_resource_path("assets/icon.ico")
        target_path = icon_png_path if icon_png_path.exists() else (icon_ico_path if icon_ico_path.exists() else None)
        
        if target_path:
            self._icon_img = QIcon(str(target_path))
            self.root.setWindowIcon(self._icon_img)

        self.root.setStyleSheet("""
            QMainWindow, QWidget { 
                background-color: #E2E8F0; 
                color: #1E293B; 
                font-family: "Segoe UI"; 
                font-size: 10pt; 
            }
            QTabWidget::pane { 
                border: 1px solid #94A3B8; 
                background: #E2E8F0; 
                border-radius: 4px;
            }
            QTabBar::tab { 
                background: #CBD5E0; 
                color: #475569; 
                padding: 12px 25px; 
                font-weight: bold; 
                border-top-left-radius: 4px; 
                border-top-right-radius: 4px; 
                margin-right: 2px;
            }
            QTabBar::tab:selected { 
                background: #E2E8F0; 
                color: #2C3E50; 
                border: 1px solid #94A3B8; 
                border-bottom: none; 
            }
            QGroupBox { 
                border: 1px solid #94A3B8; 
                border-radius: 4px; 
                margin-top: 2ex; 
                background-color: #E2E8F0; 
                font-weight: 500; 
                color: #2C3E50; 
                font-size: 11pt; 
            }
            QGroupBox::title { 
                subcontrol-origin: margin; 
                left: 15px; 
                padding: 0 5px; 
            }
            QLineEdit { 
                border: 1px solid #94A3B8; 
                border-radius: 3px; 
                padding: 6px; 
                background-color: #CBD5E0; 
                color: #1E293B;
            }
            QPushButton { 
                background-color: #CBD5E0; 
                color: #1E293B; 
                border: none; 
                border-radius: 4px; 
                padding: 8px 15px; 
            }
            QPushButton:hover { 
                background-color: #A0AEC0; 
            }
            QPushButton#actionBtn { 
                background-color: #2C3E50; 
                color: #94A3B8; 
                padding: 14px; 
            }
            QPushButton#actionBtn:hover { 
                background-color: #34495E; 
            }
            QPushButton#iconBtn { 
                padding: 4px; 
                font-size: 12pt; 
                font-family: "Segoe UI Emoji", "Segoe UI", sans-serif;
            }
            QCheckBox { 
                font-size: 10pt; 
                color: #1E293B; 
            }
            QCheckBox::indicator { 
                width: 18px; 
                height: 18px; 
            }
            QTextEdit { 
                background-color: #1E1E1E; 
                color: #94A3B8; 
                font-family: "Consolas"; 
                font-size: 10pt; 
                border: 1px solid #94A3B8; 
                border-radius: 4px;
            }
            QScrollBar:vertical { 
                background: #E2E8F0; 
                width: 14px; 
                margin: 0; 
            }
            QScrollBar::handle:vertical { 
                background: #94A3B8; 
                min-height: 20px; 
                border-radius: 7px; 
                margin: 2px; 
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { 
                height: 0px; 
            }
            QProgressBar { 
                border: 1px solid #94A3B8; 
                border-radius: 3px; 
                text-align: center; 
                background-color: #CBD5E0; 
                height: 20px;
                color: #1E293B;
            }
            QProgressBar::chunk { 
                background-color: #2C3E50; 
                width: 10px; 
            }
        """)

        self.central_widget = QWidget()
        self.root.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(14, 10, 14, 10)

        self._build_ui()
        self._setup_logging()

    def _on_closing(self, event: Any = None) -> None:
        """
        Uygulama 'X' butonundan kapatıldığında tetiklenen kesin çıkış yöneticisi.
        
        Arka planda çalışan tarayıcı process'lerinin zombi olarak kalmasını engellemek için
        işletim sistemi düzeyinde uygulamayı anında öldürür.
        """
        logger.info("Uygulama kapatılıyor. Arka plan süreçleri sonlandırılıyor...")
        QApplication.instance().quit()
        os._exit(0)

    # ------------------------------------------------------------------
    # UI YAPI (Kusursuz Simetri ve Izgara Kenetlenmesi)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        """Ana pencerenin sekmeli form yapılarını dinamik olarak inşa eder."""
        
        self._notebook = QTabWidget()
        self.main_layout.addWidget(self._notebook)

        # ==================== Sekme 1: Fatura İndir ====================
        tab_scrape = QWidget()
        self._notebook.addTab(tab_scrape, "  📥  Fatura İndir  ")
        vbox_scrape = QVBoxLayout(tab_scrape)
        vbox_scrape.setContentsMargins(12, 12, 12, 12)

        frm = QGroupBox("Sorgu Parametreleri")
        vbox_scrape.addWidget(frm)
        grid1 = QGridLayout(frm)
        grid1.setColumnStretch(1, 1)
        grid1.setColumnStretch(2, 0)
        grid1.setVerticalSpacing(15)
        grid1.setHorizontalSpacing(15)

        # -- Tarih Satırı --
        grid1.addWidget(QLabel("Başlangıç Tarihi:"), 0, 0)
        
        frm_dates = QWidget()
        h_dates = QHBoxLayout(frm_dates)
        h_dates.setContentsMargins(0, 0, 0, 0)
        
        self.var_start = QLineEdit(self.config.start_date)
        h_dates.addWidget(self.var_start, 1)
        
        btn_start = QPushButton("📅")
        btn_start.setObjectName("iconBtn")
        btn_start.setFixedSize(38, 38)
        btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_start.clicked.connect(lambda: CalendarPopup(self.root, self.var_start))
        h_dates.addWidget(btn_start)
        
        lbl_end = QLabel(" Bitiş Tarihi:")
        h_dates.addWidget(lbl_end)
        
        self.var_end = QLineEdit(self.config.end_date)
        h_dates.addWidget(self.var_end, 1)
        
        btn_end = QPushButton("📅")
        btn_end.setObjectName("iconBtn")
        btn_end.setFixedSize(38, 38)
        btn_end.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_end.clicked.connect(lambda: CalendarPopup(self.root, self.var_end))
        h_dates.addWidget(btn_end)
        
        grid1.addWidget(frm_dates, 0, 1)

        lbl_info1 = QLabel("GG/AA/YYYY veya takvimden seçin")
        lbl_info1.setStyleSheet("color: #475569; font-style: italic; font-size: 9pt;")
        grid1.addWidget(lbl_info1, 0, 2)

        # -- VKN Satırı --
        grid1.addWidget(QLabel("Hedef VKN/TCKN:"), 1, 0)
        
        self.var_vkns = QLineEdit(", ".join(self.config.target_vkns))
        self.var_vkns.textChanged.connect(self._update_vkn_info)
        grid1.addWidget(self.var_vkns, 1, 1)
        
        self._lbl_vkn_info = QLabel("")
        self._lbl_vkn_info.setStyleSheet("font-size: 9pt;")
        grid1.addWidget(self._lbl_vkn_info, 1, 2)
        self._update_vkn_info()

        # -- Dizin Satırı --
        grid1.addWidget(QLabel("HTML Çıktı Dizini:"), 2, 0)
        
        frm_html_dir = QWidget()
        h_html_dir = QHBoxLayout(frm_html_dir)
        h_html_dir.setContentsMargins(0, 0, 0, 0)
        
        self.var_html_dir = QLineEdit(self.config.directories.output_html)
        h_html_dir.addWidget(self.var_html_dir, 1)
        
        btn_html_dir = QPushButton("Gözat...")
        btn_html_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_html_dir.clicked.connect(lambda: self._browse_dir(self.var_html_dir))
        h_html_dir.addWidget(btn_html_dir)
        
        grid1.addWidget(frm_html_dir, 2, 1)

        vbox_scrape.addStretch()

        btn_scrape = QPushButton("🚀  Fatura İndirmeyi Başlat")
        btn_scrape.setObjectName("actionBtn")
        btn_scrape.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_scrape.clicked.connect(self._on_scrape)
        vbox_scrape.addWidget(btn_scrape)

        # ==================== Sekme 2: Analiz & Rapor ====================
        tab_report = QWidget()
        self._notebook.addTab(tab_report, "  📊  Analiz & Rapor  ")
        vbox_report = QVBoxLayout(tab_report)
        vbox_report.setContentsMargins(12, 12, 12, 12)

        frm2 = QGroupBox("Dizin Ayarları")
        vbox_report.addWidget(frm2)
        grid2 = QGridLayout(frm2)
        grid2.setColumnStretch(1, 1)
        grid2.setVerticalSpacing(15)
        grid2.setHorizontalSpacing(15)

        # -- HTML Fatura Dizini --
        grid2.addWidget(QLabel("HTML Fatura Dizini:"), 0, 0)
        frm_parse_dir = QWidget()
        h_parse_dir = QHBoxLayout(frm_parse_dir)
        h_parse_dir.setContentsMargins(0, 0, 0, 0)
        
        self.var_parse_dir = QLineEdit(self.config.directories.output_html)
        h_parse_dir.addWidget(self.var_parse_dir, 1)
        
        btn_parse_dir = QPushButton("Gözat...")
        btn_parse_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_parse_dir.clicked.connect(lambda: self._browse_dir(self.var_parse_dir))
        h_parse_dir.addWidget(btn_parse_dir)
        
        grid2.addWidget(frm_parse_dir, 0, 1)

        # -- Rapor Çıktı Dizini --
        grid2.addWidget(QLabel("Rapor Çıktı Dizini:"), 1, 0)
        frm_report_dir = QWidget()
        h_report_dir = QHBoxLayout(frm_report_dir)
        h_report_dir.setContentsMargins(0, 0, 0, 0)
        
        self.var_report_dir = QLineEdit(self.config.directories.output_reports)
        h_report_dir.addWidget(self.var_report_dir, 1)
        
        btn_report_dir = QPushButton("Gözat...")
        btn_report_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_report_dir.clicked.connect(lambda: self._browse_dir(self.var_report_dir))
        h_report_dir.addWidget(btn_report_dir)
        
        grid2.addWidget(frm_report_dir, 1, 1)

        # -- Rapor Seçenekleri --
        frm3 = QGroupBox("Rapor Seçenekleri")
        vbox_report.addWidget(frm3)
        h_cb = QHBoxLayout(frm3)
        h_cb.setContentsMargins(15, 20, 15, 20)
        
        self.var_rpt_console = QCheckBox("Konsol Raporu")
        self.var_rpt_console.setChecked(True)
        self.var_rpt_excel = QCheckBox("Excel (.xlsx)")
        self.var_rpt_excel.setChecked(True)
        self.var_rpt_csv = QCheckBox("CSV (Veri Seti)")
        self.var_rpt_csv.setChecked(True)
        self.var_rpt_json = QCheckBox("JSON")
        self.var_rpt_json.setChecked(True)
        self.var_rpt_pdf = QCheckBox("PDF Dönüştür")
        self.var_rpt_pdf.setChecked(True)

        for cb in [self.var_rpt_console, self.var_rpt_excel, self.var_rpt_csv, self.var_rpt_json, self.var_rpt_pdf]:
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            h_cb.addWidget(cb)

        vbox_report.addStretch()

        # -- İşlem Butonları --
        frm_btns = QWidget()
        h_btns = QHBoxLayout(frm_btns)
        h_btns.setContentsMargins(0, 0, 0, 0)
        
        btn_analyze = QPushButton("📊  Analiz Et & Raporla")
        btn_analyze.setObjectName("actionBtn")
        btn_analyze.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_analyze.clicked.connect(self._on_report)
        h_btns.addWidget(btn_analyze)
        
        btn_pdf = QPushButton("📄  Sadece PDF Dönüştür")
        btn_pdf.setObjectName("actionBtn")
        btn_pdf.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_pdf.clicked.connect(self._on_convert)
        h_btns.addWidget(btn_pdf)
        
        btn_merge = QPushButton("📎  PDF Birleştir")
        btn_merge.setObjectName("actionBtn")
        btn_merge.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_merge.clicked.connect(self._on_merge_pdf)
        h_btns.addWidget(btn_merge)
        
        vbox_report.addWidget(frm_btns)

        # ==================== Log Paneli ve İlerleme Çubuğu ====================
        log_frame = QGroupBox("İşlem Günlüğü")
        self.main_layout.addWidget(log_frame)
        log_layout = QVBoxLayout(log_frame)
        log_layout.setContentsMargins(10, 15, 10, 10)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_scroll = self.log_text.verticalScrollBar()
        log_layout.addWidget(self.log_text)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.main_layout.addWidget(self.progress)

    # ------------------------------------------------------------------
    # VKN bilgi etiketi
    # ------------------------------------------------------------------
    def _update_vkn_info(self, *args: Any) -> None:
        """VKN veri girişini izleyerek dinamik metin rengi ve açıklamalar üretir."""
        vkns = self.var_vkns.text().strip()
        parts = [v.strip() for v in vkns.split(",") if v.strip()]
        if parts:
            self._lbl_vkn_info.setText(f"{len(parts)} VKN seçili")
            self._lbl_vkn_info.setStyleSheet("color: #27AE60; font-style: italic;")
        else:
            self._lbl_vkn_info.setText("Boş = TÜM faturalar indirilir")
            self._lbl_vkn_info.setStyleSheet("color: #E67E22; font-style: italic;")

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _setup_logging(self) -> None:
        """Kök loglama sistemini bağlar ve arayüz log penceresine yönlendirir."""
        handler = TextHandler(self.log_text)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s │ %(levelname)-7s │ %(message)s", datefmt="%H:%M:%S"
        ))
        root = logging.getLogger()
        root.addHandler(handler)
        root.setLevel(logging.INFO)

    # ------------------------------------------------------------------
    # İşlemler (threaded)
    # ------------------------------------------------------------------
    def _run_threaded(self, target: Callable[..., Any], *args: Any) -> None:
        """
        Giriş işlemlerini ayrı thread'de asenkron yürüterek donmaları engeller.
        PyQt Signal yapısı ile tam GUI güvenliği (Thread-Safe) sağlar.
        """
        self.progress.setRange(0, 0)

        def wrapper() -> None:
            try:
                target(*args)
            except Exception as e:
                logger.error(f"Hata: {e}")
                def show_err():
                    AlignedMessageBox(self.root, "Hata", str(e), is_error=True)
                self.dispatcher.dispatch.emit(show_err)
            finally:
                def stop_prog():
                    self.progress.setRange(0, 100)
                    self.progress.setValue(0)
                self.dispatcher.dispatch.emit(stop_prog)

        t = threading.Thread(target=wrapper, daemon=True)
        t.start()

    def _on_scrape(self) -> None:
        """Fatura tarama öncesi veri alanlarını doğrular."""
        start = self.var_start.text().strip()
        end = self.var_end.text().strip()
        if not start or not end:
            AlignedMessageBox(self.root, "Uyarı", "Lütfen tarih aralığını girin veya takvimden seçin.", is_error=True)
            return

        self.config.start_date = start
        self.config.end_date = end
        vkns = self.var_vkns.text().strip()
        self.config.target_vkns = [v.strip() for v in vkns.split(",") if v.strip()]
        self.config.directories.output_html = self.var_html_dir.text().strip()
        self.config.ensure_directories()

        if not self.config.target_vkns:
            msg = (
                f"VKN belirtilmedi.\n\n"
                f"{start} — {end} tarih aralığındaki\n"
                f"TÜM faturalar indirilecek.\n\n"
                f"Devam etmek istiyor musunuz?"
            )
            dialog = AlignedConfirmBox(self.root, "Onay", msg)
            if not dialog.result:
                return

        self._run_threaded(self._do_scrape)

    def _do_scrape(self) -> None:
        """Web scraping otomasyon sürecini yönetir."""
        from gib_otomasyon.scraper.browser import BrowserManager
        from gib_otomasyon.scraper.engine import ScraperEngine

        logger.info("⏳ Tarayıcı motoru başlatılıyor, gerekli sürücüler kontrol ediliyor...")
        
        bm = BrowserManager(headless=False, maximized=True)
        try:
            driver = bm.start()
            engine = ScraperEngine(driver, self.config)
            engine.navigate_to_portal()

            login_event = threading.Event()

            def _show_login_dialog() -> None:
                msg = (
                    "Tarayıcı açıldı. Lütfen botu senkronize etmek için aşağıdaki adımları izleyin:\n\n"
                    "1. GİB portalına kullanıcı bilgilerinizle giriş yapın.\n"
                    "2. 'Modül Seçiniz' ekranından 'e-Arşiv Portal' seçeneğine tıklayın.\n"
                    "3. Sol menüden sırasıyla:\n"
                    "   'Belge İşlemleri' ➔ 'Düzenlenen Belgeler' ➔ 'e-Arşiv Fatura (İnteraktif)'\n"
                    "   adımlarını takip ederek ilgili ekrana ulaşın.\n\n"
                    "4. Ekranda 'Sorgula' butonunu gördüğünüzde,\n"
                    "   işlemi başlatmak için BU PENCEREDE 'Tamam' butonuna basın."
                )
                try:
                    AlignedMessageBox(self.root, "Manuel Giriş ve Navigasyon", msg)
                except Exception:
                    pass
                finally:
                    login_event.set()

            self.dispatcher.dispatch.emit(_show_login_dialog)

            logger.info("Kullanıcının portal girişi bekleniyor...")
            login_event.wait()
            logger.info("Kullanıcı onayı alındı, tarama başlıyor...")

            engine.fill_dates_and_query()
            files = engine.process_all_pages()

            def _on_scrape_done() -> None:
                AlignedMessageBox(self.root, "Tamamlandı", f"{len(files)} fatura indirildi!")
                self.var_parse_dir.setText(self.config.directories.output_html)
                self._notebook.setCurrentIndex(1)

            self.dispatcher.dispatch.emit(_on_scrape_done)

        finally:
            bm.stop()

    def _on_report(self) -> None:
        """Rapor üretimi öncesi dosya dizin varlığını kontrol eder."""
        input_dir = self.var_parse_dir.text().strip()
        if not input_dir or not Path(input_dir).is_dir():
            AlignedMessageBox(self.root, "Uyarı", "Geçerli bir HTML dizini seçin.", is_error=True)
            return
        self._run_threaded(self._do_report, input_dir)

    def _do_report(self, input_dir: str) -> None:
        """HTML faturaları parse edip istenen formatlarda rapor kaydeder."""
        import json
        from gib_otomasyon.parser.html_parser import InvoiceHtmlParser
        from gib_otomasyon.reporter.console_report import ConsoleReporter
        from gib_otomasyon.reporter.excel_report import ExcelReporter
        from gib_otomasyon.reporter.csv_report import CsvReporter

        parser = InvoiceHtmlParser()
        invoices = parser.parse_directory(input_dir)

        if not invoices:
            logger.warning("Ayrıştırılabilecek fatura bulunamadı.")
            return

        output_dir = Path(self.var_report_dir.text().strip() or "cikti/raporlar")
        output_dir.mkdir(parents=True, exist_ok=True)

        if self.var_rpt_console.isChecked():
            ConsoleReporter(invoices).print_report()

        if self.var_rpt_excel.isChecked():
            path = output_dir / "fatura_raporu.xlsx"
            ExcelReporter(invoices).generate(path)
            logger.info(f"📊 Excel: {path}")

        if self.var_rpt_csv.isChecked():
            csv_path = output_dir / "fatura_verileri.csv"
            CsvReporter(invoices).generate_google_sheets(csv_path)
            logger.info(f"📄 CSV (veri seti): {csv_path}")

            csv_tr = output_dir / "fatura_verileri_excel_tr.csv"
            CsvReporter(invoices).generate_excel_tr(csv_tr)
            logger.info(f"📄 CSV (Excel TR): {csv_tr}")

            gib_csv = output_dir / "GIB_FATURA_Takip.csv"
            CsvReporter(invoices).generate_gib_style(gib_csv)
            logger.info(f"📄 CSV (GİB Takip): {gib_csv}")

        if self.var_rpt_json.isChecked():
            json_path = output_dir / "fatura_verileri.json"
            data = [inv.to_dict() for inv in invoices]
            json_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            logger.info(f"📄 JSON: {json_path}")

        if self.var_rpt_pdf.isChecked():
            self._do_convert(input_dir)

        logger.info("✅ Tüm raporlar oluşturuldu!")
        
        def _show_report_done() -> None:
            AlignedMessageBox(self.root, "Tamamlandı", f"Raporlar hazır!\n{output_dir}")
                
        self.dispatcher.dispatch.emit(_show_report_done)

    def _on_convert(self) -> None:
        """Sadece PDF dönüşüm sürecini tetikler."""
        input_dir = self.var_parse_dir.text().strip()
        if not input_dir or not Path(input_dir).is_dir():
            AlignedMessageBox(self.root, "Uyarı", "Geçerli bir HTML dizini seçin.", is_error=True)
            return
        self._run_threaded(self._do_convert, input_dir)

    def _do_convert(self, input_dir: str) -> None:
        """HTML belgeleri PDF formatına dönüştürür."""
        from gib_otomasyon.converter.pdf_converter import PdfConverter
        converter = PdfConverter()
        pdf_dir = self.config.directories.output_pdf
        converter.convert_directory(input_dir, pdf_dir)

    def _on_merge_pdf(self) -> None:
        """Seçilen bağımsız PDF belgelerini tek bir çıktı dosyasında birleştirir."""
        files, _ = QFileDialog.getOpenFileNames(
            self.root,
            "Birleştirilecek PDF Dosyalarını Seçin",
            "",
            "PDF dosyaları (*.pdf);;Tüm dosyalar (*.*)"
        )
        if not files or len(files) < 2:
            if files:
                AlignedMessageBox(self.root, "Uyarı", "En az 2 PDF dosyası seçmelisiniz.", is_error=True)
            return

        output_path, _ = QFileDialog.getSaveFileName(
            self.root,
            "Birleştirilmiş PDF'i Kaydet",
            "Birlestirilmis.pdf",
            "PDF dosyası (*.pdf)"
        )
        if not output_path:
            return

        self._run_threaded(self._do_merge_pdf, list(files), output_path)

    def _do_merge_pdf(self, pdf_files: list[str], output_path: str) -> None:
        """PDF birleştirme işlemini hafıza sızıntısı kalmayacak şekilde güvenli yürütür."""
        try:
            from pypdf import PdfWriter
            writer = PdfWriter()
            try:
                for f in pdf_files:
                    writer.append(f)
                    logger.info(f"📎 Eklendi: {Path(f).name}")
                writer.write(output_path)
                logger.info(f"✅ {len(pdf_files)} PDF birleştirildi → {output_path}")
                
                def _show_merge_done() -> None:
                    AlignedMessageBox(self.root, "Tamamlandı", f"{len(pdf_files)} PDF birleştirildi!\n{output_path}")
                        
                self.dispatcher.dispatch.emit(_show_merge_done)
            finally:
                writer.close()
        except ImportError:
            logger.error("pypdf kurulu değil: pip install pypdf")
        except Exception as e:
            logger.error(f"Birleştirme hatası: {e}")

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------
    def _browse_dir(self, var: QLineEdit) -> None:
        """Dizin seçici diyalog penceresini tetikler."""
        d = QFileDialog.getExistingDirectory(self.root, "Dizin Seç")
        if d:
            var.setText(d)

    def run(self) -> None:
        """Uygulamanın GUI ana döngüsünü, işletim sistemini bloklamadan şimşek hızında görünür kılar."""
        try:
            screen = QApplication.primaryScreen()
            if screen:
                center_point = screen.availableGeometry().center()
                frame_geom = self.root.frameGeometry()
                frame_geom.moveCenter(center_point)
                self.root.move(frame_geom.topLeft())
        except Exception as e:
            logger.debug(f"Pencere merkezleme hatası: {e}")
            
        self.root.show()


def launch() -> None:
    """GUI'yi dış dünyadan çağıran ana giriş fonksiyonu."""
    qInstallMessageHandler(qt_message_handler)
    setup_windows_dpi_and_appid()
    
    app = QApplication(sys.argv)
    app.setApplicationName("GIB_Fatura_Otomasyon")
    
    icon_png_path = get_resource_path("assets/icon.png")
    icon_ico_path = get_resource_path("assets/icon.ico")
    target_path = icon_png_path if icon_png_path.exists() else (icon_ico_path if icon_ico_path.exists() else None)
    
    if target_path:
        app.setWindowIcon(QIcon(str(target_path)))
    else:
        logger.debug("İkon ataması için varlık dosyası bulunamadı.")
        
    gui = GibOtomasyonGUI()
    gui.run()
    sys.exit(app.exec())


if __name__ == "__main__":
    launch()