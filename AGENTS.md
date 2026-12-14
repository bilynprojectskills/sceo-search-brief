# AGENTS.md

Instructions for AI coding agents (Codex, Claude Code and others) working in this repository.

## Project

SCEO.ai Search Brief: a one-source Python app that checks how well one ecommerce product page
answers customer questions (AEO) and how clear its facts are (GEO). The page comes from a web link,
pasted text, or the saved case study. It writes a search brief with results and solutions for the
store team. See README.md for the full description and decisions.

The owner is a beginner programmer. Keep the code simple and readable:
- Plain functions, clear names, short comments in plain English.
- No new frameworks or packages unless the owner asks. Current packages: `openai`, `python-dotenv`,
  `requests` and `beautifulsoup4` (web links), `gradio` (web app).
- Explain changes in plain language.

## Commands

```bash
pip install -r requirements.txt
python app.py                              # case study: one OpenAI call, about 3 US cents
python app.py --url <product link>         # fetch a page, AI suggests questions: two calls
python app.py --question "Is it vegan?"    # one question
python web_app.py                          # web version in the browser (Gradio)
python url_loader.py <product link>        # free of AI cost: shows the fetched source text
python source_loader.py                    # free: source inspection only
python prompt_builder.py                   # free: prints the prompt
python output_checker.py                   # free: tests the checks with fake replies
python quote_checker.py                    # free: tests the quote check
python question_suggester.py               # one small AI call: suggests questions for the case study
```

Run the free self-tests first. Run `python app.py` only when a change needs a real AI reply.

## Design rules (do not break these)

1. **The AI collects evidence; Python decides.** The AI returns question parts with quotes.
   Statuses, scores and the 80% plan are calculated in `output_checker.py`. Do not ask the AI for
   a status or a score.
2. **Every quote must be verified.** `quote_checker.py` checks each quote against the context sent
   to the AI. A quote that is not found does not count as evidence. Do not weaken this check.
3. **Never invent product facts.** Not in prompts, code, test data or the FAQ draft. Missing facts
   are reported as gaps for the brand to supply.
4. **Customer reviews are opinions.** They cannot make an answer "supported". Brand replies can.
5. **Direct injection, at most two AI calls per run.** Call 1 (`question_suggester.py`) suggests
   questions and sees ONLY the product name and the first 300 words, so it does not pick questions
   the page already answers. Call 2 (`prompt_builder.py`) gets the whole cleaned page. The sections in
   `EXCLUDED_SECTIONS` (source_loader.py) are left out on purpose.
6. **The prompt and the checker share one format.** If you change the JSON format in
   `prompt_builder.py`, update `output_checker.py`, `output_writer.py` and the self-tests too.
7. **`app.py` must always run.** Optional features must not break the main path. All steps live in
   `pipeline.py` (`run_check`); `app.py` and `web_app.py` only show the results. Put new logic in
   the pipeline or the modules, not in the screens.
8. **Clear error messages.** Source problems raise `SourceError`, AI call problems raise `LLMError`,
   format problems raise `OutputFormatError`. `app.py` prints them without a traceback.

## Data and secrets

- Never commit `.env` or any API key. Only `.env.example` holds variable names.
- `data/product_page_en.txt` is a saved snapshot. Do not replace it with a live fetch.
- `url_loader.py` fetches ONE page per user request: no crawling, no automatic retries. If a shop
  blocks the request (401, 403, 429, 503), respect it and tell the user to paste the text. Do not
  add code to get around a block (proxies, rotating browser names, retry loops).
- No personal data: no customer names, cities or social media handles in `data/` or `output/`.
  Do not add the original crawl PDF (it contains customer names; `*.pdf` is in `.gitignore`).

## Git

- Do not commit, push or open pull requests unless the owner asks.
- Do not add AI co-author lines to commits.

## When you change behaviour

Update README.md (decisions, run instructions, limitations) in the same change, and regenerate
`output/` with `python app.py` so the example brief matches the code.
