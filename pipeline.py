"""All the steps of one search-brief check, in one reusable function.

Both the terminal app (app.py) and the web app (web_app.py) call run_check().
The "log" argument decides where the progress messages go:
- the terminal app passes print, so the messages appear in the terminal
- the web app passes its own function, so the messages appear on the screen
"""

import json
from pathlib import Path

from llm_client import call_llm
from output_checker import (OutputFormatError, check_answers, check_geo, coverage_score,
                            parse_reply, readiness_plan)
from output_writer import make_brief_markdown, save_failed_reply, save_outputs
from prompt_builder import SYSTEM_PROMPT, build_messages
from quote_checker import QuoteLog
from question_suggester import suggest_questions
from source_loader import load_questions, load_text_file, prepare_context

PAGE_FILE = "data/product_page_en.txt"
QUESTIONS_FILE = "data/customer_questions.txt"
OUTPUT_FOLDER = "output"


def show_step(log, number, title):
    log(f"\n--- Step {number}: {title} ---")


def run_check(page_path=PAGE_FILE, source_text=None, source_label=None,
              questions_path=QUESTIONS_FILE, questions=None, suggest=False, log=print):
    """Run the whole check and return all results in one dictionary.

    The source:    source_text (from a web link or a paste), or else the file page_path.
    The questions: questions (a list), or AI suggestions (suggest=True), or else questions_path.
    Errors are raised as SourceError, LLMError or OutputFormatError.
    """
    # Step 1: load, inspect, clean and select the source
    show_step(log, 1, "Load and inspect the source")
    if source_text is None:
        source_text = load_text_file(page_path)
        source_label = str(page_path)
    context, report = prepare_context(source_text, source_label or "pasted text")
    log(f"  Source: {report['source_url']}")
    log(f"  Product: {report['product']} ({report['clean_words']} words after cleaning)")
    log(f"  Sections: {report['sections_total']} found, {len(report['sections_kept'])} kept")
    for name, reason in report["sections_skipped"]:
        log(f"  Skipped: '{name}' ({reason})")
    log(f"  Context sent to the AI: {report['context_words']} words, "
        f"about {report['context_tokens_estimate']} tokens")

    # Step 2: the questions (the task)
    usage_list = []
    if questions:
        show_step(log, 2, "Customer questions (the task)")
    elif suggest:
        show_step(log, 2, "AI call 1: suggest customer questions")
        log("  The AI sees only the product name and a short summary, not the whole page.")
        product_type, questions, suggest_usage = suggest_questions(context)
        usage_list.append(suggest_usage)
        log(f"  Product type: {product_type}")
    else:
        show_step(log, 2, "Customer questions (the task)")
        questions = load_questions(questions_path)
    report["questions"] = len(questions)
    for number, question in enumerate(questions, start=1):
        log(f"  {number}. {question}")

    # Step 3: show the start of the selected context
    show_step(log, 3, "Selected context (start)")
    for line in context.splitlines()[:6]:
        log(f"  {line}")
    log(f"  [...] full context saved to {OUTPUT_FOLDER}/context_sent.txt")

    # Step 4: build the prompt and call the AI
    show_step(log, 4, "AI call 2: check the page against the questions")
    log(f"  Role: {SYSTEM_PROMPT.splitlines()[1]}")
    messages = build_messages(context, questions)
    log("  Calling the AI... (this takes about 20-40 seconds)")
    reply_text, check_usage = call_llm(messages)
    usage_list.append(check_usage)
    log(f"  Done: {check_usage['input_tokens']} input tokens, {check_usage['output_tokens']} output tokens")
    usage = {
        "model": check_usage["model"],
        "ai_calls": len(usage_list),
        "input_tokens": sum(u["input_tokens"] for u in usage_list),
        "output_tokens": sum(u["output_tokens"] for u in usage_list),
    }

    # Step 5: check the format, the quotes and calculate the scores
    show_step(log, 5, "Check the output format and score")
    try:
        data = parse_reply(reply_text)
        quote_log = QuoteLog()
        answers, warnings = check_answers(data, questions, context, quote_log)
        geo, geo_warnings = check_geo(data, context, quote_log)
        warnings = warnings + geo_warnings
    except OutputFormatError:
        failed_path = save_failed_reply(OUTPUT_FOLDER, reply_text)
        log(f"  The AI reply was saved to {failed_path} so you can inspect it.")
        raise
    score = coverage_score(answers)
    quotes = quote_log.summary()
    plan = readiness_plan(answers, score)
    log("  Format check passed.")
    for warning in warnings:
        log(f"  Warning: {warning}")
    log(f"  Quote check: {quotes['found']} of {quotes['checked']} quotes found word for word in the source")
    log(f"  AEO question coverage: {score['supported']} of {score['total']} fully answered ({score['percent']}%)")
    log(f"  AEO part coverage: {score['parts_answered']} of {score['parts_total']} parts answered "
        f"({score['parts_percent']}%)")
    if plan["ready_now"]:
        log(f"  Target {score['target']}%: reached, the page is AEO-ready")
    else:
        log(f"  Target {score['target']}%: not reached. {plan['fix_count']} fixes on {len(plan['plan'])} "
            f"questions would bring it to {plan['percent_after']}% / {plan['parts_percent_after']}%")
    log(f"  GEO: {len(geo['facts'])} facts, {len(geo['conflicts'])} conflicting statements, "
        f"{len(geo['vague_claims'])} vague claims")

    # Step 6: save the brief
    show_step(log, 6, "Save the search brief")
    brief = make_brief_markdown(answers, geo, score, plan, quotes, warnings, report, usage)
    paths = save_outputs(OUTPUT_FOLDER, brief, answers, geo, score, plan, quotes, warnings, report, usage,
                         context)
    for path in paths:
        log(f"  Saved: {path}")

    return {
        "report": report, "questions": questions, "context": context, "usage": usage,
        "answers": answers, "geo": geo, "score": score, "plan": plan, "quotes": quotes,
        "warnings": warnings, "brief": brief, "paths": [str(path) for path in paths],
    }


def load_saved_result(output_folder=OUTPUT_FOLDER):
    """Load the last saved result from output/, without calling the AI.

    Useful as a backup during a presentation when there is no internet.
    Returns None if there is no saved result yet.
    """
    folder = Path(output_folder)
    json_path = folder / "search_brief.json"
    brief_path = folder / "search_brief.md"
    context_path = folder / "context_sent.txt"
    if not (json_path.exists() and brief_path.exists()):
        return None

    saved = json.loads(json_path.read_text(encoding="utf-8"))
    return {
        "report": saved["report"],
        "questions": [answer["question"] for answer in saved["answers"]],
        "context": context_path.read_text(encoding="utf-8") if context_path.exists() else "",
        "usage": saved["usage"],
        "answers": saved["answers"],
        "geo": {"facts": saved["facts"], "conflicts": saved["conflicts"], "vague_claims": saved["vague_claims"]},
        "score": saved["score"],
        "plan": saved["readiness_plan"],
        "quotes": saved["quote_check"],
        "warnings": saved["warnings"],
        "brief": brief_path.read_text(encoding="utf-8"),
        "paths": [str(json_path), str(brief_path), str(context_path)],
    }
