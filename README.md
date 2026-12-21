# Briefly — PDF and Text Summarizer

A local web app and command-line tool that ranks sentences by how strongly they
reflect a document's key terms. The web app supports pasted text, standalone
images, and PDFs with selectable text, scanned pages, or embedded images. The
command-line tool supports selectable-text PDFs. Summarization runs locally and
needs no API key.

## Setup

```powershell
python -m pip install -r requirements.txt
```

## Website

```powershell
python app.py
```

Open `http://127.0.0.1:5000` in your browser. Paste text or upload a PDF/image,
choose the summary length, then select **Summarize**. Uploads are processed in
memory and limited to 10 MB. Image OCR supports PNG, JPEG, TIFF, BMP, and WebP.
The web app OCRs scanned PDF pages and image content embedded in PDFs as well
as standalone image uploads.

For OCR, install the Tesseract OCR engine as well as the Python packages. On
Windows, install Tesseract OCR and make sure `tesseract.exe` is on your `PATH`,
then restart the terminal.

The built-in Flask server is intended for local use and development.

## Command line

```powershell
python summarize_pdf.py "path\to\document.pdf"
python summarize_pdf.py "path\to\document.pdf" --sentences 5
```

The default summary contains up to three sentences.

## Tests

```powershell
python -m unittest
```
