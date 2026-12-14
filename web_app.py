"""SCEO.ai Search Brief: web version (Gradio).

**Live demo:** available on request. The app runs on my computer during the demo, so the
public link is temporary and protected by a login. To try it yourself at any time, follow
the Setup steps and run `python web_app.py` with your own OpenAI key.

The flow on the screen:
  1. Choose the product page: paste a web link, paste the page text, or use the saved example.
  2. Questions: let the AI suggest them, or use the example questions. You can edit them.
  3. Run the check: results (scores, answers, facts) and solutions (path to 80%, fixes, FAQ).

The web app uses the same steps as the terminal app (pipeline.py).
"""

import threading
import time
from datetime import datetime
from html import escape
from pathlib import Path

import ssl_fix  # noqa: F401  (must come before gradio: fixes a broken SSL_CERT_FILE setting)
import gradio as gr

from llm_client import LLMError
from output_checker import OutputFormatError
from output_writer import make_faq, make_faq_schema
from pipeline import OUTPUT_FOLDER, PAGE_FILE, QUESTIONS_FILE, load_saved_result, run_check
from question_suggester import GENERAL_QUESTIONS, suggest_questions
from source_loader import SourceError, load_text_file, prepare_context
from url_loader import load_from_url

STATUS_ICONS = {"supported": "✅ Supported", "partly_supported": "⚠️ Partly", "not_supported": "❌ Not supported"}

# Colours from the SCEO.ai blueprint: navy and teal
CSS = """
.sceo-header {background: #13233a; color: white; padding: 22px 26px; border-radius: 12px;}
.sceo-header h1 {color: white; margin: 0 0 4px 0; font-size: 28px;}
.sceo-header p {color: #8fe3cf; margin: 2px 0;}
.sceo-header a {color: #8fe3cf;}
.cards {display: flex; gap: 12px; flex-wrap: wrap;}
.card {flex: 1; min-width: 150px; border-radius: 12px; padding: 16px; background: #eef7f5; border: 1px solid #cfe6e1;}
.card .big {font-size: 40px; font-weight: 700; color: #13233a; line-height: 1.1;}
.card .small {color: #3d5a5a; font-size: 14px;}
.verdict {margin-top: 12px; padding: 12px 16px; border-radius: 10px; font-weight: 600;}
.verdict.no {background: #fff1e6; color: #8a4b12; border: 1px solid #f3cfae;}
.verdict.yes {background: #e6f7ee; color: #1d6b3f; border: 1px solid #b6e3c8;}
.verdict.error {background: #fdecec; color: #8a1c1c; border: 1px solid #f2b8b8;}
.note {color: #5b6b75; font-size: 13px;}
"""


# ---------- Small helpers that turn results into screen content ----------

def header_html():
    """The title bar."""
    return (
        '<div class="sceo-header">'
        "<h1>SCEO.ai Search Brief: AEO &amp; GEO check</h1>"
        "<p>Paste a product page. See how well it answers what shoppers ask AI assistants, "
        "and what to fix.</p>"
        "</div>"
    )


def status_html(message, kind="ok"):
    """A small coloured message under a step: kind is "ok", "no" (warning) or "error"."""
    css_class = {"ok": "yes", "no": "no", "error": "error"}[kind]
    return f'<div class="verdict {css_class}">{escape(message)}</div>'


def default_questions():
    """The questions from the questions file, without comment lines, for the text box."""
    try:
        lines = load_text_file(QUESTIONS_FILE).splitlines()
    except SourceError:
        return ""
    questions = [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
    return "\n".join(questions)


def score_html(result, note):
    """The three score cards and the verdict line."""
    score = result["score"]
    plan = result["plan"]
    target_mark = "✓" if plan["ready_now"] else "✗"
    if plan["ready_now"]:
        verdict = '<div class="verdict yes">AEO-ready: both scores reach the target.</div>'
    else:
        verdict = (
            f'<div class="verdict no">Not AEO-ready yet. {plan["fix_count"]} fixes on {len(plan["plan"])} '
            f'questions would bring it to {plan["percent_after"]}% of questions and '
            f'{plan["parts_percent_after"]}% of parts. See the "Path to 80%" tab.</div>'
        )
    return (
        '<div class="cards">'
        f'<div class="card"><div class="big">{score["percent"]}%</div>'
        f'<div class="small">Question coverage<br>{score["supported"]} of {score["total"]} questions fully answered</div></div>'
        f'<div class="card"><div class="big">{score["parts_percent"]}%</div>'
        f'<div class="small">Part coverage<br>{score["parts_answered"]} of {score["parts_total"]} question parts answered</div></div>'
        f'<div class="card"><div class="big">{score["target"]}% {target_mark}</div>'
        f'<div class="small">Target on both scores<br>Quotes checked: {result["quotes"]["found"]} of '
        f'{result["quotes"]["checked"]} found</div></div>'
        "</div>"
        f"{verdict}"
        f'<p class="note"><b>{escape(result["report"]["product"])}</b> · source: '
        f'{escape(result["report"]["source_url"])}<br>{escape(note)}</p>'
    )


def error_html(message):
    return f'<div class="verdict error">Error: {escape(message)}</div>'


def answers_table(result):
    rows = []
    for number, item in enumerate(result["answers"], start=1):
        evidence = " | ".join(f'"{quote}"' for quote in item.get("evidence_quotes", []))
        rows.append([f"Q{number}", item["question"], STATUS_ICONS[item["status"]], item["answer"],
                     evidence, item["missing_info"]])
    return rows


def plan_markdown(result):
    plan = result["plan"]
    score = result["score"]
    if plan["ready_now"]:
        return f"### The page already reaches the {score['target']}% target."
    lines = [f"### Path to {score['target']}%: {plan['fix_count']} fixes on {len(plan['plan'])} questions",
             "Quickest wins first. The brand must supply these facts: they are not on the page, "
             "so this tool does not invent them.", ""]
    for step in plan["plan"]:
        lines.append(f"**Q{step['number']}. {step['question']}**")
        for fix in step["fixes"]:
            lines.append(f"- {fix}")
        lines.append("")
    lines.append(f"**After these fixes:** question coverage {plan['percent_after']}%, "
                 f"part coverage {plan['parts_percent_after']}%.")
    return "\n".join(lines)


def facts_table(result):
    return [[fact["attribute"], fact["value"], f'"{fact["evidence_quote"]}"'] for fact in result["geo"]["facts"]]


def conflicts_markdown(result):
    lines = ["### Conflicting statements", "AI assistants may repeat either statement. Choose one and fix the other.", ""]
    found = False
    for conflict in result["geo"]["conflicts"]:
        lines.append(f"- **{conflict['topic']}:** \"{conflict['statement_a']}\" **vs** \"{conflict['statement_b']}\"")
        found = True
    for number, item in enumerate(result["answers"], start=1):
        if item["contradiction"].strip():
            lines.append(f"- **Q{number} ({item['question']}):** {item['contradiction']}")
            found = True
    if not found:
        lines.append("No conflicting statements found.")
    return "\n".join(lines)


def claims_table(result):
    return [[f'"{claim["claim"]}"', claim["why_vague"], claim["suggested_fix"]]
            for claim in result["geo"]["vague_claims"]]


def faq_markdown(result):
    faq = make_faq(result["answers"])
    if not faq:
        return "No question is fully answered yet, so there is no FAQ draft."
    lines = [f"Built only from the **{len(faq)} fully answered questions**.", "",
             "> **Review before publishing.** The quotes are checked by Python, but the answer wording "
             "is written by the AI.", ""]
    for entry in faq:
        lines.append(f"**{entry['question']}**  \n{entry['answer']}\n")
    return "\n".join(lines)


def faq_schema(result):
    faq = make_faq(result["answers"])
    return make_faq_schema(faq) if faq else ""


def evidence_markdown(result):
    report = result["report"]
    quotes = result["quotes"]
    lines = ["### Source and context",
             f"- **Source file:** `{report['source_file']}` ({report['clean_words']} words after cleaning)",
             "- **Context method:** direct injection (the whole cleaned page in one prompt)",
             f"- **Sections sent to the AI:** {len(report['sections_kept'])} of {report['sections_total']}"]
    for name, reason in report["sections_skipped"]:
        lines.append(f"- **Left out:** {name} ({reason})")
    lines.append(f"- **Context size:** {report['context_words']} words, about {report['context_tokens_estimate']} tokens")
    lines.append(f"- **Model:** {result['usage']['model']} ({result['usage']['input_tokens']} input tokens, "
                 f"{result['usage']['output_tokens']} output tokens)")
    lines.append("")
    lines.append("### Quote check")
    lines.append(f"**{quotes['found']} of {quotes['checked']}** quotes were found word for word in the source.")
    for entry in quotes["not_found"]:
        lines.append(f"- ❌ Not found ({entry['where']}): \"{entry['quote']}\"")
    if result["warnings"]:
        lines.append("")
        lines.append("### Warnings")
        for warning in result["warnings"]:
            lines.append(f"- {warning}")
    return "\n".join(lines)


def result_views(result, note):
    """Everything the result tabs show, in the same order as RESULT_OUTPUTS below."""
    brief_path = str(Path(OUTPUT_FOLDER) / "search_brief.md")
    return [
        score_html(result, note),
        answers_table(result),
        plan_markdown(result),
        facts_table(result),
        conflicts_markdown(result),
        claims_table(result),
        faq_markdown(result),
        faq_schema(result),
        evidence_markdown(result),
        result["context"],
        result["brief"],
        gr.DownloadButton(value=brief_path, visible=True),
    ]


# ---------- What the buttons do ----------

NUMBER_OF_BUTTONS = 5  # fetch, example, suggest, run, saved


def buttons(enabled):
    """Lock (False) or unlock (True) all buttons, so nobody starts a second job by clicking twice."""
    return [gr.update(interactive=enabled) for _ in range(NUMBER_OF_BUTTONS)]


def running_html(seconds):
    """The card shown in the results area while the check runs."""
    return (f'<div class="verdict no">⏳ Checking the page… {seconds} s. The results appear here when the '
            "check is finished (usually 30–40 seconds). The buttons are locked until then.</div>")


def fetch_page(url):
    """Step 1a: fetch the web link and put the page text in the text box."""
    yield [gr.skip(), status_html("Fetching the page… (up to 20 seconds)", "no")] + buttons(False)
    try:
        text = load_from_url(url or "")
    except SourceError as error:
        yield [gr.skip(), status_html(
            f"{error} Tip: open the page in your browser, select the product text "
            "(Ctrl+A, Ctrl+C) and paste it into the box below.", "error")] + buttons(True)
        return

    # Some pages are built with scripts: they load, but contain almost no text
    try:
        prepare_context(text, url)
    except SourceError:
        yield [text, status_html(
            "The page loaded, but it has almost no product text (it is probably built with scripts). "
            "Open it in your browser, copy the product text and paste it into the box below.", "error")] + buttons(True)
        return
    words = len(text.split())
    yield [text, status_html(f"Page fetched: {words} words. Check the text below, then go to step 2.")] + buttons(True)


def use_example():
    """Step 1c: load the saved example page and its questions."""
    page = load_text_file(PAGE_FILE)
    return (page, default_questions(), "https://buy.thefemalecompany.com/en/products/period-panty-slip-seamless-black",
            status_html("Example loaded: The Female Company, Extra Strong – Brief – Seamless (saved snapshot)."),
            status_html("Example questions loaded (4 come from real customer questions on the page)."))


def suggest(source_text, url):
    """Step 2: AI call 1 suggests questions for this product."""
    if not (source_text or "").strip():
        yield [gr.skip(), status_html("Add a product page in step 1 first.", "error")] + buttons(True)
        return
    yield [gr.skip(), status_html("The AI is suggesting questions… (about 5 seconds)", "no")] + buttons(False)
    try:
        context, _ = prepare_context(source_text, url or "pasted text")
        product_type, questions, _ = suggest_questions(context)
    except SourceError as error:
        yield [gr.skip(), status_html(str(error), "error")] + buttons(True)
        return
    except (LLMError, OutputFormatError) as error:
        yield ["\n".join(GENERAL_QUESTIONS), status_html(
            f"The AI could not suggest questions ({error}). General shop questions are loaded instead.", "no")] \
            + buttons(True)
        return
    yield ["\n".join(questions), status_html(
        f"{len(questions)} questions suggested for: {product_type}. Edit them if you like, then run the check.")] \
        + buttons(True)


def show_saved():
    """Show the last saved result, without calling the AI (backup for the demo)."""
    result = load_saved_result()
    if result is None:
        return [error_html("No saved result yet. Run a check first.")] + [gr.skip()] * 11 + \
               ["No saved result yet."]
    saved_at = datetime.fromtimestamp(Path(OUTPUT_FOLDER, "search_brief.json").stat().st_mtime)
    note = f"Showing the last saved result from {saved_at:%d %B %Y, %H:%M} (no AI call)."
    return result_views(result, note) + ["Loaded the last saved result from output/. No AI call was made."]


def run_live(source_text, questions_text, url):
    """Step 3: run the check. Show a timer and the progress log while the AI works."""
    if not (source_text or "").strip():
        yield [error_html("Add a product page in step 1 first.")] + [gr.skip()] * 11 + ["No product page."] \
            + buttons(True)
        return
    questions = [line.strip() for line in (questions_text or "").splitlines() if line.strip()]

    # run_check runs in a second thread, so this function can keep updating the screen
    log_lines = []
    outcome = {}

    def worker():
        try:
            outcome["result"] = run_check(
                source_text=source_text, source_label=(url or "").strip() or "pasted text",
                questions=questions or None, suggest=not questions, log=log_lines.append)
        except (SourceError, LLMError, OutputFormatError) as error:
            outcome["error"] = str(error)

    started = time.time()
    thread = threading.Thread(target=worker)
    thread.start()
    while thread.is_alive():
        seconds = int(time.time() - started)
        yield [running_html(seconds)] + [gr.skip()] * 11 + ["\n".join(log_lines)] + buttons(False)
        time.sleep(1)

    seconds = int(time.time() - started)
    log_text = "\n".join(log_lines)
    if "error" in outcome:
        yield [error_html(outcome["error"])] + [gr.skip()] * 11 \
            + [log_text + f"\n\nError: {outcome['error']}"] + buttons(True)
        return
    note = f"Live result, generated {datetime.now():%d %B %Y, %H:%M} in {seconds} seconds. Saved to output/."
    yield result_views(outcome["result"], note) + [log_text + f"\n\nFinished in {seconds} seconds."] \
        + buttons(True)


# ---------- The screen ----------

with gr.Blocks(title="SCEO.ai Search Brief") as demo:
    gr.HTML(header_html())

    with gr.Row():
        # Left column: the three steps
        with gr.Column(scale=1, min_width=340):
            gr.Markdown("### 1. Product page")
            url_box = gr.Textbox(label="Product page link", placeholder="https://shop.com/products/...")
            with gr.Row():
                fetch_button = gr.Button("Fetch page", variant="secondary")
                example_button = gr.Button("Use saved example")
            source_status = gr.HTML()
            source_box = gr.Textbox(label="Page text: fetched, example, or paste it here yourself",
                                    lines=8, max_lines=8)
            gr.Markdown('<p class="note">Many big shops block automatic fetching. Then open the page in '
                        "your browser, copy the product text and paste it above. Do not paste private data: "
                        "the text is sent to OpenAI.</p>")

            gr.Markdown("### 2. Customer questions")
            suggest_button = gr.Button("✨ Suggest questions with AI (about 5 seconds)")
            questions_status = gr.HTML()
            questions_box = gr.Textbox(label="Questions (one per line, edit freely; empty = AI suggests them)",
                                       lines=8, max_lines=10)

            gr.Markdown("### 3. Check the page")
            run_button = gr.Button("▶ Run check (about 30 seconds)", variant="primary")
            saved_button = gr.Button("Show last saved result (no AI call)")
            gr.Markdown('<p class="note">The check uses gpt-4.1: about 3 US cents per run. '
                        "Answers use only the page text, and every quote is checked by Python.</p>")
            log_box = gr.Textbox(label="Progress", lines=12, max_lines=12, interactive=False)

        # Right column: results and solutions
        with gr.Column(scale=2):
            score_box = gr.HTML()
            with gr.Tabs():
                with gr.Tab("📊 Answers"):
                    answers_df = gr.Dataframe(
                        headers=["#", "Question", "Status", "Answer from the page", "Evidence (checked quotes)",
                                 "Missing"],
                        wrap=True, interactive=False, max_height=600)
                with gr.Tab("📊 GEO facts"):
                    gr.Markdown("Key facts stated by the brand, each with its source quote.")
                    facts_df = gr.Dataframe(headers=["Attribute", "Value", "Source quote"],
                                            wrap=True, interactive=False, max_height=600)
                with gr.Tab("🔧 Path to 80%"):
                    plan_md = gr.Markdown()
                with gr.Tab("🔧 Fix conflicts & claims"):
                    conflicts_md = gr.Markdown()
                    gr.Markdown("### Vague or unsupported claims")
                    claims_df = gr.Dataframe(headers=["Claim", "Why it is vague", "Suggested fix"],
                                             wrap=True, interactive=False)
                with gr.Tab("🔧 FAQ draft"):
                    faq_md = gr.Markdown()
                    faq_code = gr.Code(language="json", label="FAQPage structured data (JSON-LD)",
                                       interactive=False)
                with gr.Tab("🔍 Evidence"):
                    evidence_md = gr.Markdown()
                    context_box = gr.Textbox(label="Exact context sent to the AI", lines=12, max_lines=12,
                                             interactive=False)
                with gr.Tab("📄 Full brief"):
                    brief_md = gr.Markdown()
            download_button = gr.DownloadButton("⬇ Download the brief (.md)", visible=False)

    RESULT_OUTPUTS = [score_box, answers_df, plan_md, facts_df, conflicts_md, claims_df,
                      faq_md, faq_code, evidence_md, context_box, brief_md, download_button]

    BUTTONS = [fetch_button, example_button, suggest_button, run_button, saved_button]

    # trigger_mode="once": extra clicks are ignored while the button's job is still running
    fetch_button.click(fetch_page, inputs=url_box, outputs=[source_box, source_status] + BUTTONS,
                       trigger_mode="once", show_progress="hidden")
    example_button.click(use_example, outputs=[source_box, questions_box, url_box, source_status, questions_status])
    suggest_button.click(suggest, inputs=[source_box, url_box], outputs=[questions_box, questions_status] + BUTTONS,
                         trigger_mode="once", show_progress="hidden")
    run_button.click(run_live, inputs=[source_box, questions_box, url_box],
                     outputs=RESULT_OUTPUTS + [log_box] + BUTTONS, trigger_mode="once", show_progress="hidden")
    saved_button.click(show_saved, outputs=RESULT_OUTPUTS + [log_box])
    # When the page opens, show the last saved result so the screen is never empty
    demo.load(show_saved, outputs=RESULT_OUTPUTS + [log_box])


if __name__ == "__main__":
    demo.launch(theme=gr.themes.Soft(primary_hue="teal", secondary_hue="slate"), css=CSS, inbrowser=True)
