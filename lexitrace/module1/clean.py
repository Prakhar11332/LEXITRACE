"""Text normalization and lemmatization utilities using NLTK and spaCy."""

import re
import unicodedata

from nltk.tokenize import TreebankWordTokenizer
import spacy

_NLP = None
_TOKENIZER = TreebankWordTokenizer()

# Map curly/smart quotes and non-breaking spaces to standard ASCII characters.
_QUOTE_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u00a0": " ",
    }
)


def _get_spacy_model():
    """Load and cache the English spaCy model with parser/NER disabled for speed."""
    global _NLP
    if _NLP is None:
        # Only tagger + attribute_ruler + lemmatizer are needed for lemmatization.
        _NLP = spacy.load("en_core_web_sm", disable=["parser", "ner"])
    return _NLP


def normalize_formatting(text: str) -> str:
    """Fix ligatures, line-break hyphenation, smart quotes, and irregular whitespace."""
    if not text:
        return ""

    # Decompose PDF ligatures (e.g., 'ﬁ' -> 'fi', 'ﬀ' -> 'ff') before de-hyphenation.
    fixed = unicodedata.normalize("NFKC", text)
    # Rejoin words split across lines with a hyphen (e.g., "confi-\ndential").
    fixed = re.sub(r"([A-Za-z])-\s*\n\s*([A-Za-z])", r"\1\2", fixed)
    # Replace curly quotes and non-breaking spaces with clean ASCII equivalents.
    fixed = fixed.translate(_QUOTE_TRANSLATION)
    # Collapse repeated spaces, tabs, and newlines into single spaces.
    fixed = re.sub(r"\s+", " ", fixed).strip()
    return fixed


def _tokenize_with_nltk(text: str) -> list[str]:
    """Tokenize lowercase text with NLTK without requiring external corpus downloads."""
    return _TOKENIZER.tokenize(text)


def clean_text(text: str) -> str:
    """Return a normalized, lowercase, lemmatized string using NLTK and spaCy."""
    formatted = normalize_formatting(text)
    if not formatted:
        return ""

    # Lowercase first and split into word tokens with NLTK's Penn Treebank tokenizer.
    nltk_tokens = _tokenize_with_nltk(formatted.lower())
    # Drop tokens that contain only punctuation so spaCy focuses on words and numbers.
    word_tokens = [tok for tok in nltk_tokens if re.search(r"[a-z0-9]", tok)]
    if not word_tokens:
        return ""

    # Run spaCy on the joined tokens to assign POS tags and extract base lemmas.
    nlp = _get_spacy_model()
    doc = nlp(" ".join(word_tokens))

    lemmas = [
        token.lemma_.lower().strip()
        for token in doc
        if not token.is_punct and not token.is_space and token.lemma_.strip()
    ]
    return " ".join(lemmas)
