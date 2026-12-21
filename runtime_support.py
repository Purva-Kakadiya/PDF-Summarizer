"""Configure optional, repository-bundled Python and Tesseract runtimes."""

import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def configure_runtime():
    """Prefer the offline runtime included with the Windows distribution."""
    private_temp_directory = Path(tempfile.gettempdir()) / "pdf-summarizer"
    private_temp_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        private_temp_directory.chmod(0o700)
    tempfile.tempdir = str(private_temp_directory)

    bundled_root = ROOT / ".runtime"
    bundled_packages = bundled_root / "python" / "Lib" / "site-packages"
    if bundled_packages.is_dir() and str(bundled_packages) not in sys.path:
        sys.path.insert(0, str(bundled_packages))

    bundled_tesseract = bundled_root / "tesseract" / "tesseract.exe"
    if bundled_tesseract.is_file():
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = str(bundled_tesseract)
        os.environ["TESSDATA_PREFIX"] = str(bundled_tesseract.parent / "tessdata")
        return

    for tesseract_path in (
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ):
        if tesseract_path.is_file():
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = str(tesseract_path)
            return
