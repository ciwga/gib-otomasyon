"""
GİB e-Arşiv Otomasyon — tkinter GUI Arayüzü.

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
import threading
import tkinter as tk
from datetime import date, datetime
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
from typing import Optional, Callable

from ..config import AppConfig

logger = logging.getLogger(__name__)

# ======================================================================
# Takvim Popup Widget
# ======================================================================
_TR_MONTHS = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]
_TR_DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


class CalendarPopup(tk.Toplevel):
    """Açılır takvim penceresi — tarih seçimi için."""

    def __init__(
        self,
        parent: tk.Widget,
        target_var: tk.StringVar,
        date_format: str = "%d/%m/%Y",
    ):
        super().__init__(parent)
        self.target_var = target_var
        self.date_format = date_format
        self.selected_date: Optional[date] = None

        self.title("Tarih Seç")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        # Mevcut değeri parse et
        try:
            dt = datetime.strptime(target_var.get().strip(), date_format)
            self._year = dt.year
            self._month = dt.month
        except (ValueError, AttributeError):
            today = date.today()
            self._year = today.year
            self._month = today.month

        self._build()
        self._render_days()
        self._center_on_parent(parent)

    def _center_on_parent(self, parent: tk.Widget):
        self.update_idletasks()
        pw = parent.winfo_rootx()
        ph = parent.winfo_rooty()
        self.geometry(f"+{pw + 50}+{ph + 50}")

    def _build(self):
        # -- Üst: Ay/Yıl navigasyonu --
        nav = ttk.Frame(self, padding=5)
        nav.pack(fill=tk.X)

        ttk.Button(nav, text="◀◀", width=3, command=self._prev_year).pack(side=tk.LEFT)
        ttk.Button(nav, text="◀", width=3, command=self._prev_month).pack(side=tk.LEFT, padx=2)

        self._lbl_header = ttk.Label(nav, text="", font=("Arial", 11, "bold"), anchor="center")
        self._lbl_header.pack(side=tk.LEFT, expand=True, fill=tk.X)

        ttk.Button(nav, text="▶", width=3, command=self._next_month).pack(side=tk.RIGHT, padx=2)
        ttk.Button(nav, text="▶▶", width=3, command=self._next_year).pack(side=tk.RIGHT)

        # -- Gün başlıkları --
        day_header = ttk.Frame(self, padding=(5, 0, 5, 0))
        day_header.pack(fill=tk.X)
        for i, d in enumerate(_TR_DAYS):
            lbl = ttk.Label(day_header, text=d, font=("Arial", 9, "bold"),
                            anchor="center", width=5,
                            foreground="#C0392B" if i >= 5 else "#333333")
            lbl.grid(row=0, column=i, padx=1)

        # -- Gün grid'i --
        self._day_frame = ttk.Frame(self, padding=5)
        self._day_frame.pack(fill=tk.BOTH, expand=True)

        # -- Alt: Bugün butonu --
        bottom = ttk.Frame(self, padding=5)
        bottom.pack(fill=tk.X)
        ttk.Button(bottom, text="Bugün", command=self._select_today).pack(side=tk.LEFT)
        ttk.Button(bottom, text="Temizle", command=self._clear).pack(side=tk.LEFT, padx=5)
        ttk.Button(bottom, text="Kapat", command=self.destroy).pack(side=tk.RIGHT)

    def _render_days(self):
        # Header güncelle
        self._lbl_header.config(text=f"{_TR_MONTHS[self._month - 1]} {self._year}")

        # Eski butonları temizle
        for w in self._day_frame.winfo_children():
            w.destroy()

        cal = calendar.monthcalendar(self._year, self._month)
        today = date.today()

        for r, week in enumerate(cal):
            for c, day in enumerate(week):
                if day == 0:
                    ttk.Label(self._day_frame, text="", width=5).grid(row=r, column=c, padx=1, pady=1)
                else:
                    is_today = (day == today.day and self._month == today.month and self._year == today.year)
                    btn = tk.Button(
                        self._day_frame,
                        text=str(day),
                        width=4,
                        relief="flat",
                        bg="#2E75B6" if is_today else "#F5F5F5",
                        fg="white" if is_today else "#333333",
                        activebackground="#5DADE2",
                        font=("Arial", 10, "bold" if is_today else "normal"),
                        command=lambda d=day: self._select_day(d),
                    )
                    btn.grid(row=r, column=c, padx=1, pady=1)

    def _select_day(self, day: int):
        self.selected_date = date(self._year, self._month, day)
        self.target_var.set(self.selected_date.strftime(self.date_format))
        self.destroy()

    def _select_today(self):
        t = date.today()
        self.selected_date = t
        self.target_var.set(t.strftime(self.date_format))
        self.destroy()

    def _clear(self):
        self.target_var.set("")
        self.destroy()

    def _prev_month(self):
        if self._month == 1:
            self._month = 12
            self._year -= 1
        else:
            self._month -= 1
        self._render_days()

    def _next_month(self):
        if self._month == 12:
            self._month = 1
            self._year += 1
        else:
            self._month += 1
        self._render_days()

    def _prev_year(self):
        self._year -= 1
        self._render_days()

    def _next_year(self):
        self._year += 1
        self._render_days()


# ======================================================================
# Log Handler
# ======================================================================
class TextHandler(logging.Handler):
    """Log mesajlarını tkinter Text widget'ına yönlendir."""
    def __init__(self, text_widget: scrolledtext.ScrolledText):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        msg = self.format(record) + "\n"
        self.text_widget.after(0, self._append, msg)

    def _append(self, msg: str):
        self.text_widget.configure(state="normal")
        self.text_widget.insert(tk.END, msg)
        self.text_widget.see(tk.END)
        self.text_widget.configure(state="disabled")


# ======================================================================
# Ana GUI
# ======================================================================
class GibOtomasyonGUI:
    """Ana GUI penceresi."""

    def __init__(self) -> None:
        self.config = AppConfig.from_yaml()
        self.root = tk.Tk()
        self.root.title("GİB e-Arşiv Fatura Otomasyon")
        self.root.geometry("920x720")
        self.root.minsize(780, 580)

        # Tema
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Title.TLabel", font=("Arial", 14, "bold"), foreground="#2E75B6")
        style.configure("Section.TLabelframe.Label", font=("Arial", 10, "bold"))
        style.configure("Action.TButton", font=("Arial", 10, "bold"), padding=8)
        style.configure("Info.TLabel", foreground="#2E75B6", font=("Arial", 9, "italic"))
        style.configure("Calendar.TButton", padding=2)

        self._build_ui()
        self._setup_logging()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = self.root

        # Notebook (sekmeler)
        notebook = ttk.Notebook(root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # ==================== Sekme 1: Fatura İndir ====================
        tab_scrape = ttk.Frame(notebook, padding=10)
        notebook.add(tab_scrape, text="  📥 Fatura İndir  ")

        frm = ttk.LabelFrame(tab_scrape, text="Sorgu Parametreleri", padding=10,
                              style="Section.TLabelframe")
        frm.pack(fill=tk.X, pady=5)

        # -- Tarih satırı --
        ttk.Label(frm, text="Başlangıç Tarihi:").grid(row=0, column=0, sticky=tk.W, pady=4)
        self.var_start = tk.StringVar(value=self.config.start_date)
        ent_start = ttk.Entry(frm, textvariable=self.var_start, width=14)
        ent_start.grid(row=0, column=1, padx=(5, 2))
        ttk.Button(frm, text="📅", width=3,
                   command=lambda: CalendarPopup(self.root, self.var_start)).grid(row=0, column=2)

        ttk.Label(frm, text="Bitiş Tarihi:").grid(row=0, column=3, sticky=tk.W, padx=(20, 0))
        self.var_end = tk.StringVar(value=self.config.end_date)
        ent_end = ttk.Entry(frm, textvariable=self.var_end, width=14)
        ent_end.grid(row=0, column=4, padx=(5, 2))
        ttk.Button(frm, text="📅", width=3,
                   command=lambda: CalendarPopup(self.root, self.var_end)).grid(row=0, column=5)

        ttk.Label(frm, text="GG/AA/YYYY veya takvimden seçin",
                  style="Info.TLabel").grid(row=0, column=6, padx=10)

        # -- VKN satırı --
        ttk.Label(frm, text="Hedef VKN/TCKN:").grid(row=1, column=0, sticky=tk.W, pady=4)
        self.var_vkns = tk.StringVar(value=", ".join(self.config.target_vkns))
        ttk.Entry(frm, textvariable=self.var_vkns, width=45).grid(
            row=1, column=1, columnspan=4, sticky=tk.W, padx=5)

        # VKN bilgi etiketi (boş olunca dinamik güncellenir)
        self._lbl_vkn_info = ttk.Label(frm, text="", style="Info.TLabel")
        self._lbl_vkn_info.grid(row=1, column=5, columnspan=2, sticky=tk.W, padx=5)
        self.var_vkns.trace_add("write", self._update_vkn_info)
        self._update_vkn_info()  # İlk çağrı

        # -- Dizin satırı --
        ttk.Label(frm, text="HTML Çıktı Dizini:").grid(row=2, column=0, sticky=tk.W, pady=4)
        self.var_html_dir = tk.StringVar(value=self.config.directories.output_html)
        ttk.Entry(frm, textvariable=self.var_html_dir, width=40).grid(
            row=2, column=1, columnspan=4, sticky=tk.W, padx=5)
        ttk.Button(frm, text="Gözat...",
                   command=lambda: self._browse_dir(self.var_html_dir)).grid(row=2, column=5)

        # Başlat butonu
        btn_scrape = ttk.Button(tab_scrape, text="🚀 Fatura İndirmeyi Başlat",
                                style="Action.TButton", command=self._on_scrape)
        btn_scrape.pack(pady=15)

        # ==================== Sekme 2: Analiz & Rapor ====================
        tab_report = ttk.Frame(notebook, padding=10)
        notebook.add(tab_report, text="  📊 Analiz & Rapor  ")

        frm2 = ttk.LabelFrame(tab_report, text="Dizin Ayarları", padding=10,
                               style="Section.TLabelframe")
        frm2.pack(fill=tk.X, pady=5)

        ttk.Label(frm2, text="HTML Fatura Dizini:").grid(row=0, column=0, sticky=tk.W, pady=4)
        self.var_parse_dir = tk.StringVar(value=self.config.directories.output_html)
        ttk.Entry(frm2, textvariable=self.var_parse_dir, width=50).grid(row=0, column=1, padx=5)
        ttk.Button(frm2, text="Gözat...",
                   command=lambda: self._browse_dir(self.var_parse_dir)).grid(row=0, column=2)

        ttk.Label(frm2, text="Rapor Çıktı Dizini:").grid(row=1, column=0, sticky=tk.W, pady=4)
        self.var_report_dir = tk.StringVar(value=self.config.directories.output_reports)
        ttk.Entry(frm2, textvariable=self.var_report_dir, width=50).grid(row=1, column=1, padx=5)
        ttk.Button(frm2, text="Gözat...",
                   command=lambda: self._browse_dir(self.var_report_dir)).grid(row=1, column=2)

        # Rapor seçenekleri
        frm3 = ttk.LabelFrame(tab_report, text="Rapor Seçenekleri", padding=10,
                               style="Section.TLabelframe")
        frm3.pack(fill=tk.X, pady=5)

        self.var_rpt_console = tk.BooleanVar(value=True)
        self.var_rpt_excel = tk.BooleanVar(value=True)
        self.var_rpt_csv = tk.BooleanVar(value=True)
        self.var_rpt_json = tk.BooleanVar(value=True)
        self.var_rpt_pdf = tk.BooleanVar(value=True)

        ttk.Checkbutton(frm3, text="Konsol Raporu", variable=self.var_rpt_console).grid(
            row=0, column=0, padx=10)
        ttk.Checkbutton(frm3, text="Excel (.xlsx)", variable=self.var_rpt_excel).grid(
            row=0, column=1, padx=10)
        ttk.Checkbutton(frm3, text="CSV (Veri Seti + Excel TR)", variable=self.var_rpt_csv).grid(
            row=0, column=2, padx=10)
        ttk.Checkbutton(frm3, text="JSON", variable=self.var_rpt_json).grid(
            row=0, column=3, padx=10)
        ttk.Checkbutton(frm3, text="PDF Dönüştür", variable=self.var_rpt_pdf).grid(
            row=1, column=0, padx=10, pady=4)

        btn_frame = ttk.Frame(tab_report)
        btn_frame.pack(pady=15)

        ttk.Button(btn_frame, text="📊 Analiz Et & Raporla", style="Action.TButton",
                   command=self._on_report).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="📄 Sadece PDF Dönüştür", style="Action.TButton",
                   command=self._on_convert).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="📎 PDF Birleştir", style="Action.TButton",
                   command=self._on_merge_pdf).pack(side=tk.LEFT, padx=10)

        # Notebook referansı (sekme geçişi için)
        self._notebook = notebook

        # ==================== Log Paneli ====================
        log_frame = ttk.LabelFrame(root, text="İşlem Günlüğü", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=12, state="disabled",
            font=("Consolas", 9), bg="#1E1E1E", fg="#D4D4D4",
            insertbackground="#D4D4D4",
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # İlerleme
        self.progress = ttk.Progressbar(root, mode="indeterminate")
        self.progress.pack(fill=tk.X, padx=10, pady=(0, 10))

    # ------------------------------------------------------------------
    # VKN bilgi etiketi
    # ------------------------------------------------------------------
    def _update_vkn_info(self, *_args):
        vkns = self.var_vkns.get().strip()
        parts = [v.strip() for v in vkns.split(",") if v.strip()]
        if parts:
            self._lbl_vkn_info.config(
                text=f"{len(parts)} VKN seçili",
                foreground="#27AE60",
            )
        else:
            self._lbl_vkn_info.config(
                text="Boş = TÜM faturalar indirilir",
                foreground="#E67E22",
            )

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _setup_logging(self) -> None:
        handler = TextHandler(self.log_text)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s │ %(levelname)-7s │ %(message)s", datefmt="%H:%M:%S"
        ))
        # Sadece root logger — child logger'lar otomatik propagate eder
        root = logging.getLogger()
        root.addHandler(handler)
        root.setLevel(logging.INFO)

    # ------------------------------------------------------------------
    # İşlemler (threaded)
    # ------------------------------------------------------------------
    def _run_threaded(self, target, *args) -> None:
        self.progress.start()

        def wrapper():
            try:
                target(*args)
            except Exception as e:
                logger.error(f"Hata: {e}")
                self.root.after(0, lambda: messagebox.showerror("Hata", str(e)))
            finally:
                self.root.after(0, self.progress.stop)

        t = threading.Thread(target=wrapper, daemon=True)
        t.start()

    def _on_scrape(self) -> None:
        start = self.var_start.get().strip()
        end = self.var_end.get().strip()
        if not start or not end:
            messagebox.showwarning("Uyarı", "Lütfen tarih aralığını girin veya takvimden seçin.")
            return

        self.config.start_date = start
        self.config.end_date = end
        vkns = self.var_vkns.get().strip()
        self.config.target_vkns = [v.strip() for v in vkns.split(",") if v.strip()]
        self.config.directories.output_html = self.var_html_dir.get().strip()
        self.config.ensure_directories()

        # VKN boş uyarısı
        if not self.config.target_vkns:
            ok = messagebox.askyesno(
                "Onay",
                f"VKN belirtilmedi.\n\n"
                f"{start} — {end} tarih aralığındaki\n"
                f"TÜM faturalar indirilecek.\n\n"
                f"Devam etmek istiyor musunuz?"
            )
            if not ok:
                return

        self._run_threaded(self._do_scrape)

    def _do_scrape(self) -> None:
        from ..scraper.browser import BrowserManager
        from ..scraper.engine import ScraperEngine

        bm = BrowserManager(headless=False, maximized=True)
        try:
            driver = bm.start()
            engine = ScraperEngine(driver, self.config)
            engine.navigate_to_portal()

            # Worker thread'i kullanıcı OK'a basana kadar BEKLET
            login_event = threading.Event()

            def _show_login_dialog():
                messagebox.showinfo(
                    "Manuel Giriş",
                    "Tarayıcı açıldı.\n\n"
                    "1. GİB portalına giriş yapın\n"
                    "2. Sol menüden 'Belgelerim > Giden Faturalar' ekranını açın\n"
                    "3. Sorgula butonunu gördüğünüzde bu pencerede OK'a basın"
                )
                # Kullanıcı OK'a bastı → Event'i tetikle
                login_event.set()

            self.root.after(0, _show_login_dialog)

            # Worker thread burada duraklar, ta ki kullanıcı OK basana kadar
            logger.info("Kullanıcının portal girişi bekleniyor...")
            login_event.wait()
            logger.info("Kullanıcı onayı alındı, tarama başlıyor...")

            engine.fill_dates_and_query()
            files = engine.process_all_pages()

            # Scrape bitti → Analiz sekmesine otomatik geç ve dizin güncelle
            def _on_scrape_done():
                messagebox.showinfo("Tamamlandı", f"{len(files)} fatura indirildi!")
                # Analiz sekmesindeki dizini güncelle
                self.var_parse_dir.set(self.config.directories.output_html)
                # Otomatik Analiz sekmesine geç
                self._notebook.select(1)

            self.root.after(0, _on_scrape_done)
        finally:
            bm.stop()

    def _on_report(self) -> None:
        input_dir = self.var_parse_dir.get().strip()
        if not input_dir or not Path(input_dir).is_dir():
            messagebox.showwarning("Uyarı", "Geçerli bir HTML dizini seçin.")
            return
        self._run_threaded(self._do_report, input_dir)

    def _do_report(self, input_dir: str) -> None:
        import json
        from ..parser.html_parser import InvoiceHtmlParser
        from ..reporter.console_report import ConsoleReporter
        from ..reporter.excel_report import ExcelReporter
        from ..reporter.csv_report import CsvReporter

        parser = InvoiceHtmlParser()
        invoices = parser.parse_directory(input_dir)

        if not invoices:
            logger.warning("Ayrıştırılabilecek fatura bulunamadı.")
            return

        output_dir = Path(self.var_report_dir.get().strip() or "cikti/raporlar")
        output_dir.mkdir(parents=True, exist_ok=True)

        if self.var_rpt_console.get():
            ConsoleReporter(invoices).print_report()

        if self.var_rpt_excel.get():
            path = output_dir / "fatura_raporu.xlsx"
            ExcelReporter(invoices).generate(path)
            logger.info(f"📊 Excel: {path}")

        if self.var_rpt_csv.get():
            csv_path = output_dir / "fatura_verileri.csv"
            CsvReporter(invoices).generate_google_sheets(csv_path)
            logger.info(f"📄 CSV (veri seti): {csv_path}")

            csv_tr = output_dir / "fatura_verileri_excel_tr.csv"
            CsvReporter(invoices).generate_excel_tr(csv_tr)
            logger.info(f"📄 CSV (Excel TR): {csv_tr}")

            gib_csv = output_dir / "GIB_FATURA_Takip.csv"
            CsvReporter(invoices).generate_gib_style(gib_csv)
            logger.info(f"📄 CSV (GİB Takip): {gib_csv}")

        if self.var_rpt_json.get():
            json_path = output_dir / "fatura_verileri.json"
            data = [inv.to_dict() for inv in invoices]
            json_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            logger.info(f"📄 JSON: {json_path}")

        if self.var_rpt_pdf.get():
            self._do_convert(input_dir)

        logger.info("✅ Tüm raporlar oluşturuldu!")
        self.root.after(0, lambda: messagebox.showinfo(
            "Tamamlandı", f"Raporlar hazır!\n{output_dir}"
        ))

    def _on_convert(self) -> None:
        input_dir = self.var_parse_dir.get().strip()
        if not input_dir or not Path(input_dir).is_dir():
            messagebox.showwarning("Uyarı", "Geçerli bir HTML dizini seçin.")
            return
        self._run_threaded(self._do_convert, input_dir)

    def _do_convert(self, input_dir: str) -> None:
        from ..converter.pdf_converter import PdfConverter
        converter = PdfConverter()
        pdf_dir = self.config.directories.output_pdf
        converter.convert_directory(input_dir, pdf_dir)

    def _on_merge_pdf(self) -> None:
        """Birden fazla PDF dosyası seçip birleştir."""
        files = filedialog.askopenfilenames(
            title="Birleştirilecek PDF Dosyalarını Seçin",
            filetypes=[("PDF dosyaları", "*.pdf"), ("Tüm dosyalar", "*.*")],
        )
        if not files or len(files) < 2:
            if files:
                messagebox.showwarning("Uyarı", "En az 2 PDF dosyası seçmelisiniz.")
            return

        output_path = filedialog.asksaveasfilename(
            title="Birleştirilmiş PDF'i Kaydet",
            defaultextension=".pdf",
            filetypes=[("PDF dosyası", "*.pdf")],
            initialfile="Birlestirilmis.pdf",
        )
        if not output_path:
            return

        self._run_threaded(self._do_merge_pdf, list(files), output_path)

    def _do_merge_pdf(self, pdf_files: list[str], output_path: str) -> None:
        try:
            from pypdf import PdfWriter
            writer = PdfWriter()
            for f in pdf_files:
                writer.append(f)
                logger.info(f"📎 Eklendi: {Path(f).name}")
            writer.write(output_path)
            writer.close()
            logger.info(f"✅ {len(pdf_files)} PDF birleştirildi → {output_path}")
            self.root.after(0, lambda: messagebox.showinfo(
                "Tamamlandı",
                f"{len(pdf_files)} PDF birleştirildi!\n{output_path}"
            ))
        except ImportError:
            logger.error("pypdf kurulu değil: pip install pypdf")
        except Exception as e:
            logger.error(f"Birleştirme hatası: {e}")

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------
    def _browse_dir(self, var: tk.StringVar) -> None:
        d = filedialog.askdirectory(title="Dizin Seç")
        if d:
            var.set(d)

    def run(self) -> None:
        self.root.mainloop()


def launch() -> None:
    """GUI'yi başlat."""
    app = GibOtomasyonGUI()
    app.run()


if __name__ == "__main__":
    launch()
