# Briefly — PDF and Text Summarizer

A local web app and command-line tool that ranks sentences by how strongly they
reflect a document's key terms. The web app supports pasted text, standalone
images, and PDFs with selectable text, scanned pages, or embedded images.
Summarization and OCR run locally and need no API key.

## Run on Windows

The app is ready to use on 64-bit Windows. No programming tools or extra
downloads are needed.

1. On the project's GitHub page, select **Code**, then **Download ZIP**.
2. When the download finishes, open the ZIP file and select **Extract All**.
3. Open the extracted folder and double-click `start.vbs`.
4. Wait for the app to finish its first-time setup. It opens in Microsoft Edge.

The first launch takes a little longer while the included app and OCR files are
prepared. Later launches are faster. Keep the Briefly window open while using
the app; closing it also stops the app. If startup fails, Briefly displays an
error message.

## Using the app

- Paste text or upload a PDF or image (up to 10 MB). Files are processed locally.
- Choose a summary length and select **Summarize**.
- To extract text without a summary, select **Automatic OCR**. This works with
  scanned PDFs, images inside PDFs, and image uploads.
- Copy the extracted text or download it as a searchable PDF.

Supported image formats: PNG, JPEG, TIFF, BMP, and WebP. Temporary OCR files
are removed when processing is complete.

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

Double-click `start.vbs` once first to prepare the included runtime.
The default summary contains up to three sentences.

## Tests

```powershell
python -m unittest
```
