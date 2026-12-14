"""Check that the AI reply has the right format, and calculate the AEO coverage score.

The AI writes the answers. Python checks them and does the maths.
"""

import json

from prompt_builder import ALLOWED_STATUSES
from quote_checker import QuoteLog

REQUIRED_KEYS = ["question", "parts", "contradiction", "answer", "missing_info"]


class OutputFormatError(Exception):
    """The AI reply does not match the format we asked for."""


def parse_reply(reply_text):
    """Turn the reply text into Python data. Stop if it is not valid JSON."""
    try:
        data = json.loads(reply_text)
    except json.JSONDecodeError:
        raise OutputFormatError("The AI reply is not valid JSON.")
    if not isinstance(data, dict) or "answers" not in data:
        raise OutputFormatError('The AI reply has no "answers" list.')
    if not isinstance(data["answers"], list):
        raise OutputFormatError('"answers" must be a list.')
    return data


def decide_status(parts, contradiction):
    """The rule for the status, written in code so it is the same every time.

    - every part answered and no contradiction  -> supported
    - no part answered                          -> not_supported
    - anything in between                       -> partly_supported
    """
    answered = [part for part in parts if part["answered"]]
    if len(answered) == 0:
        return "not_supported"
    if len(answered) == len(parts) and contradiction.strip() == "":
        return "supported"
    return "partly_supported"


def check_answers(data, questions, source_text, quote_log):
    """Check every answer. Return (answers, warnings).

    source_text is the context sent to the AI: every quote must appear in it.
    quote_log remembers each quote we checked.

    Big problems stop the program (OutputFormatError).
    Small problems become warnings that we show in the brief.
    """
    answers = data["answers"]
    warnings = []

    if len(answers) != len(questions):
        raise OutputFormatError(
            f"Expected {len(questions)} answers (one per question), but got {len(answers)}."
        )

    for number, item in enumerate(answers, start=1):
        if not isinstance(item, dict):
            raise OutputFormatError(f"Answer {number} is not a JSON object.")

        missing = [key for key in REQUIRED_KEYS if key not in item]
        if missing:
            raise OutputFormatError(f"Answer {number} is missing: {', '.join(missing)}.")

        parts = item["parts"]
        if not isinstance(parts, list) or len(parts) == 0:
            raise OutputFormatError(f"Answer {number}: 'parts' must be a list with at least one part.")
        for part in parts:
            if not isinstance(part, dict) or not isinstance(part.get("answered"), bool):
                raise OutputFormatError(f"Answer {number}: every part needs 'answered' set to true or false.")

        # An answered part without a quote has no evidence: count it as NOT answered
        for part in parts:
            if part["answered"] and not part.get("evidence_quote", "").strip():
                part["answered"] = False
                warnings.append(
                    f"Answer {number}: the part '{part.get('part', '')}' had no evidence quote, "
                    "so Python counted it as not answered."
                )

        # Quote check: a quote that is not in the source is not evidence
        for part in parts:
            if part["answered"]:
                where = f"Q{number}: {part.get('part', '')}"
                if not quote_log.check(where, part["evidence_quote"], source_text):
                    part["answered"] = False
                    warnings.append(
                        f"Answer {number}: the quote for '{part.get('part', '')}' was not found in the "
                        "source, so Python counted it as not answered."
                    )

        # Python decides the status from the parts and the contradiction
        item["status"] = decide_status(parts, item["contradiction"])

        # Collect the quotes, so the brief can show the evidence in one list
        item["evidence_quotes"] = [p["evidence_quote"] for p in parts if p["answered"]]

    return answers, warnings


# The GEO lists, the fields each item needs, and the field that holds the quote
GEO_LISTS = {
    "facts": (["attribute", "value", "evidence_quote"], ["evidence_quote"]),
    "conflicts": (["topic", "statement_a", "statement_b"], ["statement_a", "statement_b"]),
    "vague_claims": (["claim", "why_vague", "suggested_fix"], ["claim"]),
}


def check_geo(data, source_text, quote_log):
    """Check the facts table, conflicts and vague claims. Return (geo, warnings).

    An item whose quote is empty or not in the source has no evidence,
    so we leave it out of the brief.
    """
    geo = {}
    warnings = []
    for list_name, (required_keys, quote_keys) in GEO_LISTS.items():
        items = data.get(list_name)
        if not isinstance(items, list):
            raise OutputFormatError(f'The AI reply has no "{list_name}" list.')

        kept = []
        for number, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise OutputFormatError(f"{list_name} item {number} is not a JSON object.")
            missing = [key for key in required_keys if key not in item]
            if missing:
                raise OutputFormatError(f"{list_name} item {number} is missing: {', '.join(missing)}.")
            all_found = True
            for quote_key in quote_keys:
                quote = str(item[quote_key])
                if not quote.strip() or not quote_log.check(f"{list_name} {number}", quote, source_text):
                    all_found = False
            if not all_found:
                warnings.append(f"{list_name} item {number}: a quote was missing or not found in the source, "
                                "so it was left out.")
                continue
            kept.append(item)
        geo[list_name] = kept
    return geo, warnings


# The page counts as "AEO-ready" when both scores reach this percentage.
TARGET_PERCENT = 80


def percent_of(part, total):
    return round(100 * part / total) if total > 0 else 0


def coverage_score(answers):
    """Two AEO coverage scores, calculated by Python, not by the AI.

    - Question coverage (strict): the share of questions the page fully answers.
    - Part coverage: the share of question parts the page answers.
    """
    counts = {status: 0 for status in ALLOWED_STATUSES}
    parts_total = 0
    parts_answered = 0
    for item in answers:
        counts[item["status"]] += 1
        parts_total += len(item["parts"])
        parts_answered += sum(1 for part in item["parts"] if part["answered"])

    total = len(answers)
    return {
        "total": total,
        "supported": counts["supported"],
        "partly_supported": counts["partly_supported"],
        "not_supported": counts["not_supported"],
        "percent": percent_of(counts["supported"], total),
        "parts_total": parts_total,
        "parts_answered": parts_answered,
        "parts_percent": percent_of(parts_answered, parts_total),
        "target": TARGET_PERCENT,
    }


def fixes_for(item):
    """The list of fixes one question needs to become fully answered."""
    fixes = []
    if item["contradiction"].strip():
        fixes.append("Resolve the conflicting statements (keep one, fix the other).")
    for part in item["parts"]:
        if not part["answered"]:
            fixes.append(f"Add the answer to: \"{part.get('part', '')}\"")
    return fixes


def readiness_plan(answers, score):
    """Find the fewest fixes that bring BOTH scores to the target.

    Questions that need the fewest fixes come first, because they are the
    quickest wins. We keep adding questions until both scores reach the target.
    """
    open_items = []
    for number, item in enumerate(answers, start=1):
        if item["status"] != "supported":
            open_items.append((len(fixes_for(item)), number, item))
    open_items.sort(key=lambda entry: (entry[0], entry[1]))  # fewest fixes first

    supported = score["supported"]
    parts_answered = score["parts_answered"]
    plan = []
    for fix_count, number, item in open_items:
        if (percent_of(supported, score["total"]) >= TARGET_PERCENT
                and percent_of(parts_answered, score["parts_total"]) >= TARGET_PERCENT):
            break
        plan.append({"number": number, "question": item["question"], "fixes": fixes_for(item)})
        supported += 1
        parts_answered += sum(1 for part in item["parts"] if not part["answered"])

    return {
        "ready_now": score["percent"] >= TARGET_PERCENT and score["parts_percent"] >= TARGET_PERCENT,
        "plan": plan,
        "fix_count": sum(len(step["fixes"]) for step in plan),
        "percent_after": percent_of(supported, score["total"]),
        "parts_percent_after": percent_of(parts_answered, score["parts_total"]),
    }


# Run this file on its own to test it with fake replies:  python output_checker.py
if __name__ == "__main__":
    questions = ["Question one?", "Question two?"]
    good = {"answers": [
        {"question": "Question one?", "contradiction": "", "answer": "Yes.", "missing_info": "",
         "parts": [{"part": "Question one?", "answered": True, "evidence_quote": "a quote"}]},
        {"question": "Question two?", "contradiction": "", "answer": "", "missing_info": "Add delivery times.",
         "parts": [{"part": "Question two?", "answered": False, "evidence_quote": ""}]},
    ]}
    tests = {
        "good reply": json.dumps(good),
        "not JSON": "Sorry, I cannot help with that.",
        "wrong number of answers": json.dumps({"answers": good["answers"][:1]}),
        "part without true/false": json.dumps({"answers": [
            dict(good["answers"][0], parts=[{"part": "x", "answered": "maybe"}]), good["answers"][1]]}),
    }
    for name, reply in tests.items():
        try:
            answers, warnings = check_answers(parse_reply(reply), questions, "a quote", QuoteLog())
            print(f"{name}: OK, score = {coverage_score(answers)}")
        except OutputFormatError as error:
            print(f"{name}: Error: {error}")
