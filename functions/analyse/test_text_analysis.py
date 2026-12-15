import os
import tempfile
import unittest

import text_analysis as ta


class TextAnalysisTests(unittest.TestCase):
    def test_gutenberg_header_and_footer_removed(self):
        cleaned_text = ta.clean_book_text("header\n*** START OF THE BOOK ***\nThe story.\n*** END OF THE BOOK ***\nlicence")
        self.assertEqual(cleaned_text.strip(), "the story.")

    def test_stop_words_removed(self):
        results = ta.count_word_frequency("the cat sat. the cat ran! a dog sat.")
        self.assertEqual(results["top_words"][:2], [("cat", 2), ("sat", 2)])
        self.assertNotIn("the", dict(results["top_words"]))

    def test_contractions_split_into_stop_words(self):
        results = ta.count_word_frequency("i don't know. it's fine.")
        self.assertEqual(dict(results["top_words"]), {"know": 1, "fine": 1})

    def test_titles_do_not_end_sentences(self):
        self.assertEqual(len(ta.split_into_sentences("mr. holmes met dr. watson. they talked.")), 2)

    def test_sentence_start_words(self):
        results = ta.count_sentence_starts("the end. the start! a dog?")
        self.assertEqual(results["sentence_starts"][0], ("the", 2))

    def test_sentence_length_statistics(self):
        length_stats = ta.calc_sentence_length_stats("one two. one two three four.")["sentence_lengths"]
        self.assertEqual((length_stats["mean"], length_stats["median"], length_stats["stdev"]), (3.0, 3.0, 1.0))

    def test_empty_text(self):
        self.assertEqual(ta.calc_sentence_length_stats("")["sentence_lengths"]["count"], 0)

    def test_functions_take_a_file_name(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as test_file:
            test_file.write("Watson ran. Watson hid.")
        try:
            self.assertEqual(ta.word_freq_analysis(test_file.name)["top_words"][0], ("watson", 2))
            self.assertEqual(ta.sentence_start_words(test_file.name)["sentence_starts"][0], ("watson", 2))
            self.assertEqual(ta.sentence_length_dist(test_file.name)["sentence_lengths"]["count"], 2)
        finally:
            os.remove(test_file.name)


if __name__ == "__main__":
    unittest.main()
