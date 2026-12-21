import io
import unittest
from unittest.mock import patch

from app import app
from PIL import Image
import pymupdf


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


def make_png():
    image_data = io.BytesIO()
    Image.new("RGB", (20, 20), color="white").save(image_data, format="PNG")
    return image_data.getvalue()


class WebAppTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_home_page_loads(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Get to the", response.data)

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
            "app.extract_image_text",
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
            "app.extract_image_text",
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
