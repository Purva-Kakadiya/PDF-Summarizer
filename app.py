"""Local web interface for summarizing text, PDFs, and images."""

from io import BytesIO
import logging
import math
import os
from pathlib import Path
import subprocess
import threading
import time
from typing import Optional
import urllib.request
import webbrowser

from runtime_support import configure_runtime

configure_runtime()

import pytesseract
from flask import Flask, jsonify, make_response, render_template, request, send_file
from PIL import Image, ImageOps, UnidentifiedImageError
import pymupdf

from summarize_pdf import summarize_text


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
LOCAL_HOST = "127.0.0.1"
LOCAL_PORT = 5000
LOCAL_URL = "http://{}:{}/".format(LOCAL_HOST, LOCAL_PORT)

SUPPORTED_IMAGE_FORMATS = {"BMP", "JPEG", "PNG", "TIFF", "WEBP"}
MAX_IMAGE_PIXELS = 25_000_000
OCR_RENDER_SCALE = 2


@app.get("/health")
def health():
    response = make_response("Briefly ready")
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Cache-Control"] = "no-store"
    return response


def _render_pdf_page_for_ocr(page: pymupdf.Page) -> pymupdf.Pixmap:
    width = math.ceil(page.rect.width * OCR_RENDER_SCALE)
    height = math.ceil(page.rect.height * OCR_RENDER_SCALE)
    if width * height > MAX_IMAGE_PIXELS:
        raise ValueError("A PDF page is too large to OCR (maximum 25 megapixels).")

    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(OCR_RENDER_SCALE, OCR_RENDER_SCALE),
        alpha=False,
    )
    if pixmap.width * pixmap.height > MAX_IMAGE_PIXELS:
        raise ValueError("A PDF page is too large to OCR (maximum 25 megapixels).")
    return pixmap


def _pixmap_to_image(pixmap: pymupdf.Pixmap) -> Image.Image:
    channels = pixmap.n - pixmap.alpha
    if channels == 3:
        mode = "RGBA" if pixmap.alpha else "RGB"
    elif channels == 1:
        mode = "LA" if pixmap.alpha else "L"
    else:
        raise ValueError("This image uses an unsupported color format.")
    return Image.frombuffer(
        mode,
        (pixmap.width, pixmap.height),
        pixmap.samples_mv,
        "raw",
        mode,
        pixmap.stride,
        1,
    )


def _run_image_ocr(image: Image.Image) -> str:
    if image.mode == "RGB":
        return pytesseract.image_to_string(image).strip()
    with image.convert("RGB") as rgb_image:
        return pytesseract.image_to_string(rgb_image).strip()


def extract_image_text(image_data: bytes) -> str:
    """Run local OCR on a supported image."""
    try:
        with Image.open(BytesIO(image_data)) as image:
            if image.format not in SUPPORTED_IMAGE_FORMATS:
                raise ValueError("Use a PNG, JPEG, TIFF, BMP, or WebP image.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("The image is too large to process (maximum 25 megapixels).")
            return _run_image_ocr(image)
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
                    rendered_page = _render_pdf_page_for_ocr(page)
                    with _pixmap_to_image(rendered_page) as image:
                        scanned_text = _run_image_ocr(image)
                    del image
                    del rendered_page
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
                    if image_info[2] * image_info[3] > MAX_IMAGE_PIXELS:
                        raise ValueError(
                            "An embedded image is too large to OCR (maximum 25 megapixels)."
                        )

                    try:
                        image = pymupdf.Pixmap(document, image_xref)
                        if image.n - image.alpha > 3:
                            image = pymupdf.Pixmap(pymupdf.csRGB, image)
                    except RuntimeError as error:
                        raise ValueError("Could not read an image embedded in this PDF.") from error

                    with _pixmap_to_image(image) as pil_image:
                        embedded_text = _run_image_ocr(pil_image)
                    del pil_image
                    del image
                    if embedded_text:
                        page_texts.append(embedded_text)
            return "\n".join(page_texts).strip()
    except (pymupdf.EmptyFileError, pymupdf.FileDataError, RuntimeError) as error:
        raise ValueError("Could not read this PDF. It may be damaged or password-protected.") from error


def extract_upload_text(upload) -> str:
    """Extract text from a PDF or image upload."""
    data = upload.read()
    return extract_upload_text_data(data, upload.filename)


def extract_upload_text_data(data: bytes, filename: str) -> str:
    """Extract text from the contents of a named PDF or image."""
    filename = Path(filename or "").name
    if not data:
        raise ValueError("The selected file is empty.")

    if filename.lower().endswith(".pdf"):
        text = extract_pdf_content(data)
        if not text:
            raise ValueError("No readable text found in this PDF. Check that its pages contain legible text.")
        return text

    return extract_image_text(data)


def _find_edge_executable() -> Optional[Path]:
    for environment_variable in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        install_root = os.environ.get(environment_variable)
        if not install_root:
            continue
        edge_executable = (
            Path(install_root) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        )
        if edge_executable.is_file():
            return edge_executable
    return None


def _open_briefly_window() -> None:
    edge_executable = _find_edge_executable()
    if edge_executable is not None:
        try:
            subprocess.Popen(
                [
                    str(edge_executable),
                    "--app={}".format(LOCAL_URL),
                    "--no-first-run",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            print("Opened Briefly in its own app window.")
            return
        except OSError as error:
            print("Could not open the Briefly app window: {}".format(error))

    if not webbrowser.open(LOCAL_URL):
        print("Open {} in your browser.".format(LOCAL_URL))


def _open_browser_when_ready() -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(50):
        try:
            with opener.open(LOCAL_URL, timeout=1) as response:
                if response.status == 200:
                    _open_briefly_window()
                    return
        except OSError:
            time.sleep(0.2)
    print("The web app did not become available. Check the startup messages.")


def _insert_ocr_text_layer(
    page: pymupdf.Page,
    image: Image.Image,
    target_rect: Optional[pymupdf.Rect] = None,
    transform: Optional[pymupdf.Matrix] = None,
    page_rotation: int = 0,
) -> None:
    """Insert invisible OCR words aligned to their original image boxes."""
    if image.mode == "RGB":
        data = pytesseract.image_to_data(
            image,
            output_type=pytesseract.Output.DICT,
        )
    else:
        with image.convert("RGB") as rgb_image:
            data = pytesseract.image_to_data(
                rgb_image,
                output_type=pytesseract.Output.DICT,
            )
    image_width, image_height = image.size
    if transform is None and target_rect is None:
        raise ValueError("An OCR text placement is required.")

    def image_point(x: float, y: float) -> pymupdf.Point:
        if transform is not None:
            return pymupdf.Point(x / image_width, y / image_height) * transform

        point = pymupdf.Point(
            target_rect.x0 + x * target_rect.width / image_width,
            target_rect.y0 + y * target_rect.height / image_height,
        )
        if page_rotation:
            point *= page.derotation_matrix
        return point

    font = pymupdf.Font("helv")
    font_height = font.ascender - font.descender
    if transform is not None:
        image_x_scale = math.hypot(transform.a, transform.b) / image_width
        image_y_scale = math.hypot(transform.c, transform.d) / image_height
        rotation = int(
            round(math.degrees(math.atan2(transform.b, transform.a)) / 90) * 90
        ) % 360
    else:
        image_x_scale = target_rect.width / image_width
        image_y_scale = target_rect.height / image_height
        rotation = page_rotation
    lines = {}

    for index, value in enumerate(data["text"]):
        word = value.strip()
        if not word or float(data["conf"][index]) < 0:
            continue

        left = int(data["left"][index])
        top = int(data["top"][index])
        width = int(data["width"][index])
        height = int(data["height"][index])
        if width <= 0 or height <= 0:
            continue
        line_key = (
            data["block_num"][index],
            data["par_num"][index],
            data["line_num"][index],
        )
        lines.setdefault(line_key, []).append((left, top, width, height, word))

    for words in lines.values():
        words.sort(key=lambda word: word[0])
        text = " ".join(word[4] for word in words)
        left = min(word[0] for word in words)
        top = min(word[1] for word in words)
        right = max(word[0] + word[2] for word in words)
        bottom = max(word[1] + word[3] for word in words)

        line_width = (right - left) * image_x_scale
        line_height = (bottom - top) * image_y_scale
        if line_width <= 0 or line_height <= 0:
            continue

        font_size = line_height / font_height
        natural_width = font.text_length(text, fontsize=font_size)
        if natural_width <= 0:
            continue

        baseline = image_point(
            left,
            top + (bottom - top) * font.ascender / font_height,
        )
        horizontal_scale = line_width / natural_width
        page.insert_text(
            baseline,
            text.encode("cp1252", "replace").decode("cp1252"),
            fontsize=font_size,
            fontname="helv",
            render_mode=3,
            rotate=rotation,
            morph=(baseline, pymupdf.Matrix(horizontal_scale, 0, 0, 1, 0, 0)),
            overlay=True,
        )


def create_searchable_pdf(upload_data: bytes, filename: str) -> bytes:
    """Create a visually unchanged PDF with selectable OCR text."""
    if filename.lower().endswith(".pdf"):
        try:
            with pymupdf.open(stream=upload_data, filetype="pdf") as document:
                if document.needs_pass:
                    raise ValueError("Password-protected PDFs cannot be OCRed.")

                for page in document:
                    if not page.get_text("text").strip():
                        pixmap = _render_pdf_page_for_ocr(page)
                        with _pixmap_to_image(pixmap) as image:
                            _insert_ocr_text_layer(
                                page,
                                image,
                                target_rect=page.rect,
                                page_rotation=page.rotation,
                            )
                        continue

                    seen_images = set()
                    for image_info in page.get_images(full=True):
                        image_xref = image_info[0]
                        if not image_xref or image_xref in seen_images:
                            continue
                        seen_images.add(image_xref)
                        if image_info[2] * image_info[3] > MAX_IMAGE_PIXELS:
                            raise ValueError(
                                "An embedded image is too large to OCR (maximum 25 megapixels)."
                            )

                        pixmap = pymupdf.Pixmap(document, image_xref)
                        if pixmap.width * pixmap.height > MAX_IMAGE_PIXELS:
                            raise ValueError(
                                "An embedded image is too large to OCR (maximum 25 megapixels)."
                            )
                        if pixmap.n - pixmap.alpha > 3:
                            pixmap = pymupdf.Pixmap(pymupdf.csRGB, pixmap)
                        with _pixmap_to_image(pixmap) as image:
                            for _, transform in page.get_image_rects(image_xref, transform=True):
                                _insert_ocr_text_layer(page, image, transform=transform)

                document.set_metadata(
                    {
                        "author": "",
                        "title": "",
                        "subject": "",
                        "keywords": "",
                        "creator": "",
                        "producer": "",
                        "creationDate": "",
                        "modDate": "",
                        "trapped": "",
                    }
                )
                document.del_xml_metadata()
                return document.tobytes(garbage=4, deflate=True)
        except (pymupdf.EmptyFileError, pymupdf.FileDataError, RuntimeError) as error:
            raise ValueError(
                "Could not read this PDF. It may be damaged or password-protected."
            ) from error

    try:
        with Image.open(BytesIO(upload_data)) as original:
            if original.format not in SUPPORTED_IMAGE_FORMATS:
                raise ValueError("Use a PNG, JPEG, TIFF, BMP, or WebP image.")
            image = ImageOps.exif_transpose(original)
            try:
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    raise ValueError("The image is too large to process (maximum 25 megapixels).")

                image_stream = BytesIO()
                image.save(image_stream, format="PNG", icc_profile=image.info.get("icc_profile"))
                with pymupdf.open() as document:
                    page = document.new_page(width=image.width, height=image.height)
                    page.insert_image(page.rect, stream=image_stream.getvalue())
                    _insert_ocr_text_layer(page, image, target_rect=page.rect)
                    return document.tobytes(garbage=4, deflate=True)
            finally:
                if image is not original:
                    image.close()
    except UnidentifiedImageError as error:
        raise ValueError("The uploaded file is not a readable image.") from error
    except OSError as error:
        raise ValueError("The uploaded image could not be read.") from error


def _uploaded_document():
    upload = request.files.get("document")
    if not upload or not upload.filename:
        raise ValueError("Choose a PDF or image to run OCR.")
    data = upload.read()
    if not data:
        raise ValueError("The selected file is empty.")
    return upload, data


@app.post("/ocr/text")
def ocr_text():
    try:
        upload, data = _uploaded_document()
        text = extract_upload_text_data(data, upload.filename)
        if not text:
            raise ValueError("No readable text found in this file.")
        return jsonify(text=text)
    except pytesseract.TesseractNotFoundError:
        return jsonify(error="The OCR engine is unavailable. Restart the app and try again."), 500
    except pytesseract.TesseractError:
        return jsonify(error="Could not recognize text. Try a clearer image or scan."), 500
    except ValueError as error:
        return jsonify(error=str(error)), 400


@app.post("/ocr/pdf")
def ocr_pdf():
    try:
        upload, data = _uploaded_document()
        searchable_pdf = create_searchable_pdf(data, upload.filename)
    except pytesseract.TesseractNotFoundError:
        return jsonify(error="The OCR engine is unavailable. Restart the app and try again."), 500
    except pytesseract.TesseractError:
        return jsonify(error="Could not recognize text. Try a clearer image or scan."), 500
    except ValueError as error:
        return jsonify(error=str(error)), 400

    filename = Path(upload.filename).stem + "-searchable.pdf"
    return send_file(
        BytesIO(searchable_pdf),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


@app.errorhandler(413)
def request_too_large(_error):
    if request.path.startswith("/ocr/"):
        return jsonify(error="The input is too large. Maximum upload/request size is 10 MB."), 413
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
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    if os.environ.get("BRIEFLY_STARTUP_WINDOW") != "1":
        threading.Thread(target=_open_browser_when_ready, daemon=True).start()
    app.run(host=LOCAL_HOST, port=LOCAL_PORT, debug=False)
