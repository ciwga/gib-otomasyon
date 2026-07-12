"""GİB e-Arşiv Fatura Otomasyon — Paket kurulum dosyası."""

from setuptools import setup, find_packages
from pathlib import Path

readme = Path(__file__).parent / "README.md"
long_description = readme.read_text(encoding="utf-8") if readme.exists() else ""

setup(
    name="gib-otomasyon",
    version="1.1.0",
    author="ciwga",
    description="GİB e-Arşiv Fatura Otomasyon: İndirme, Ayrıştırma, Analiz, Dönüştürme ve Raporlama",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/ciwga/gib-otomasyon",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "beautifulsoup4>=4.12.0",
        "pyyaml>=6.0",
        "openpyxl>=3.1.0",
        "pypdf>=4.0",
    ],
    extras_require={
        "scraper": ["selenium>=4.15.0", "webdriver-manager>=4.0.0"],
        "rich": ["rich>=13.0"],
        "weasyprint": ["weasyprint>=60.0"],
        "playwright": ["playwright>=1.40.0"],
        "gui": ["PyQt6>=6.6.0"],
        "full": [
            "selenium>=4.15.0",
            "webdriver-manager>=4.0.0",
            "rich>=13.0",
            "weasyprint>=60.0",
            "PyQt6>=6.6.0",
        ],
        "termux": [
            "beautifulsoup4>=4.12.0",
            "pyyaml>=6.0",
            "openpyxl>=3.1.0",
            "rich>=13.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "gib-otomasyon=gib_otomasyon.cli.app:main",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: End Users/Desktop",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Topic :: Office/Business :: Financial :: Accounting",
    ],
)