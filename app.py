"""SCEO.ai Search Brief: an AEO & GEO check for one product page (terminal version).

Purpose: check how well one ecommerce product page answers real customer
questions, using only facts from the page, and save a search brief for the
store owner and marketer.

Run:
    python app.py                                  (uses the questions in data/customer_questions.txt)
    python app.py --question "Is it vegan?"        (asks one question of your own)
    python app.py --url https://shop.com/products/x (fetches a product page, the AI suggests questions)

For the web version, run:  python web_app.py
"""

import argparse
import sys

from llm_client import LLMError
from output_checker import OutputFormatError
from pipeline import PAGE_FILE, QUESTIONS_FILE, run_check
from source_loader import SourceError
from url_loader import load_from_url


def main():
    # Read the options typed after "python app.py"
    parser = argparse.ArgumentParser(description="SCEO.ai Search Brief: AEO & GEO check for one product page")
    parser.add_argument("--page", default=PAGE_FILE, help="product page text file")
    parser.add_argument("--questions", default=QUESTIONS_FILE, help="file with one question per line")
    parser.add_argument("--question", help="ask one question instead of the questions file")
    parser.add_argument("--url", help="fetch this product page instead of using the page file")
    parser.add_argument("--suggest", action="store_true",
                        help="let the AI suggest the questions (automatic with --url)")
    args = parser.parse_args()

    print("=" * 60)
    print("SCEO.ai SEARCH BRIEF: AEO & GEO check for one product page")
    print("Answers customer questions using ONLY the product page,")
    print("shows the evidence, and scores how much the page answers.")
    print("=" * 60)

    # The source: a web link, or the page file
    source_text = None
    source_label = None
    if args.url:
        print(f"\nFetching {args.url} ...")
        source_text = load_from_url(args.url)
        source_label = args.url

    # The questions: one question, AI suggestions, or the questions file
    questions = [args.question] if args.question else None
    suggest = (args.suggest or args.url is not None) and questions is None

    run_check(page_path=args.page, source_text=source_text, source_label=source_label,
              questions_path=args.questions, questions=questions, suggest=suggest)
    print("\nFinished. Open output/search_brief.md to read the brief.")


if __name__ == "__main__":
    try:
        main()
    except (SourceError, LLMError, OutputFormatError) as error:
        print(f"\nError: {error}")
        sys.exit(1)
