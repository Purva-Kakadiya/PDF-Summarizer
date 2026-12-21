"""Extract and summarize the key points from a text-based PDF."""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import BinaryIO, Union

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


def extract_pdf_text(pdf_source: Union[Path, BinaryIO]) -> str:
    """Return all selectable text from a PDF."""
    reader = PdfReader(str(pdf_source) if isinstance(pdf_source, Path) else pdf_source)
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


def summarize_text(text: str, sentence_count: int = 3) -> str:
    """Create an extractive summary by selecting the most informative sentences."""
    sentences = [
        re.sub(r"\s+", " ", part).strip()
        for part in re.split(r"(?<=[.!?])\s+", text.strip())
        if part.strip()
    ]
    if not sentences:
        return ""

    tokenized = [
        [
            word.lower()
            for word in re.findall(r"\b[\w'-]+\b", sentence)
            if len(word) > 2 and word.lower() not in STOP_WORDS
        ]
        for sentence in sentences
    ]
    frequencies = Counter(word for words in tokenized for word in words)
    if not frequencies:
        return " ".join(sentences[:sentence_count])

    max_frequency = max(frequencies.values())
    scored_sentences = []
    for index, words in enumerate(tokenized):
        score = sum(frequencies[word] / max_frequency for word in words)
        if words:
            score /= len(words) ** 0.5
        scored_sentences.append((score, index, sentences[index]))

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

    if not text:
        print(
            "No selectable text found. This PDF may be scanned; OCR is not supported.",
            file=sys.stderr,
        )
        return 1

    print(summarize_text(text, args.sentences))
    return 0


if __name__ == "__main__":
    sys.exit(main())
