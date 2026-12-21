import unittest

from summarize_pdf import summarize_text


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


if __name__ == "__main__":
    unittest.main()
