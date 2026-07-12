"""
GİB e-Arşiv Fatura Otomasyon — PyInstaller Otomatik Derleme Scripti.

Bu script, uygulamayı işletim sistemine uygun, tek parça bir çalıştırılabilir
dosya (executable) haline getirir. GİB otomasyonunun kullandığı tarayıcı
sürücülerinin (Selenium) ve PDF/Excel oluşturucuların (PyPDF, OpenPyXL) 
sorunsuz çalışması için gerekli tüm gizli içe aktarımları (hidden imports) yönetir.
Gereksiz bağımlılıkları (WeasyPrint, Playwright) paketlemeden EXE boyutunu optimize eder.
Artık PyQt6 kullanılarak çok daha profesyonel ve yerel (native) görünümlü bir yapı sunulmaktadır.
"""

import sys
import os
from typing import List


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore

try:
    import PyInstaller.__main__
except ImportError:
    print("HATA: PyInstaller kütüphanesi bulunamadı.")
    print("Lütfen önce yükleyin: pip install pyinstaller")
    sys.exit(1)


def build() -> None:
    """
    PyInstaller parametrelerini ayarlayarak derlemeyi başlatır.
    
    Uygulamanın çalışması için gerekli modülleri, statik dosyaları (config.yaml)
    ve harici kütüphanelerin (Selenium, PyPDF, PyQt6 vb.) dinamik bağımlılıklarını 
    tek bir çalıştırılabilir dosya içerisinde toplar. Çıktı dizinleri (cikti/) 
    kasıtlı olarak derlemeye dahil edilmez; uygulama çalıştığında EXE dosyasının 
    bulunduğu ana dizinde dinamik olarak oluşturulur.
    """
    print("🚀 GİB e-Arşiv Fatura Otomasyonu Derleniyor...")
    
    # Projenin ana giriş (GUI) dosyası.
    script_name: str = "gib_otomasyon/gui/app.py" 
    app_name: str = "GIB_Fatura_Otomasyon"
    
    if not os.path.exists(script_name):
        print(f"HATA: {script_name} dosyası bulunamadı.")
        print("Lütfen ana dizinde olduğunuzdan emin olun veya 'script_name' değişkenini projenin kök dosyasına göre güncelleyin.")
        sys.exit(1)

    sep: str = os.pathsep

    args: List[str] = [
        script_name,
        "--name", app_name,
        "--onefile",
        "--windowed",
        "--clean",
        
        "--hidden-import", "bs4",
        "--hidden-import", "pyyaml",
        "--hidden-import", "openpyxl",
        "--hidden-import", "pypdf",
        "--hidden-import", "PyQt6",
        
        "--collect-all", "selenium",       
        "--collect-all", "webdriver_manager",   

        "--add-data", f"assets{sep}assets",
        "--icon", "assets/icon.ico"     
    ]

    config_file: str = "config.yaml"
    if os.path.exists(config_file):
        args.extend(["--add-data", f"{config_file}{sep}."])
        print(f"  [+] Konfigürasyon Dosyası İçeri Aktarıldı: {config_file}")
    else:
        print(f"  [!] UYARI: {config_file} bulunamadı, sistem varsayılan ayarları deneyecek.")
        
    print("\nDerleme işlemi başlatılıyor, bu işlem donanımınıza bağlı olarak biraz zaman alabilir...")
    
    PyInstaller.__main__.run(args)
    
    print("\n✅ DERLEME TAMAMLANDI!")
    print(f"Çalıştırılabilir dosyanızı 'dist' klasörü içerisinde ({app_name}) bulabilirsiniz.")
    print("NOT: WeasyPrint ve Playwright çıkartılarak uygulama başarıyla optimize edildi.")


if __name__ == "__main__":
    build()