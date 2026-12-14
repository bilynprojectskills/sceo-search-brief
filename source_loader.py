"""Load, inspect, clean and select the source for the search brief.

Steps in this file:
1. Load the product page text and the customer questions.
2. Clean the text (remove empty lines and extra spaces).
3. Split the page into sections (every section starts with "## ").
4. Select the sections the AI needs, and leave out the rest.
"""

from datetime import datetime
from pathlib import Path

# Sections we do NOT send to the AI, and why.
# Recommended products describe OTHER products, so the AI could mix up their facts.
EXCLUDED_SECTIONS = {
    "Recommended products shown on the page": "describes other products (other prices and absorbency)",
    "From the community": "photo captions only, no product facts",
}

# If the cleaned page has fewer words than this, we treat it as "no usable text".
MIN_WORDS = 50


class SourceError(Exception):
    """A problem with the source files (missing, empty, or no usable text)."""


def load_text_file(path):
    """Read a text file and return its content. Stop with a clear message if it is missing."""
    file_path = Path(path)
    if not file_path.exists():
        raise SourceError(f"Source file not found: {file_path}. Check the file name and the data/ folder.")
    return file_path.read_text(encoding="utf-8")


def clean_text(text):
    """Remove empty lines and repeated spaces from the text."""
    clean_lines = []
    for line in text.splitlines():
        # " ".join(line.split()) turns "a   b " into "a b"
        line = " ".join(line.split())
        if line != "":
            clean_lines.append(line)
    return "\n".join(clean_lines)


def split_into_sections(text):
    """Split the page into a header and a list of sections.

    The header is everything before the first "## " line (source link, date, notes).
    Each section is a dictionary: {"name": ..., "text": ...}.
    """
    header_lines = []
    sections = []
    current = None  # the section we are filling right now

    for line in text.splitlines():
        if line.startswith("## "):
            # A new section starts here
            current = {"name": line[3:].strip(), "lines": []}
            sections.append(current)
        elif current is None:
            header_lines.append(line)
        else:
            current["lines"].append(line)

    # Turn each list of lines into one block of text
    for section in sections:
        section["text"] = "\n".join(section.pop("lines"))

    return "\n".join(header_lines), sections


def base_name(section_name):
    """Remove the "[translated from German]" tag so names can be compared."""
    return section_name.replace("[translated from German]", "").strip()


def select_context(sections):
    """Keep the sections the AI needs. Return (kept_sections, skipped_list)."""
    kept = []
    skipped = []
    for section in sections:
        name = base_name(section["name"])
        if name in EXCLUDED_SECTIONS:
            skipped.append((section["name"], EXCLUDED_SECTIONS[name]))
        else:
            kept.append(section)
    return kept, skipped


def build_context_text(header, kept_sections):
    """Put the header and the kept sections back together as one text for the prompt."""
    parts = [header]
    for section in kept_sections:
        parts.append(f"## {section['name']}\n{section['text']}")
    return "\n\n".join(parts)


def load_questions(path):
    """Read the questions file. Skip empty lines and lines starting with #."""
    text = load_text_file(path)
    questions = []
    for line in text.splitlines():
        line = line.strip()
        if line != "" and not line.startswith("#"):
            questions.append(line)
    if len(questions) == 0:
        raise SourceError(f"No questions found in {path}. Add one question per line.")
    return questions


def count_words(text):
    return len(text.split())


def estimate_tokens(text):
    """Rough estimate: about 4 characters per token."""
    return len(text) // 4


def get_header_value(header, label):
    """Find a line like "Source: https://..." in the header and return the part after the colon."""
    for line in header.splitlines():
        if line.startswith(label + ":"):
            return line[len(label) + 1:].strip()
    return "unknown"


def add_header_if_missing(text, source_label):
    """Pasted text has no "Source:" lines or "## " sections. Add simple ones, so the app can read it."""
    lines = text.splitlines()
    has_header = any(line.startswith("Source:") for line in lines[:10])
    has_sections = any(line.startswith("## ") for line in lines)
    if has_header and has_sections:
        return text

    parts = []
    if not has_header:
        first_line = next((line.strip() for line in lines if line.strip()), "unknown")
        parts.append(f"Source: {source_label}")
        parts.append(f"Product: {first_line[:80]}")
        parts.append(f"Captured: {datetime.now():%d %B %Y, %H:%M}, pasted by the user")
        parts.append("")
    if not has_sections:
        parts.append("## Page text")
    parts.append(text)
    return "\n".join(parts)


def prepare_context(raw_text, source_label):
    """Clean the source text, split it into sections and select the context.

    raw_text can come from a file, a web link or a paste. Returns (context, report).
    """
    cleaned = clean_text(add_header_if_missing(raw_text, source_label))

    # The header lines are not page content, so count only the words in the sections
    header, sections = split_into_sections(cleaned)
    page_words = sum(count_words(section["text"]) for section in sections)
    if page_words < MIN_WORDS:
        raise SourceError(
            f"The source has no usable text ({page_words} words of page text after cleaning). "
            "Add the product page text and try again."
        )

    kept, skipped = select_context(sections)
    context = build_context_text(header, kept)
    report = {
        "source_file": source_label,
        "source_url": get_header_value(header, "Source"),
        "product": get_header_value(header, "Product"),
        "captured": get_header_value(header, "Captured"),
        "raw_words": count_words(raw_text),
        "clean_words": count_words(cleaned),
        "sections_total": len(sections),
        "sections_kept": [s["name"] for s in kept],
        "sections_skipped": skipped,
        "context_words": count_words(context),
        "context_tokens_estimate": estimate_tokens(context),
    }
    return context, report


def prepare_source(page_path, questions_path=None, questions=None):
    """Load a source FILE, prepare the context, and load the questions.

    The questions come from a file (questions_path) or are given directly (questions).
    """
    raw_text = load_text_file(page_path)
    context, report = prepare_context(raw_text, str(page_path))
    if questions is None:
        questions = load_questions(questions_path)
    report["questions"] = len(questions)
    return context, questions, report


def print_report(report):
    """Show the inspection report in a readable way."""
    print("SOURCE INSPECTION")
    print(f"  File: {report['source_file']}")
    print(f"  Words: {report['raw_words']} raw -> {report['clean_words']} after cleaning")
    print(f"  Sections: {report['sections_total']} found, {len(report['sections_kept'])} kept")
    for name, reason in report["sections_skipped"]:
        print(f"  Skipped: '{name}' ({reason})")
    print(f"  Context sent to the AI: {report['context_words']} words, "
          f"about {report['context_tokens_estimate']} tokens")
    print(f"  Customer questions: {report['questions']}")


# Run this file on its own to test it:  python source_loader.py
if __name__ == "__main__":
    try:
        context, questions, report = prepare_source("data/product_page_en.txt", "data/customer_questions.txt")
        print_report(report)
        print("\nFirst question:", questions[0])
    except SourceError as error:
        print(f"Error: {error}")
