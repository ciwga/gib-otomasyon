"""
GİB e-Arşiv Otomasyon — Giriş Noktası.

Kullanım:
  python -m gib_otomasyon                → CLI (alt komut gerekli)
  python -m gib_otomasyon --gui          → GUI başlat
  python -m gib_otomasyon --termux       → Termux modu
  python -m gib_otomasyon scrape ...     → Fatura indir
  python -m gib_otomasyon parse ...      → Ayrıştır
  python -m gib_otomasyon convert ...    → PDF dönüştür
  python -m gib_otomasyon report ...     → Rapor oluştur
  python -m gib_otomasyon full ...       → Tam akış
"""

import sys


def main():
    args = sys.argv[1:]

    if "--gui" in args:
        from gib_otomasyon.gui.app import launch
        launch()
    elif "--termux" in args:
        from gib_otomasyon.termux.app import main as termux_main
        termux_main()
    else:
        from gib_otomasyon.cli.app import main as cli_main
        # --gui ve --termux'u argparse'a gönderme
        filtered = [a for a in args if a not in ("--gui", "--termux")]
        cli_main(filtered if filtered else None)


if __name__ == "__main__":
    main()
