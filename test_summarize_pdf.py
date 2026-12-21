import unittest
from unittest.mock import patch
import weakref

from summarize_pdf import extract_pdf_text, summarize_text
import pymupdf
from pypdf.errors import PdfReadError


class SummarizeTextTests(unittest.TestCase):
    def test_selects_relevant_sentences_in_original_order(self):
        text = (
            "The report describes ocean research. "
            "A short note mentions the office schedule. "
            "Ocean research measures water temperature and ocean health."
        )

        summary = summarize_text(text, sentence_count=2)

        self.assertEqual(
            summary,
            "The report describes ocean research. "
            "Ocean research measures water temperature and ocean health.",
        )

    def test_handles_empty_and_common_word_only_text(self):
        self.assertEqual(summarize_text("   "), "")
        self.assertEqual(summarize_text("It is a test. It is fine.", 1), "It is a test.")

    def test_summary_contains_at_most_requested_number_of_sentences(self):
        self.assertEqual(summarize_text("First sentence. Second sentence.", 1), "First sentence.")

    def test_extract_pdf_text_uses_ocr_for_scanned_page(self):
        document = pymupdf.open()
        document.new_page()
        pdf_bytes = document.tobytes()
        document.close()

        with patch(
            "summarize_pdf.pytesseract.image_to_string",
            return_value="A scanned report describes ocean research.",
        ) as ocr:
            text = extract_pdf_text(pdf_bytes)

        self.assertEqual(text, "A scanned report describes ocean research.")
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
            with patch(
                "summarize_pdf.pytesseract.image_to_string",
                return_value="Scanned text.",
            ):
                text = extract_pdf_text(pdf_bytes)

        self.assertEqual(text, "Scanned text.\nScanned text.")

    def test_oversized_scanned_page_is_rejected_before_rendering(self):
        document = pymupdf.open()
        document.new_page(width=4000, height=4000)
        pdf_bytes = document.tobytes()
        document.close()

        with patch("summarize_pdf.pymupdf.Page.get_pixmap") as render_page:
            with self.assertRaisesRegex(PdfReadError, "maximum 25 megapixels"):
                extract_pdf_text(pdf_bytes)
            render_page.assert_not_called()


if __name__ == "__main__":
    unittest.main()
