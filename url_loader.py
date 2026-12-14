"""Fetch one product page from a web link and turn it into source text.

The result has the same format as data/product_page_en.txt:
a few header lines (Source, Product, Captured...), then sections that start with "## ".
So the rest of the app works the same for a saved file and for a web link.

Steps:
1. Fetch the page (one request, no crawling of other pages).
2. Read the structured product data (schema.org JSON-LD) that many shops add for search engines.
3. Remove menus, footers, scripts and other parts that are not page content.
4. Turn headings into "## " sections and keep the text under them.
"""

import json
import sys
from datetime import datetime

import ssl_fix  # noqa: F401  (must come before requests: fixes a broken SSL_CERT_FILE setting)
import requests
from bs4 import BeautifulSoup

from source_loader import SourceError

TIMEOUT_SECONDS = 20

# A normal browser name, so shops send the same page a visitor sees
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en;q=0.9",
}

# Parts of a web page that are not product content
REMOVE_TAGS = ["script", "style", "noscript", "svg", "iframe", "header", "nav", "footer", "form", "button"]

# Tags that hold readable text
TEXT_TAGS = ["h1", "h2", "h3", "h4", "p", "li", "dt", "dd", "td", "th", "summary", "blockquote"]

def fetch_html(url):
    """Download the page. Stop with a clear message if it fails or the shop blocks us."""
    if not url.startswith(("http://", "https://")):
        raise SourceError("Please enter a full web link that starts with https://")
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT_SECONDS)
    except requests.exceptions.Timeout:
        raise SourceError(f"The page did not answer within {TIMEOUT_SECONDS} seconds.")
    except requests.exceptions.RequestException:
        raise SourceError("Could not open the link. Check the address and your internet connection.")

    status = response.status_code
    if status == 429:
        # "Too many requests": a temporary limit. The shop may say how long to wait.
        wait = response.headers.get("Retry-After", "about 30")
        raise SourceError(
            f"The shop is limiting requests right now (status 429, too many requests). "
            f"Wait {wait} seconds and click Fetch once more, or paste the page text instead."
        )
    if status in (401, 403):
        raise SourceError(
            f"This shop blocks automatic fetching (status {status}). "
            "Paste the page text instead, or use the saved example."
        )
    if status == 503:
        raise SourceError(
            "The shop is unavailable or blocks automatic fetching (status 503). "
            "Try again later, or paste the page text instead."
        )
    if status != 200:
        raise SourceError(f"The page could not be loaded (status {status}).")
    return response.text


def find_product_data(soup):
    """Find schema.org Product data (JSON-LD) in the page, if the shop provides it.

    Returns (product_lines, schema_types): readable lines, and the list of schema types found
    (for example ["Product", "BreadcrumbList"]). Both can be empty.
    """
    lines = []
    schema_types = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        # JSON-LD can be one object, a list, or an object with an "@graph" list
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if not isinstance(item, dict):
                continue
            item_type = item.get("@type")
            if isinstance(item_type, list):
                item_type = item_type[0] if item_type else None
            if item_type:
                schema_types.append(str(item_type))
            if item_type == "Product":
                lines.extend(product_lines(item))
    return lines, schema_types


def product_lines(product):
    """Turn one schema.org Product into short readable lines."""
    lines = []
    if product.get("name"):
        lines.append(f"Name: {product['name']}")
    brand = product.get("brand")
    if isinstance(brand, dict) and brand.get("name"):
        lines.append(f"Brand: {brand['name']}")
    if product.get("description"):
        description = BeautifulSoup(str(product["description"]), "html.parser").get_text(" ", strip=True)
        lines.append(f"Description: {description}")
    offers = product.get("offers")
    offer = offers[0] if isinstance(offers, list) and offers else offers
    if isinstance(offer, dict):
        if offer.get("price"):
            lines.append(f"Price: {offer.get('price')} {offer.get('priceCurrency', '')}".strip())
        if offer.get("availability"):
            lines.append(f"Availability: {str(offer['availability']).split('/')[-1]}")
    rating = product.get("aggregateRating")
    if isinstance(rating, dict) and rating.get("ratingValue"):
        lines.append(f"Rating: {rating.get('ratingValue')} from {rating.get('reviewCount', '?')} reviews")
    return lines


def page_sections(soup):
    """Walk through the page and build sections: each heading starts a new section."""
    body = soup.find("main") or soup.body or soup
    for tag in body.find_all(REMOVE_TAGS):
        tag.decompose()

    sections = []
    current = {"name": "Page text", "lines": []}
    seen = set()  # menus and banners repeat the same text: keep each line once

    for element in body.find_all(TEXT_TAGS):
        # Skip an element inside another text element (for example a <p> inside an <li>),
        # because the outer element already includes its text
        if element.find_parent(TEXT_TAGS):
            continue
        text = " ".join(element.get_text(" ", strip=True).split())
        if text == "" or text in seen:
            continue
        seen.add(text)

        if element.name in ("h1", "h2", "h3", "h4") and len(text) <= 80:
            if current["lines"]:
                sections.append(current)
            current = {"name": text, "lines": []}
        else:
            current["lines"].append(text)

    if current["lines"]:
        sections.append(current)
    return sections


def page_title(soup):
    heading = soup.find("h1")
    if heading and heading.get_text(strip=True):
        return " ".join(heading.get_text(" ", strip=True).split())
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return "unknown"


def build_source_text(url, html):
    """Turn the page HTML into source text in the app's format."""
    soup = BeautifulSoup(html, "html.parser")
    product_data, schema_types = find_product_data(soup)  # before scripts are removed
    title = page_title(soup)
    sections = page_sections(soup)

    lines = [
        f"Source: {url}",
        f"Product: {title}",
        f"Captured: {datetime.now():%d %B %Y, %H:%M}, fetched automatically",
        "Scope: single product page only. Menus, footers and scripts are removed. "
        "Content that the page loads later with scripts (often reviews) may be missing.",
        f"Structured data types found on the page: {', '.join(sorted(set(schema_types))) or 'none'}",
    ]
    if product_data:
        lines.append("")
        lines.append("## Structured product data (schema.org JSON-LD on the page)")
        lines.extend(product_data)
    for section in sections:
        lines.append("")
        lines.append(f"## {section['name']}")
        lines.extend(section["lines"])
    return "\n".join(lines)


def load_from_url(url):
    """Fetch the link and return the source text. Raises SourceError with a clear message."""
    html = fetch_html(url.strip())
    return build_source_text(url.strip(), html)


# Run this file on its own to test a link:  python url_loader.py https://...
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python url_loader.py <product page link>")
        sys.exit(1)
    try:
        text = load_from_url(sys.argv[1])
    except SourceError as error:
        print(f"Error: {error}")
        sys.exit(1)
    print(f"{len(text.split())} words, {text.count(chr(10) + '## ')} sections\n")
    print(text[:2500])
