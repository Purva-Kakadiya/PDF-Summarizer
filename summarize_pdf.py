"""Extract and summarize key points from text-based or scanned PDFs."""

import argparse
from array import array
import math
import re
import sys
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, Iterator, Union

from runtime_support import configure_runtime

configure_runtime()

import pymupdf
import pytesseract
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError


STOP_WORDS = {
    "a", "about", "after", "all", "also", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "between", "both",
    "but", "by", "can", "could", "did", "do", "does", "during", "each", "few",
    "for", "from", "further", "had", "has", "have", "he", "her", "here", "hers",
    "him", "his", "how", "i", "if", "in", "into", "is", "it", "its", "just",
    "may", "me", "might", "more", "most", "must", "my", "no", "nor", "not",
    "of", "off", "on", "once", "only", "or", "other", "our", "out", "over",
    "own", "same", "she", "should", "so", "some", "such", "than", "that",
    "the", "their", "them", "then", "there", "these", "they", "this", "those",
    "through", "to", "too", "under", "until", "up", "very", "was", "we", "were",
    "what", "when", "where", "which", "while", "who", "whom", "why", "will",
    "with", "would", "you", "your",
}
OCR_RENDER_SCALE = 2
MAX_IMAGE_PIXELS = 25_000_000
WORD_PATTERN = re.compile(r"\b[\w'-]+\b")


def _meaningful_words(sentence: str) -> Iterator[str]:
    for raw_word in WORD_PATTERN.findall(sentence):
        word = raw_word.lower()
        if len(word) > 2 and word not in STOP_WORDS:
            yield word


def extract_pdf_text(pdf_source: Union[Path, bytes, BinaryIO]) -> str:
    """Return PDF text, using OCR when a page has no selectable text."""
    if isinstance(pdf_source, Path):
        pdf_bytes = pdf_source.read_bytes()
    elif isinstance(pdf_source, bytes):
        pdf_bytes = pdf_source
    else:
        position = pdf_source.tell()
        pdf_source.seek(0)
        pdf_bytes = pdf_source.read()
        pdf_source.seek(position)

    reader = PdfReader(BytesIO(pdf_bytes))
    selectable_text = []
    pages_needing_ocr = []

    for index, page in enumerate(reader.pages):
        page_text = page.extract_text() or ""
        selectable_text.append(page_text.strip())
        if not page_text.strip():
            pages_needing_ocr.append(index)

    if not pages_needing_ocr:
        return "\n".join(text for text in selectable_text if text).strip()

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            for index in pages_needing_ocr:
                page = document[index]
                width = math.ceil(page.rect.width * OCR_RENDER_SCALE)
                height = math.ceil(page.rect.height * OCR_RENDER_SCALE)
                if width * height > MAX_IMAGE_PIXELS:
                    raise PdfReadError(
                        "PDF page is too large to OCR (maximum 25 megapixels)."
                    )

                rendered_page = page.get_pixmap(
                    matrix=pymupdf.Matrix(OCR_RENDER_SCALE, OCR_RENDER_SCALE),
                    alpha=False,
                )
                if rendered_page.width * rendered_page.height > MAX_IMAGE_PIXELS:
                    raise PdfReadError(
                        "PDF page is too large to OCR (maximum 25 megapixels)."
                    )
                with Image.frombuffer(
                    "RGB",
                    (rendered_page.width, rendered_page.height),
                    rendered_page.samples_mv,
                    "raw",
                    "RGB",
                    rendered_page.stride,
                    1,
                ) as image:
                    selectable_text[index] = pytesseract.image_to_string(image).strip()
                del image
                del rendered_page
    except (pymupdf.EmptyFileError, pymupdf.FileDataError, RuntimeError) as error:
        raise PdfReadError("Could not read PDF for OCR") from error

    return "\n".join(text for text in selectable_text if text).strip()


def summarize_text(text: str, sentence_count: int = 3) -> str:
    """Create an extractive summary by selecting the most informative sentences."""
    sentences = [
        re.sub(r"\s+", " ", part).strip()
        for part in re.split(r"(?<=[.!?])\s+", text.strip())
        if part.strip()
    ]
    if not sentences:
        return ""

    word_ids = {}
    frequencies = []
    token_ids = array("I")
    sentence_offsets = array("I")
    for sentence in sentences:
        sentence_offsets.append(len(token_ids))
        for word in _meaningful_words(sentence):
            word_id = word_ids.get(word)
            if word_id is None:
                word_id = len(frequencies)
                word_ids[word] = word_id
                frequencies.append(0)
            token_ids.append(word_id)
            frequencies[word_id] += 1
    sentence_offsets.append(len(token_ids))
    if not frequencies:
        return " ".join(sentences[:sentence_count])

    max_frequency = max(frequencies)
    scored_sentences = []
    for index, sentence in enumerate(sentences):
        start = sentence_offsets[index]
        end = sentence_offsets[index + 1]
        score = 0
        for token_index in range(start, end):
            score += frequencies[token_ids[token_index]] / max_frequency
        if end > start:
            score /= (end - start) ** 0.5
        scored_sentences.append((score, index, sentence))

    selected = sorted(
        scored_sentences,
        key=lambda item: (-item[0], item[1]),
    )[:sentence_count]
    return " ".join(sentence for _, _, sentence in sorted(selected, key=lambda item: item[1]))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract key points from a PDF and print a short summary."
    )
    parser.add_argument("pdf", type=Path, help="path to the PDF file")
    parser.add_argument(
        "-n", "--sentences", type=int, default=3,
        help="number of summary sentences (default: 3)",
    )
    args = parser.parse_args()

    if args.sentences < 1:
        parser.error("--sentences must be at least 1")
    if not args.pdf.is_file():
        print("Error: PDF file not found: {}".format(args.pdf), file=sys.stderr)
        return 1

    try:
        text = extract_pdf_text(args.pdf)
    except (FileNotDecryptedError, OSError, PdfReadError) as error:
        print("Error: could not read PDF: {}".format(error), file=sys.stderr)
        return 1
    except pytesseract.TesseractNotFoundError:
        print(
            "Error: OCR requires Tesseract. Install Tesseract OCR and make sure "
            "tesseract.exe is on your PATH.",
            file=sys.stderr,
        )
        return 1
    except pytesseract.TesseractError as error:
        print("Error: OCR could not read the PDF: {}".format(error), file=sys.stderr)
        return 1

    if not text:
        print(
            "No readable text found. The PDF may be blank or contain unreadable scanned pages.",
            file=sys.stderr,
        )
        return 1

    print(summarize_text(text, args.sentences))
    return 0


if __name__ == "__main__":
    sys.exit(main())
