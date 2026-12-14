"""Save the search brief (markdown), the raw result (JSON) and the context sent to the AI."""

import json
from datetime import datetime
from pathlib import Path

STATUS_LABELS = {
    "supported": "✅ Supported",
    "partly_supported": "⚠️ Partly supported",
    "not_supported": "❌ Not supported",
}


def cell(text):
    """Make text safe for a markdown table: a "|" would start a new column."""
    return str(text).replace("|", "/").replace("\n", " ")


def make_faq(answers):
    """The FAQ draft: only questions the page FULLY answers, with the AI's answer text.

    Python picks the questions, so a partly answered question can never slip in.
    """
    faq = []
    for item in answers:
        if item["status"] == "supported" and item["answer"].strip():
            faq.append({"question": item["question"], "answer": item["answer"].strip()})
    return faq


def make_faq_schema(faq):
    """FAQPage structured data (schema.org JSON-LD) that search engines and AI assistants can read."""
    schema = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": entry["question"],
                "acceptedAnswer": {"@type": "Answer", "text": entry["answer"]},
            }
            for entry in faq
        ],
    }
    return json.dumps(schema, indent=2, ensure_ascii=False)


def make_brief_markdown(answers, geo, score, plan, quotes, warnings, report, usage):
    """Build the text of the search brief, for the store owner and marketer."""
    today = datetime.now().strftime("%d %B %Y, %H:%M")
    lines = []

    # Title and source information
    lines.append(f"# AEO & GEO Search Brief: {report['product']}")
    lines.append("")
    lines.append("**For:** the store owner and ecommerce marketer  ")
    lines.append(f"**Source:** {report['source_url']}  ")
    lines.append(f"**Source captured:** {report['captured']}  ")
    lines.append(f"**Brief generated:** {today}  ")
    lines.append(f"**Model:** {usage['model']} ({usage['input_tokens']} input tokens, "
                 f"{usage['output_tokens']} output tokens)")
    lines.append("")
    lines.append("> Every answer below uses only the product page text. "
                 "A readiness score cannot guarantee search rankings or AI citations.")
    lines.append("")

    # 1. Score, target and the path to the target
    verdict = "AEO-ready" if plan["ready_now"] else "Not AEO-ready yet"
    lines.append("## 1. AEO readiness score")
    lines.append("")
    lines.append(f"**{verdict}.** Target: {score['target']}% on both scores.")
    lines.append("")
    lines.append("| Score | This page | Target |")
    lines.append("|---|---|---|")
    lines.append(f"| Question coverage (fully answered questions) | {score['supported']} of {score['total']} "
                 f"({score['percent']}%) | {score['target']}% |")
    lines.append(f"| Part coverage (answered question parts) | {score['parts_answered']} of {score['parts_total']} "
                 f"({score['parts_percent']}%) | {score['target']}% |")
    lines.append("")
    lines.append(f"Questions: {STATUS_LABELS['supported']} {score['supported']} · "
                 f"{STATUS_LABELS['partly_supported']} {score['partly_supported']} · "
                 f"{STATUS_LABELS['not_supported']} {score['not_supported']}")
    lines.append("")

    if not plan["ready_now"]:
        lines.append(f"### Path to {score['target']}%: {plan['fix_count']} fixes on {len(plan['plan'])} questions")
        lines.append("")
        lines.append("Quickest wins first. The brand must supply these facts: they are not on the page, "
                     "so this tool does not invent them.")
        lines.append("")
        for step in plan["plan"]:
            lines.append(f"- **Q{step['number']}. {step['question']}**")
            for fix in step["fixes"]:
                lines.append(f"  - {fix}")
        lines.append("")
        lines.append(f"After these fixes: question coverage {plan['percent_after']}%, "
                     f"part coverage {plan['parts_percent_after']}%.")
        lines.append("")

    # 2. Answer per question
    lines.append("## 2. Answers by question")
    lines.append("")
    for number, item in enumerate(answers, start=1):
        lines.append(f"### Q{number}. {item['question']}")
        lines.append(f"**Status:** {STATUS_LABELS[item['status']]}")
        lines.append("")
        if item["answer"]:
            lines.append(f"**Answer from the page:** {item['answer']}")
            lines.append("")
        lines.append("**Question parts and evidence:**")
        for part in item["parts"]:
            if part["answered"]:
                lines.append(f"- ✅ {part.get('part', '')}: \"{part['evidence_quote']}\"")
            else:
                lines.append(f"- ❌ {part.get('part', '')}: not answered by the page")
        lines.append("")
        if item["contradiction"]:
            lines.append(f"**Contradiction:** {item['contradiction']}")
            lines.append("")
        if item["missing_info"]:
            lines.append(f"**Missing or unclear:** {item['missing_info']}")
            lines.append("")
        # improvement_tip is optional, so we use .get() in case the AI left it out
        if item.get("improvement_tip"):
            lines.append(f"**Improvement tip:** {item['improvement_tip']}")
            lines.append("")

    # 3. GEO facts table
    lines.append("## 3. GEO facts table")
    lines.append("")
    lines.append(f"Key facts stated by the brand, each with its source quote. Last reviewed: {report['captured']}.")
    lines.append("")
    lines.append("| Attribute | Value | Source quote |")
    lines.append("|---|---|---|")
    for fact in geo["facts"]:
        lines.append(f"| {cell(fact['attribute'])} | {cell(fact['value'])} | \"{cell(fact['evidence_quote'])}\" |")
    lines.append("")

    # 4. Conflicting statements
    lines.append("## 4. Conflicting statements")
    lines.append("")
    # Contradictions found while answering the questions (section 2) are listed here too
    question_conflicts = []
    for number, item in enumerate(answers, start=1):
        if item["contradiction"].strip():
            question_conflicts.append(f"- **Q{number} ({item['question']}):** {item['contradiction']}")

    if geo["conflicts"] or question_conflicts:
        lines.append("AI assistants may repeat either statement. Choose one and fix the other.")
        lines.append("")
        lines.append("**Found in the page check:**")
        for conflict in geo["conflicts"]:
            lines.append(f"- **{conflict['topic']}:** \"{conflict['statement_a']}\" vs \"{conflict['statement_b']}\"")
        if not geo["conflicts"]:
            lines.append("- None.")
        lines.append("")
        lines.append("**Found while answering the questions:**")
        lines.extend(question_conflicts if question_conflicts else ["- None."])
    else:
        lines.append("No conflicting statements found.")
    lines.append("")

    # 5. Vague claims
    lines.append("## 5. Vague or unsupported claims")
    lines.append("")
    if geo["vague_claims"]:
        lines.append("| Claim | Why it is vague | Suggested fix |")
        lines.append("|---|---|---|")
        for claim in geo["vague_claims"]:
            lines.append(f"| \"{cell(claim['claim'])}\" | {cell(claim['why_vague'])} | {cell(claim['suggested_fix'])} |")
    else:
        lines.append("No vague claims found.")
    lines.append("")

    # 6. Gaps to fix
    lines.append("## 6. Gaps to fix on the page")
    lines.append("")
    gap_count = 0
    for number, item in enumerate(answers, start=1):
        if item["status"] != "supported" and item["missing_info"]:
            lines.append(f"- **Q{number}** ({item['question']}): {item['missing_info']}")
            gap_count += 1
    if gap_count == 0:
        lines.append("No gaps found for these questions.")
    lines.append("")

    # 4. Checks
    # 7. FAQ draft
    faq = make_faq(answers)
    lines.append("## 7. FAQ draft (ready to paste)")
    lines.append("")
    if faq:
        lines.append(f"Built only from the {len(faq)} fully answered questions. "
                     "Add the other questions after the brand supplies the missing facts.")
        lines.append("")
        lines.append("> **Review before publishing.** The evidence quotes are checked by Python, but these "
                     "answers are written by the AI. Check that each answer says no more and no less than "
                     "its quotes in section 2.")
        lines.append("")
        for entry in faq:
            lines.append(f"**{entry['question']}**  ")
            lines.append(entry["answer"])
            lines.append("")
        lines.append("FAQPage structured data (JSON-LD) for the product page template:")
        lines.append("")
        lines.append("```json")
        lines.append(make_faq_schema(faq))
        lines.append("```")
    else:
        lines.append("No question is fully answered yet, so there is no FAQ draft.")
    lines.append("")

    lines.append("## 8. Quality checks")
    lines.append("")
    lines.append("- Output format: checked by Python (valid JSON, one answer per question, required fields).")
    lines.append(f"- Quote check: {quotes['found']} of {quotes['checked']} quotes were found word for word "
                 "in the source text sent to the AI.")
    for entry in quotes["not_found"]:
        lines.append(f"  - Not found ({entry['where']}): \"{entry['quote']}\"")
    if warnings:
        for warning in warnings:
            lines.append(f"- Warning: {warning}")
    else:
        lines.append("- No warnings.")
    lines.append("")

    # 5. Method
    lines.append("## 9. How this brief was made")
    lines.append("")
    lines.append(f"- Source file: `{report['source_file']}` ({report['clean_words']} words after cleaning)")
    lines.append("- Context method: direct injection (the whole cleaned page is sent in one prompt).")
    lines.append(f"- Sections sent to the AI: {len(report['sections_kept'])} of {report['sections_total']}")
    for name, reason in report["sections_skipped"]:
        lines.append(f"- Left out: \"{name}\" ({reason})")
    lines.append(f"- Context size: {report['context_words']} words, "
                 f"about {report['context_tokens_estimate']} tokens")
    lines.append("")
    return "\n".join(lines)


def save_outputs(output_folder, brief_markdown, answers, geo, score, plan, quotes, warnings, report, usage,
                 context):
    """Save three files and return their paths."""
    folder = Path(output_folder)
    folder.mkdir(exist_ok=True)

    brief_path = folder / "search_brief.md"
    brief_path.write_text(brief_markdown, encoding="utf-8")

    # The raw result, so anyone can check the numbers
    json_path = folder / "search_brief.json"
    result = {"report": report, "usage": usage, "score": score, "readiness_plan": plan,
              "quote_check": quotes, "faq": make_faq(answers), "warnings": warnings,
              "answers": answers, "facts": geo["facts"], "conflicts": geo["conflicts"],
              "vague_claims": geo["vague_claims"]}
    json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    # The exact context sent to the AI (source evidence)
    context_path = folder / "context_sent.txt"
    context_path.write_text(context, encoding="utf-8")

    return brief_path, json_path, context_path


def save_failed_reply(output_folder, reply_text):
    """Keep a reply that failed the format check, so we can see what went wrong."""
    folder = Path(output_folder)
    folder.mkdir(exist_ok=True)
    path = folder / "last_failed_reply.txt"
    path.write_text(reply_text, encoding="utf-8")
    return path
