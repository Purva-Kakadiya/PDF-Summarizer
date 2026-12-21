import io
from pathlib import Path
import tempfile
import unittest
import weakref
from unittest.mock import MagicMock, patch

from app import (
    LOCAL_URL,
    _open_browser_when_ready,
    _open_briefly_window,
    app,
    extract_image_text,
    extract_pdf_content,
)
from PIL import Image
import pymupdf
import pytesseract


def make_pdf(text=None, embedded_image=None):
    document = pymupdf.open()
    page = document.new_page()
    if text:
        page.insert_text((72, 72), text)
    if embedded_image:
        page.insert_image(
            pymupdf.Rect(72, 100, 272, 250),
            stream=embedded_image,
        )
    return document.tobytes()


def make_png(width=20, height=20):
    image_data = io.BytesIO()
    Image.new("RGB", (width, height), color="white").save(image_data, format="PNG")
    return image_data.getvalue()


def make_ocr_words_data(words):
    return {
        "text": [word[0] for word in words],
        "conf": ["95"] * len(words),
        "left": [word[1] for word in words],
        "top": [word[2] for word in words],
        "width": [word[3] for word in words],
        "height": [word[4] for word in words],
        "block_num": [1] * len(words),
        "par_num": [1] * len(words),
        "line_num": [1] * len(words),
    }


def make_ocr_data(text):
    return make_ocr_words_data([(text, 20, 20, 50, 12)])


class WebAppTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_home_page_loads(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Get to the", response.data)
        self.assertIn(b"Automatic OCR", response.data)

    def test_health_endpoint_only_exposes_startup_status(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "Briefly ready")
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_browser_opens_after_local_server_is_ready(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        opener = MagicMock()
        opener.open.side_effect = [OSError("Not ready"), response]

        with patch("app.urllib.request.build_opener", return_value=opener):
            with patch("app._find_edge_executable", return_value=None):
                with patch("app.webbrowser.open", return_value=True) as open_browser:
                    with patch("app.time.sleep") as sleep:
                        _open_browser_when_ready()

        self.assertEqual(opener.open.call_count, 2)
        sleep.assert_called_once_with(0.2)
        open_browser.assert_called_once_with(LOCAL_URL)

    def test_opens_edge_in_standalone_briefly_app_mode(self):
        edge_executable = Path(
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        )
        with patch("app._find_edge_executable", return_value=edge_executable):
            with patch("app.subprocess.Popen") as start_edge:
                with patch("app.webbrowser.open") as open_default_browser:
                    _open_briefly_window()

        self.assertEqual(
            start_edge.call_args.args[0],
            [
                str(edge_executable),
                "--app={}".format(LOCAL_URL),
                "--no-first-run",
            ],
        )
        open_default_browser.assert_not_called()

    def test_ocr_temp_files_use_private_directory_and_are_cleaned_up(self):
        private_temp_directory = Path(tempfile.gettempdir())
        self.assertEqual(private_temp_directory.name, "pdf-summarizer")

        with pytesseract.pytesseract.save(Image.new("RGB", (2, 2))) as (
            temp_name,
            input_filename,
        ):
            self.assertEqual(Path(input_filename).parent, private_temp_directory)
            self.assertTrue(Path(input_filename).is_file())

        self.assertFalse(Path(temp_name).exists())
        self.assertFalse(Path(input_filename).exists())

    def test_ocr_only_endpoint_returns_text_without_summarizing(self):
        with patch(
            "app.extract_upload_text_data",
            return_value="Recognized text remains selectable.",
        ) as extract:
            response = self.client.post(
                "/ocr/text",
                data={"document": (io.BytesIO(make_png()), "notes.png")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"text": "Recognized text remains selectable."},
        )
        extract.assert_called_once()

    def test_rgb_image_ocr_does_not_make_an_extra_copy(self):
        with patch(
            "app.pytesseract.image_to_string",
            return_value="Recognized text.",
        ) as ocr:
            with patch("app.Image.Image.convert") as convert:
                self.assertEqual(extract_image_text(make_png()), "Recognized text.")

        convert.assert_not_called()
        self.assertEqual(ocr.call_args.args[0].mode, "RGB")

    def test_pdf_page_ocr_uses_pixmap_buffer_without_png_roundtrip(self):
        with patch(
            "app.pytesseract.image_to_string",
            return_value="Scanned page text.",
        ) as ocr:
            with patch("app.pymupdf.Pixmap.tobytes", side_effect=AssertionError):
                self.assertEqual(
                    extract_pdf_content(make_pdf()),
                    "Scanned page text.",
                )

        ocr.assert_called_once()

    def test_scanned_page_pixmap_is_released_before_rendering_next_page(self):
        document = pymupdf.open()
        document.new_page(width=20, height=20)
        document.new_page(width=20, height=20)
        pdf_bytes = document.tobytes()
        document.close()

        original_get_pixmap = pymupdf.Page.get_pixmap
        previous_pixmap = []

        def track_pixmap(page, *args, **kwargs):
            if previous_pixmap:
                self.assertIsNone(previous_pixmap[0]())
            pixmap = original_get_pixmap(page, *args, **kwargs)
            previous_pixmap[:] = [weakref.ref(pixmap)]
            return pixmap

        with patch.object(pymupdf.Page, "get_pixmap", track_pixmap):
            with patch("app.pytesseract.image_to_string", return_value="Scanned text."):
                self.assertEqual(
                    extract_pdf_content(pdf_bytes),
                    "Scanned text.\nScanned text.",
                )

    def test_oversized_pdf_page_is_rejected_before_rendering(self):
        document = pymupdf.open()
        document.new_page(width=4000, height=4000)
        source_pdf = document.tobytes()
        document.close()

        with patch("app.pymupdf.Page.get_pixmap") as render_page:
            with self.assertRaisesRegex(ValueError, "maximum 25 megapixels"):
                extract_pdf_content(source_pdf)
            render_page.assert_not_called()

    def test_searchable_pdf_adds_invisible_text_without_changing_page_appearance(self):
        source_pdf = make_pdf()
        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_data("Recognized OCR text"),
        ) as ocr:
            response = self.client.post(
                "/ocr/pdf",
                data={
                    "document": (io.BytesIO(source_pdf), "scanned.pdf"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn("scanned-searchable.pdf", response.headers["Content-Disposition"])
        with pymupdf.open(stream=source_pdf, filetype="pdf") as original:
            with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
                self.assertIn("Recognized OCR text", searchable[0].get_text())
                text_span = next(
                    span
                    for block in searchable[0].get_text("dict")["blocks"]
                    for line in block.get("lines", [])
                    for span in line["spans"]
                )
                self.assertAlmostEqual(
                    text_span["bbox"][3] - text_span["bbox"][1],
                    6,
                    delta=0.1,
                )
                self.assertEqual(
                    original[0].get_pixmap().samples,
                    searchable[0].get_pixmap().samples,
                )
        ocr.assert_called_once()

    def test_searchable_pdf_removes_private_document_metadata(self):
        document = pymupdf.open()
        document.new_page()
        document.set_metadata(
            {
                "author": "Private Author",
                "title": "Private title",
                "subject": "Confidential",
                "keywords": "internal",
                "creator": "Private creator",
                "producer": "Private producer",
                "creationDate": "D:20260101000000",
                "modDate": "D:20260101000000",
                "trapped": "",
            }
        )
        document.set_xml_metadata(
            '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
            'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Private title</dc:title>"
            "</rdf:Description></rdf:RDF></x:xmpmeta>"
        )
        source_pdf = document.tobytes()
        document.close()

        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_data("Private content"),
        ):
            response = self.client.post(
                "/ocr/pdf",
                data={"document": (io.BytesIO(source_pdf), "private.pdf")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
            for key in (
                "author",
                "title",
                "subject",
                "keywords",
                "creator",
                "producer",
                "creationDate",
                "modDate",
                "trapped",
            ):
                self.assertFalse(searchable.metadata[key])
            self.assertEqual(searchable.get_xml_metadata(), "")

    def test_searchable_pdf_handles_rotated_scanned_page(self):
        document = pymupdf.open()
        page = document.new_page(width=200, height=100)
        page.set_rotation(90)
        source_pdf = document.tobytes()
        document.close()

        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_data("Rotated OCR text"),
        ):
            response = self.client.post(
                "/ocr/pdf",
                data={"document": (io.BytesIO(source_pdf), "rotated.pdf")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        with pymupdf.open(stream=source_pdf, filetype="pdf") as original:
            with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
                self.assertIn("Rotated OCR text", searchable[0].get_text())
                self.assertEqual(
                    original[0].get_pixmap().samples,
                    searchable[0].get_pixmap().samples,
                )

    def test_searchable_pdf_adds_text_for_embedded_images(self):
        source_pdf = make_pdf(
            text="Selectable page text.",
            embedded_image=make_png(200, 100),
        )
        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_data("Embedded chart text"),
        ) as ocr:
            response = self.client.post(
                "/ocr/pdf",
                data={"document": (io.BytesIO(source_pdf), "mixed.pdf")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        with pymupdf.open(stream=source_pdf, filetype="pdf") as original:
            with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
                self.assertIn("Selectable page text.", searchable[0].get_text())
                self.assertIn("Embedded chart text", searchable[0].get_text())
                self.assertEqual(
                    original[0].get_pixmap().samples,
                    searchable[0].get_pixmap().samples,
                )
        ocr.assert_called_once()

    def test_searchable_pdf_preserves_scanned_image_resolution(self):
        source_pdf = make_pdf(embedded_image=make_png(240, 120))
        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_data("Scanned image text"),
        ):
            response = self.client.post(
                "/ocr/pdf",
                data={"document": (io.BytesIO(source_pdf), "scan.pdf")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        with pymupdf.open(stream=source_pdf, filetype="pdf") as original:
            with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
                self.assertEqual(searchable[0].rect, original[0].rect)
                original_xref = original[0].get_images(full=True)[0][0]
                searchable_xref = searchable[0].get_images(full=True)[0][0]
                original_image = pymupdf.Pixmap(original, original_xref)
                searchable_image = pymupdf.Pixmap(searchable, searchable_xref)
                self.assertEqual(
                    (searchable_image.width, searchable_image.height),
                    (original_image.width, original_image.height),
                )

    def test_searchable_pdf_word_highlights_match_original_image_boxes(self):
        source_image = make_png(200, 100)
        ocr_words = [
            ("Ocean", 20, 30, 40, 15),
            ("research", 80, 30, 60, 15),
        ]
        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_words_data(ocr_words),
        ):
            response = self.client.post(
                "/ocr/pdf",
                data={"document": (io.BytesIO(source_image), "notes.png")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
            text_span = next(
                span
                for block in searchable[0].get_text("dict")["blocks"]
                if block["type"] == 0
                for line in block["lines"]
                for span in line["spans"]
            )
            expected_box = (20, 30, 140, 45)
            for actual, expected in zip(text_span["bbox"], expected_box):
                self.assertAlmostEqual(actual, expected, delta=0.1)
            self.assertIn("Ocean research", searchable[0].get_text("text"))

    def test_image_searchable_pdf_preserves_image_and_adds_text_layer(self):
        source_image = make_png(200, 100)
        with patch(
            "app.pytesseract.image_to_data",
            return_value=make_ocr_data("Image OCR text"),
        ):
            response = self.client.post(
                "/ocr/pdf",
                data={"document": (io.BytesIO(source_image), "notes.png")},
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        with pymupdf.open(stream=response.data, filetype="pdf") as searchable:
            self.assertIn("Image OCR text", searchable[0].get_text())
            with Image.open(io.BytesIO(source_image)) as original_image:
                self.assertEqual(
                    (searchable[0].rect.width, searchable[0].rect.height),
                    original_image.size,
                )
                image_xref = searchable[0].get_images(full=True)[0][0]
                searchable_image = pymupdf.Pixmap(searchable, image_xref)
                self.assertEqual(
                    (searchable_image.width, searchable_image.height),
                    original_image.size,
                )
                pixmap = searchable[0].get_pixmap()
                rendered_image = Image.frombytes(
                    "RGB",
                    (pixmap.width, pixmap.height),
                    pixmap.samples,
                )
                self.assertEqual(
                    original_image.convert("RGB").tobytes(),
                    rendered_image.tobytes(),
                )

    def test_text_submission_renders_summary(self):
        response = self.client.post(
            "/",
            data={
                "input_mode": "text",
                "text": (
                    "Ocean research measures water temperature and ocean health. "
                    "The findings help scientists protect marine life."
                ),
                "sentence_count": "2",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"YOUR SUMMARY", response.data)
        self.assertIn(b"Ocean research measures", response.data)

    def test_empty_text_shows_validation_message(self):
        response = self.client.post(
            "/",
            data={"input_mode": "text", "text": " ", "sentence_count": "3"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Enter some text to summarize.", response.data)

    def test_unreadable_image_shows_validation_message(self):
        response = self.client.post(
            "/",
            data={
                "input_mode": "file",
                "sentence_count": "3",
                "document": (io.BytesIO(b"not an image"), "notes.png"),
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"not a readable image", response.data)

    def test_pdf_upload_renders_summary(self):
        response = self.client.post(
            "/",
            data={
                "input_mode": "file",
                "sentence_count": "3",
                "document": (
                    io.BytesIO(make_pdf(text="Ocean research measures water temperature and ocean health.")),
                    "report.pdf",
                ),
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"YOUR SUMMARY", response.data)
        self.assertIn(b"Ocean research measures", response.data)

    def test_image_upload_uses_ocr_and_renders_summary(self):
        with patch(
            "app.pytesseract.image_to_string",
            return_value="Ocean research measures water temperature and ocean health.",
        ):
            response = self.client.post(
                "/",
                data={
                    "input_mode": "file",
                    "sentence_count": "3",
                    "document": (io.BytesIO(make_png()), "notes.png"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"YOUR SUMMARY", response.data)
        self.assertIn(b"Ocean research measures", response.data)

    def test_scanned_pdf_page_uses_ocr(self):
        with patch(
            "app.pytesseract.image_to_string",
            return_value="A scanned report describes ocean research and marine health.",
        ) as ocr:
            response = self.client.post(
                "/",
                data={
                    "input_mode": "file",
                    "sentence_count": "3",
                    "document": (io.BytesIO(make_pdf()), "scanned.pdf"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"YOUR SUMMARY", response.data)
        self.assertIn(b"scanned report describes ocean research", response.data)
        ocr.assert_called_once()

    def test_pdf_embedded_image_is_ocrd_alongside_selectable_text(self):
        with patch(
            "app.pytesseract.image_to_string",
            return_value="The chart shows ocean depth and temperature.",
        ) as ocr:
            response = self.client.post(
                "/",
                data={
                    "input_mode": "file",
                    "sentence_count": "10",
                    "document": (
                        io.BytesIO(make_pdf(
                            text="Ocean research measures water temperature.",
                            embedded_image=make_png(),
                        )),
                        "mixed.pdf",
                    ),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Ocean research measures water temperature.", response.data)
        self.assertIn(b"chart shows ocean depth and temperature", response.data)
        ocr.assert_called_once()


if __name__ == "__main__":
    unittest.main()
