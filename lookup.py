from concurrent.futures import ThreadPoolExecutor
import html
import re
import threading
from urllib.parse import quote

import requests
from deep_translator import GoogleTranslator, MyMemoryTranslator

DICTIONARY_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/{word}"
WIKTIONARY_URL = "https://en.wiktionary.org/api/rest_v1/page/definition/{word}"
PUNCTUATION = " \t\r\n.,!?;:\"'()[]{}<>"
USER_AGENT = {"User-Agent": "lookup-app/1.0"}

VERB_BEFORE = {
    "to", "will", "would", "can", "could", "shall", "should", "may", "might",
    "must", "do", "does", "did", "don't", "doesn't", "didn't", "please",
    "let's", "always", "never", "just", "i", "you", "we", "they",
}
NOUN_BEFORE = {
    "a", "an", "the", "this", "that", "these", "those", "my", "your", "his",
    "her", "its", "our", "their", "some", "many", "few", "no", "every", "each",
    "of", "for", "in", "on", "at", "with", "by", "from", "into", "about",
}
LINKING_VERBS = {
    "is", "are", "was", "were", "be", "been", "has", "have", "had", "can",
    "will", "would", "should", "could", "may", "might", "must",
}
SKIP_ADVERBS = {
    "now", "also", "just", "really", "still", "already", "often", "even",
    "soon", "always", "never", "almost", "only", "simply", "actually",
}

_thread_local = threading.local()
_def_cache = {}
_trans_cache = {}
_cache_lock = threading.Lock()


def _get_session():
    """Return a per-thread requests.Session for fast keep-alive connections."""
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update(USER_AGENT)
        _thread_local.session = session
    return session


def _strip_html(text):
    """Remove HTML/style tags from Wiktionary definition text."""
    text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    return " ".join(html.unescape(text).split())


def clean_word(text):
    """Strip surrounding whitespace and punctuation from an OCR word."""
    return text.strip(PUNCTUATION)


def guess_pos_hint(before_text, word, after_text):
    """Lightweight heuristic to guess the likely part of speech from context."""
    prev_tokens = re.findall(r"[A-Za-z']+", before_text.lower())
    next_tokens = re.findall(r"[A-Za-z']+", after_text.lower())
    # Skip intervening adverbs like "should now finish" when checking the previous cue.
    prev_word = prev_tokens[-1] if prev_tokens else ""
    if prev_word in SKIP_ADVERBS and len(prev_tokens) >= 2:
        prev_word = prev_tokens[-2]
    next_word = next_tokens[0] if next_tokens else ""

    if word.lower().endswith("ly") and len(word) > 3:
        return "adverb"
    if prev_word in VERB_BEFORE:
        return "verb"
    if prev_word in NOUN_BEFORE:
        return "noun"
    # "Press Alt+Q and click ..." -> imperative coordination implies verb.
    if prev_word == "and" and next_word in {"a", "an", "the", "it", "this", "that", "on"}:
        return "verb"
    # Word at the start of a sentence (e.g., "Press Alt+Q...") is often an imperative verb.
    if not prev_word and next_word and next_word not in LINKING_VERBS:
        return "verb"
    return ""


def _pick_wiktionary_entry(entries, pos_hint):
    """Choose the best matching Wiktionary entry for pos_hint."""
    ordered = list(entries)
    if pos_hint:
        preferred = [e for e in ordered if e.get("partOfSpeech", "").strip().lower() == pos_hint]
        if preferred:
            ordered = preferred

    for entry in ordered:
        part = entry.get("partOfSpeech", "").strip().capitalize()
        for item in entry.get("definitions", []):
            text = _strip_html(item.get("definition", ""))
            if text:
                return part, text
    return "", ""


def _definition_from_wiktionary(word, pos_hint):
    url = WIKTIONARY_URL.format(word=quote(word.lower(), safe=""))
    response = _get_session().get(url, timeout=4)
    if response.status_code == 404:
        return "", "", f"No English definition found for '{word}'."
    if not response.ok:
        return "", "", f"Dictionary error (HTTP {response.status_code})."

    data = response.json()
    part, text = _pick_wiktionary_entry(data.get("en", []), pos_hint)
    if text:
        return part, text, ""
    return "", "", f"No English definition found for '{word}'."


def _definition_from_free_dictionary(word, pos_hint):
    url = DICTIONARY_URL.format(word=quote(word.lower(), safe=""))
    response = _get_session().get(url, timeout=3)
    if response.status_code == 404:
        return "", "", f"No English definition found for '{word}'."
    if not response.ok:
        return "", "", f"Dictionary API error (HTTP {response.status_code})."

    data = response.json()
    meanings = data[0].get("meanings", [])
    if pos_hint:
        preferred = [m for m in meanings if m.get("partOfSpeech", "").strip().lower() == pos_hint]
        if preferred:
            meanings = preferred

    for meaning in meanings:
        definitions = meaning.get("definitions", [])
        if definitions and definitions[0].get("definition"):
            part = meaning.get("partOfSpeech", "").strip().capitalize()
            text = definitions[0]["definition"].strip()
            return part, text, ""

    return "", "", f"No English definition found for '{word}'."


def get_definition(word, pos_hint=""):
    """Return (part_of_speech, definition, error_message)."""
    cache_key = (word.lower(), pos_hint)
    with _cache_lock:
        if cache_key in _def_cache:
            return _def_cache[cache_key]

    errors = []

    try:
        part, definition, err = _definition_from_wiktionary(word, pos_hint)
        if definition or err.startswith("No English definition"):
            if definition:
                with _cache_lock:
                    _def_cache[cache_key] = (part, definition, "")
            return part, definition, err
        errors.append(err)
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        errors.append(str(exc))

    try:
        part, definition, err = _definition_from_free_dictionary(word, pos_hint)
        if definition:
            with _cache_lock:
                _def_cache[cache_key] = (part, definition, "")
            return part, definition, ""
        errors.append(err)
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        errors.append(str(exc))

    return "", "", f"Could not fetch definition: {errors[0]}"


def _build_marked_sentence(before_text, word, after_text):
    """Wrap the clicked word in <b>...</b> inside its surrounding sentence."""
    parts = []
    if before_text:
        parts.append(before_text)
    marked = f"<b>{word}</b>"
    if after_text:
        if after_text[0] in ".,!?;:)]}":
            parts.append(f"{marked}{after_text}")
        else:
            parts.append(marked)
            parts.append(after_text)
    else:
        parts.append(marked)
    return " ".join(parts)


def _clean_segment(text):
    """Decode HTML entities and strip stray tags from a translated segment."""
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def _parse_marked_translation(raw):
    """Split translated text into ([(text, is_highlighted), ...], highlighted_word)."""
    pieces = re.split(r"(<b[^>]*>.*?</b>)", raw, flags=re.IGNORECASE | re.DOTALL)
    segments = []
    highlighted = ""

    for piece in pieces:
        if not piece:
            continue
        match = re.match(r"^<b[^>]*>(.*?)</b>$", piece, flags=re.IGNORECASE | re.DOTALL)
        if match:
            text = " ".join(_clean_segment(match.group(1)).split())
            if text:
                segments.append((text, True))
                if not highlighted:
                    highlighted = text
        else:
            text = _clean_segment(piece)
            if text:
                segments.append((text, False))

    if not segments:
        cleaned = " ".join(_clean_segment(raw).split())
        if cleaned:
            return [(cleaned, False)], cleaned
    return segments, highlighted


def get_context_translation(before_text, word, after_text):
    """Return (segments, highlighted_word, error_message) translating word in context."""
    has_context = bool(before_text or after_text)
    query = _build_marked_sentence(before_text, word, after_text) if has_context else word
    cache_key = query

    with _cache_lock:
        if cache_key in _trans_cache:
            return _trans_cache[cache_key]

    errors = []
    for make_translator in (
        lambda: MyMemoryTranslator(source="en-US", target="ar-SA"),
        lambda: GoogleTranslator(source="en", target="ar"),
    ):
        try:
            raw = make_translator().translate(query)
            if not raw:
                continue
            segments, highlighted = _parse_marked_translation(raw)
            if segments:
                if not has_context:
                    full_text = " ".join(_clean_segment(raw).split())
                    segments = [(full_text, True)]
                    highlighted = full_text
                result = (segments, highlighted, "")
                with _cache_lock:
                    _trans_cache[cache_key] = result
                return result
        except Exception as exc:
            errors.append(str(exc))

    return [], "", f"Translation failed: {errors[0] if errors else 'empty result'}"


def lookup_word(raw_word, before_text="", after_text=""):
    """Look up contextual Arabic translation and matching English definition in parallel."""
    word = clean_word(raw_word)
    pos_hint = guess_pos_hint(before_text, word, after_text)

    with ThreadPoolExecutor(max_workers=2) as pool:
        def_future = pool.submit(get_definition, word, pos_hint)
        trans_future = pool.submit(get_context_translation, before_text, word, after_text)
        pos, definition, definition_error = def_future.result()
        segments, translation, translation_error = trans_future.result()

    return {
        "word": word,
        "pos": pos,
        "definition": definition,
        "definition_error": definition_error,
        "translation": translation,
        "context_segments": segments,
        "translation_error": translation_error,
    }
