"""Local web interface for summarizing text, PDFs, and images."""

from io import BytesIO
from pathlib import Path

import pytesseract
from flask import Flask, render_template, request
from PIL import Image, UnidentifiedImageError
import pymupdf

from summarize_pdf import summarize_text


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

SUPPORTED_IMAGE_FORMATS = {"BMP", "JPEG", "PNG", "TIFF", "WEBP"}
MAX_IMAGE_PIXELS = 25_000_000


def extract_image_text(image_data: bytes) -> str:
    """Run local OCR on a supported image."""
    try:
        with Image.open(BytesIO(image_data)) as image:
            if image.format not in SUPPORTED_IMAGE_FORMATS:
                raise ValueError("Use a PNG, JPEG, TIFF, BMP, or WebP image.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("The image is too large to process (maximum 25 megapixels).")
            return pytesseract.image_to_string(image.convert("RGB")).strip()
    except UnidentifiedImageError as error:
        raise ValueError("The uploaded file is not a readable image.") from error
    except OSError as error:
        raise ValueError("The uploaded image could not be read.") from error


def extract_pdf_content(pdf_data: bytes) -> str:
    """Extract selectable text and OCR scanned pages or embedded images."""
    try:
        with pymupdf.open(stream=pdf_data, filetype="pdf") as document:
            page_texts = []
            for page in document:
                selectable_text = page.get_text("text").strip()
                if not selectable_text:
                    rendered_page = page.get_pixmap(
                        matrix=pymupdf.Matrix(2, 2),
                        alpha=False,
                    ).tobytes("png")
                    scanned_text = extract_image_text(rendered_page)
                    if scanned_text:
                        page_texts.append(scanned_text)
                    continue

                page_texts.append(selectable_text)
                seen_images = set()
                for image_info in page.get_images(full=True):
                    image_xref = image_info[0]
                    if not image_xref or image_xref in seen_images:
                        continue
                    seen_images.add(image_xref)

                    try:
                        image = pymupdf.Pixmap(document, image_xref)
                        if image.n - image.alpha > 3:
                            image = pymupdf.Pixmap(pymupdf.csRGB, image)
                        image_data = image.tobytes("png")
                    except RuntimeError as error:
                        raise ValueError("Could not read an image embedded in this PDF.") from error

                    embedded_text = extract_image_text(image_data)
                    if embedded_text:
                        page_texts.append(embedded_text)
            return "\n".join(page_texts).strip()
    except (pymupdf.EmptyFileError, pymupdf.FileDataError, RuntimeError) as error:
        raise ValueError("Could not read this PDF. It may be damaged or password-protected.") from error


def extract_upload_text(upload) -> str:
    """Extract text from a PDF or image upload."""
    filename = Path(upload.filename or "").name
    data = upload.read()
    if not data:
        raise ValueError("The selected file is empty.")

    if filename.lower().endswith(".pdf"):
        text = extract_pdf_content(data)
        if not text:
            raise ValueError("No readable text found in this PDF. Check that its pages contain legible text.")
        return text

    return extract_image_text(data)


@app.errorhandler(413)
def request_too_large(_error):
    return render_template(
        "index.html",
        error="The input is too large. Maximum upload/request size is 10 MB.",
        input_mode=request.form.get("input_mode", "text"),
        text=request.form.get("text", ""),
        sentence_count=request.form.get("sentence_count", "3"),
    ), 413


@app.route("/", methods=["GET", "POST"])
def index():
    context = {
        "input_mode": "text",
        "text": "",
        "sentence_count": "3",
        "summary": None,
        "source_name": None,
        "error": None,
    }
    if request.method == "POST":
        context["input_mode"] = request.form.get("input_mode", "text")
        context["text"] = request.form.get("text", "")
        context["sentence_count"] = request.form.get("sentence_count", "3")

        try:
            try:
                sentence_count = int(context["sentence_count"])
            except ValueError as error:
                raise ValueError("Choose a valid summary length.") from error
            if sentence_count < 1 or sentence_count > 10:
                raise ValueError("Choose between 1 and 10 summary sentences.")

            if context["input_mode"] == "text":
                source_text = context["text"].strip()
                if not source_text:
                    raise ValueError("Enter some text to summarize.")
                context["source_name"] = "Pasted text"
            elif context["input_mode"] == "file":
                upload = request.files.get("document")
                if not upload or not upload.filename:
                    raise ValueError("Choose a PDF or image to summarize.")
                context["source_name"] = Path(upload.filename).name
                source_text = extract_upload_text(upload)
            else:
                raise ValueError("Choose text or a file as your input.")

            context["summary"] = summarize_text(source_text, sentence_count)
            if not context["summary"]:
                raise ValueError("No text was available to summarize.")
        except pytesseract.TesseractNotFoundError:
            context["error"] = (
                "Image text recognition needs Tesseract OCR. Install Tesseract and restart the app."
            )
        except pytesseract.TesseractError:
            context["error"] = "Could not recognize text in this image. Try a clearer image."
        except ValueError as error:
            context["error"] = str(error)

    return render_template("index.html", **context)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
