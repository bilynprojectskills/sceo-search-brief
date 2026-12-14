"""Check that every quote the AI gives really appears in the source text.

If the AI invents or changes a quote, it is not evidence, so we do not trust it.
"""

# Curly quotes and long dashes are turned into plain ones before comparing,
# so a tiny typing difference does not count as a missing quote.
REPLACEMENTS = {
    "“": '"', "”": '"', "„": '"', "‘": "'", "’": "'",
    "–": "-", "—": "-",
}


def normalize(text):
    """Make text easy to compare: plain quote marks and dashes, lowercase, single spaces."""
    for fancy, plain in REPLACEMENTS.items():
        text = text.replace(fancy, plain)
    # " ".join(text.split()) also turns line breaks into single spaces
    return " ".join(text.lower().split())


def is_in_source(quote, source_text):
    """True if the quote appears in the source.

    If the AI shortened a quote with "..." we check each piece separately.
    """
    source = normalize(source_text)
    pieces = quote.replace("…", "...").split("...")
    pieces = [normalize(piece).strip(" .") for piece in pieces]
    pieces = [piece for piece in pieces if piece != ""]
    if len(pieces) == 0:
        return False
    for piece in pieces:
        if piece not in source:
            return False
    return True


class QuoteLog:
    """Remembers every quote we checked, so the brief can report the result."""

    def __init__(self):
        self.entries = []

    def check(self, where, quote, source_text):
        found = is_in_source(quote, source_text)
        self.entries.append({"where": where, "quote": quote, "found": found})
        return found

    def summary(self):
        found = sum(1 for entry in self.entries if entry["found"])
        return {
            "checked": len(self.entries),
            "found": found,
            "not_found": [entry for entry in self.entries if not entry["found"]],
        }


# Run this file on its own to test it:  python quote_checker.py
if __name__ == "__main__":
    source = "About the fit: The panty fits rather small.\nWash at 40°C (104°F) – max 800 rpm."
    tests = [
        "the panty fits rather small",               # different capital letter
        "Wash at 40°C (104°F) - max 800 rpm.",       # plain dash instead of long dash
        "About the fit: ... Wash at 40°C",           # shortened with ...
        "Wash at 60°C",                              # not in the source
    ]
    for quote in tests:
        print(f"{is_in_source(quote, source)!s:5}  {quote}")
