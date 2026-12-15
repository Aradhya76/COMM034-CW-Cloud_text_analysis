import re
import sys
from collections import Counter
from statistics import mean, median, pstdev

Top_Words = 50
Top_Starts = 30
All_Analyses = ("words", "starts", "lengths")

stop_words = {
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you", "your", "yours",
    "yourself", "yourselves", "he", "him", "his", "himself", "she", "her", "hers", "herself",
    "it", "its", "itself", "they", "them", "their", "theirs", "themselves", "what", "which",
    "who", "whom", "this", "that", "these", "those", "am", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "having", "do", "does", "did", "doing", "a", "an",
    "the", "and", "but", "if", "or", "because", "as", "until", "while", "of", "at", "by",
    "for", "with", "about", "against", "between", "into", "through", "during", "before",
    "after", "above", "below", "to", "from", "up", "down", "in", "out", "on", "off", "over",
    "under", "again", "further", "then", "once", "here", "there", "when", "where", "why",
    "how", "all", "any", "both", "each", "few", "more", "most", "other", "some", "such", "no",
    "nor", "not", "only", "own", "same", "so", "than", "too", "very", "s", "t", "can", "will",
    "just", "don", "should", "now", }


# ---------------------------------------------------------------------------
# Reading and cleaning the book
# ---------------------------------------------------------------------------

def clean_book_text(book_text):
    """Remove the Project Gutenberg header/footer, lowercase the text and
    strip [Illustration] tags so they don't count as words."""
    start_index = book_text.find("*** START OF")
    if start_index != -1:
        book_text = book_text[book_text.find("\n", start_index) + 1:]
    end_index = book_text.find("*** END OF")
    if end_index != -1:
        book_text = book_text[:end_index]
    book_text = book_text.lower()
    return re.sub(r"\[illustration[^\]]*\]", " ", book_text)


def read_book_file(file_name):
    """Read a book from disk."""
    with open(file_name, "r", encoding="utf-8") as book_file:
        return clean_book_text(book_file.read())


def decode_text(file_bytes):
    """Turn uploaded file bytes into cleaned text."""
    return clean_book_text(file_bytes.decode("utf-8", errors="replace"))


def split_into_sentences(book_text):
    """Split text into sentences, each one a list of words."""
    # removed the dot from titles like mr. and dr. so they dont end sentences
    book_text = re.sub(r"\b(mr|mrs|ms|dr|st)\.", r"\1", book_text)

    sentence_list = []
    # splits the text into sentences at . ! or ?
    for sentence_text in re.split(r"[.?!]+\s*", book_text):
        sentence_words = re.findall(r"\b[a-z]+\b", sentence_text)
        if sentence_words:  # only if sentence_words is not empty
            sentence_list.append(sentence_words)
    return sentence_list




# Function 1 - Word Frequency Analysis


def count_word_frequency(book_text):
    # Splitting text into words based on a regular expression
    all_words = re.findall(r"\b[a-z]+\b", book_text)
    # filtering the words to remove stop words
    filtered_words = [word for word in all_words if word not in stop_words]

    # Counting the number of times each word appears
    word_counts = Counter(filtered_words)
    return {
        # top 50 words, most frequent first
        "top_words": word_counts.most_common(Top_Words),
        "total_words": len(all_words),
        "distinct_words": len(word_counts),
    }

# Function 2 - Sentence Start Words

def count_sentence_starts(book_text):
    # taking the first word of each sentence
    start_words = [sentence_words[0] for sentence_words in split_into_sentences(book_text)]

    # Counting sentence starting words
    frequency = Counter(start_words)
    return {"sentence_starts": frequency.most_common(Top_Starts)}



# Function 3 - Sentence Length Distribution


def calc_sentence_length_stats(book_text):
    sentence_lengths = [len(sentence_words) for sentence_words in split_into_sentences(book_text)]

    if not sentence_lengths:  # if no sentences are found
        return {"sentence_lengths": {
            "count": 0, "mean": 0, "median": 0, "stdev": 0, "min": 0, "max": 0,
        }}

    return {
        "sentence_lengths": {
            "count": len(sentence_lengths),
            "mean": round(mean(sentence_lengths), 2),
            "median": round(float(median(sentence_lengths)), 2),
            "stdev": round(pstdev(sentence_lengths), 2),
            "min": min(sentence_lengths),
            "max": max(sentence_lengths),
        }
    }

# 3 functions required

def word_freq_analysis(file_name):
    return count_word_frequency(read_book_file(file_name))


def sentence_start_words(file_name):
    return count_sentence_starts(read_book_file(file_name))


def sentence_length_dist(file_name):
    return calc_sentence_length_stats(read_book_file(file_name))


# main function used by the cloud function in A2 and A4

def analyse_text(book_text, chosen_analyses=All_Analyses):
    """Run any mix of "words", "starts" and "lengths" on already-cleaned text."""
    results = {}
    if "words" in chosen_analyses:
        results.update(count_word_frequency(book_text))
    if "starts" in chosen_analyses:
        results.update(count_sentence_starts(book_text))
    if "lengths" in chosen_analyses:
        results.update(calc_sentence_length_stats(book_text))
    return results


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 text_analysis.py <book.txt>")
        sys.exit(1)

    # Read the file once and then run all the analyses on it
    results = analyse_text(read_book_file(sys.argv[1]))

    print(f"Words: {results['total_words']:,} in total, "
          f"{results['distinct_words']:,} distinct non-stop words")
    print(f"\nTop {Top_Words} words:")
    print(", ".join(f"{word} ({count})" for word, count in results["top_words"]))
    print(f"\nTop {Top_Starts} sentence starts:")
    print(", ".join(f"{word} ({count})" for word, count in results["sentence_starts"]))

    stats = results["sentence_lengths"]
    print("\nSentence lengths:")
    print(f"  Sentences: {stats['count']:,}")
    print(f"  Mean: {stats['mean']}  Median: {stats['median']}  Std dev: {stats['stdev']}")
    print(f"  Shortest: {stats['min']}  Longest: {stats['max']}")