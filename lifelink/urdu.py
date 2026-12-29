"""The Urdu version of the pages.

The templates stay in English. When a visitor chose Urdu, translate_page() goes through the
finished page and replaces every text that is in urdu_words.py. A text that is not in there
stays in English. urdu.js does the same for texts that JavaScript adds later.
"""
import re
from html import escape, unescape

from .urdu_words import PATTERNS, WORDS

COMPILED = [(re.compile(pattern), urdu) for pattern, urdu in PATTERNS]

# In a line that runs from right to left, "O-" would be shown as "-O". Invisible marks
# around it keep blood groups, request numbers, dates and phone numbers in their own order.
KEEP_ORDER = re.compile(r"(?<![\w+-])((?:AB|A|B|O)[+-](?![\w+-])|#\d+"
                        r"|\d{1,2} [A-Z][a-z]{2} \d{4}(?:, \d\d:\d\d)?|\+?\d[\d -]{6,}\d)")

# Attributes with text that people see or hear
ATTRIBUTES = ("aria-label|placeholder|data-tip|data-confirm|data-label|data-fallback|label")
PIECES = re.compile(
    r"(?P<skip><(?P<tag>script|style)\b.*?</(?P=tag)>|<option>[^<]*|<!--.*?-->)"
    rf'|(?P<before>\s(?:{ATTRIBUTES})=)"(?P<value>[^"]*)"'
    r"|(?<=>)(?P<text>[^<]+)", re.S)


def translate(text):
    """One text in Urdu, or the same text when there is no translation."""
    plain = " ".join(text.split())
    if not plain:
        return text
    urdu = WORDS.get(plain)
    if urdu is None:
        urdu = plain
        for pattern, sentence in COMPILED:
            found = pattern.fullmatch(plain)
            if found:
                # The parts in the middle may have a translation too, such as a city
                urdu = sentence.format(*[translate(part or "") for part in found.groups()])
                break
    urdu = KEEP_ORDER.sub("\u2066\\1\u2069", urdu) if "\u2066" not in urdu else urdu
    # Keep the spaces around it, because words in bold may follow
    start = text[:len(text) - len(text.lstrip())]
    return start + urdu + text[len(text.rstrip()):]


def translate_page(html):
    """A whole page in Urdu."""
    def replace(match):
        if match["skip"]:
            return match[0]  # code, or an option whose text is what the form sends
        if match["text"] is not None:
            return escape(translate(unescape(match["text"])), quote=False)
        return f'{match["before"]}"{escape(translate(unescape(match["value"])))}"'

    # The landing page is drawn for left to right, so there only the texts change direction
    direction = "ltr" if '<body class="story' in html else "rtl"
    html = html.replace('<html lang="en">', f'<html lang="ur" dir="{direction}">', 1)
    return PIECES.sub(replace, html)
