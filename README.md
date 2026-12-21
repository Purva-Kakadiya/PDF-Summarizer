# Briefly — PDF and Text Summarizer

A local web app and command-line tool that ranks sentences by how strongly they
reflect a document's key terms. The web app supports pasted text, standalone
images, and PDFs with selectable text, scanned pages, or embedded images.
Summarization and OCR run locally and need no API key.

## Run on Windows

The included offline bundle targets 64-bit Windows.

Double-click `start.vbs` to launch without a command prompt. Windows opens a
console for `.bat` files even when they only start a hidden app, so there is no
batch-file launcher. A Briefly loading screen opens in a standalone Microsoft
Edge window while the included Python runtime and OCR tools are prepared. Once
ready, the app replaces the loading screen in that same window. Closing the
Briefly window also stops the local app.

On its first run, the launcher unpacks the portable Python runtime,
application dependencies, Tesseract OCR, and English OCR data included in the
repository. It checks each archive's SHA-256 before unpacking. No Python
installation, `pip install`, or separate Tesseract download is needed. The
first launch takes longer while the offline files are unpacked; subsequent
launches reuse them. Microsoft Edge is required for the single-window startup.
If startup fails, Briefly displays an error message.

Paste text or upload a PDF/image, choose the summary length, then select
**Summarize**.
Uploads are processed locally and limited to 10 MB. Temporary OCR files are kept in an
application-specific system-temp directory and cleaned up after OCR. Image OCR
supports PNG, JPEG, TIFF, BMP, and WebP.
Images and pages rendered for OCR are limited to 25 megapixels to bound memory use.
Summary scoring uses compact token IDs, and OCR page buffers are released before
the next page is rendered.
The web app OCRs scanned PDF pages and image content embedded in PDFs as well
as standalone image uploads.

Use **Summarize** to summarize an upload, or select **Automatic OCR** to extract
copyable text without summarizing. OCR results can be copied from the page or
downloaded as a searchable PDF. The searchable PDF preserves the original
appearance and image pixel dimensions, with an invisible text layer aligned to
the scanned text. Image uploads are wrapped in a PDF without resizing them.
Searchable PDF downloads omit the source PDF's document and XMP metadata.

The built-in Flask server is intended for local use and development.

## Development setup

For development with a separately installed Python, install the packages from
`requirements.txt` and run `python app.py`. The app opens at
`http://127.0.0.1:5000`. OCR uses the bundled Windows Tesseract runtime when
extracted; otherwise install Tesseract separately.

## Command line

```powershell
.\.runtime\python\python.exe summarize_pdf.py "path\to\document.pdf"
.\.runtime\python\python.exe summarize_pdf.py "path\to\document.pdf" --sentences 5
```

Double-click `start.vbs` once first to unpack the included runtime.
The default summary contains up to three sentences.

## Tests

```powershell
python -m unittest
```
