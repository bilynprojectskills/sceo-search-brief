# SCEO.ai Search Brief: AEO & GEO check for one product page

A one-source, NotebookLM-style Python app. You give it **one ecommerce product page** (a web link,
pasted page text, or the saved example). It checks how well the page answers **the questions shoppers
ask**, and writes a **search brief** with results and solutions for the store team. Every answer is
backed by a quote from the page, and Python checks that every quote is really there.

This is the Search module of **SCEO.ai** (Store Conversion Engine Optimization), my product
blueprint for Shopify brands, built as a one-day Ironhack mini project.

**Case study:** The Female Company, *Extra Strong – Brief – Seamless (Black)*, a public product page.
This project is not affiliated with The Female Company.

**Quick start** (after the [Setup](#setup), inside the project folder):
```bash
python app.py        # terminal version: the case study
python web_app.py    # web version: open http://127.0.0.1:7860
```

---

## Purpose and audience

**Audience:** the store owner and the ecommerce marketer.

**Problem:** shoppers now ask AI assistants (ChatGPT, Perplexity, Google AI answers) about products.
If the product page does not answer their questions clearly, the assistant gives a vague or wrong
answer, or recommends another product.

**What the app does:**
1. **Questions:** the AI suggests the questions shoppers ask about this type of product (or you use
   your own).
2. **AEO (answer engine optimization):** answers each question using only the page, and scores how
   much the page answers.
3. **GEO (generative engine optimization):** builds a sourced facts table, and lists conflicting
   statements and vague claims.
4. **Solutions:** the fewest fixes that bring the page to an 80% readiness target, and a
   ready-to-paste FAQ (with FAQPage structured data) built only from fully answered questions.

It never invents missing facts. When the page does not answer something, the brief says so and asks
the brand to supply it.

## Required decisions

| Decision | My answer |
|---|---|
| Source | One product page. Case study: The Female Company, *Extra Strong – Brief – Seamless (Black)*, saved as text in `data/product_page_en.txt`. Other pages: a web link or pasted page text |
| Question or content task | "How well does this page answer the questions shoppers ask?" The questions are suggested by the AI (call 1) or given by the user (the case study uses `data/customer_questions.txt`). Plus a GEO facts and claims check |
| Audience | Store owner and ecommerce marketer |
| Content artifact | Product brief: an AEO & GEO search brief with results and solutions |
| Output format | Markdown brief (`output/search_brief.md`), plus the raw result as JSON |
| LLM provider and model | OpenAI `gpt-4.1` for both calls (see [model comparison](docs/model_comparison.md)) |
| Context method | Direct injection |
| Why this context method fits one source | See below |
| One known limitation | Many big shops block automatic page fetching, so the user often has to paste the page text. And the model does not find every conflict in every run: the brief is a strong first check, not a complete audit |

**Why direct injection:** the case-study page is about 2,500 words (about 3,600 tokens) after
cleaning, which is less than 3% of what `gpt-4.1` can read in one call, so the whole page fits
easily. The questions need facts from many sections at once (fit note, size guide, reviews, brand
answers), and retrieval could miss a section that holds the second half of a contradiction. One call
with the whole page is also cheaper, faster and easier to reproduce than building and testing a
retrieval step in a one-day project.

**Context selection:** before sending the page, the app leaves out sections that are not about this
product. In the case study: *Recommended products* (other products with other prices and absorbency,
which the AI could mix up with this product) and *From the community* (photo captions, no product
facts). Fetched pages lose menus, footers and scripts. The kept and skipped sections are shown on
every run and listed in the brief.

**Why two AI calls, and why the question call sees only a summary:** call 1 suggests questions, call
2 checks the page. Call 1 sees only the product name and the first 300 words. If it saw the whole
page, it would mostly suggest questions the page already answers, and every page would score well.
Call 1 costs about 0.3 cents.

## Source description

**Case study (saved example):**
- **Page:** https://buy.thefemalecompany.com/en/products/period-panty-slip-seamless-black
- **Captured:** 14 December 2026, English storefront.
- **Content:** product details, fit note, shipping, money-back guarantee, description, materials,
  certifications, care, sustainability, size guide, review summary, the first page of reviews and
  the first four customer questions with brand answers.
- **How it was made:** I captured the page in a browser and saved the text in `data/`. The shop
  blocks automated requests (HTTP 429), and a saved snapshot gives the same result on every run.
- **Language:** the English storefront shows some sections in German. These are translated into
  English and marked `[translated from German]`.
- **Privacy:** customer names, cities and social media handles are removed. No private data is in
  the repository.

**Other pages:**
- **Web link:** the app fetches the one page (no crawling), reads the shop's structured product data
  (schema.org JSON-LD) if there is any, removes menus, footers and scripts, and turns headings into
  sections. Content that the page loads later with scripts (often reviews) can be missing.
- **Pasted text:** copy the product text from the browser and paste it. The app adds a simple header.
- Do not paste private data: the text is sent to OpenAI.

## Setup

Requires Python 3.10 or newer and an OpenAI API key.

```bash
# 1. Go to the project folder
cd sceo-search-brief

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows (PowerShell)
source .venv/Scripts/activate   # Windows (Git Bash / MSYS2)
source .venv/bin/activate       # macOS / Linux

# 3. Install the packages
pip install -r requirements.txt

# 4. Create your .env file and add your key
copy .env.example .env          # Windows (PowerShell)
cp .env.example .env            # Git Bash, macOS, Linux
```

### Required packages
| Package | Why |
|---|---|
| `openai` | Calls the language model |
| `python-dotenv` | Reads the API key from `.env` |
| `requests` | Fetches a product page from a web link |
| `beautifulsoup4` | Turns the page's HTML into text |
| `gradio` | The web app (`web_app.py`) |

### Required environment variables
| Variable | Example | Notes |
|---|---|---|
| `OPENAI_API_KEY` | `sk-...` | Your own key. Never commit `.env` |
| `OPENAI_MODEL` | `gpt-4.1` | Optional. Default is `gpt-4.1` |

## Run

### Terminal (main entry point: `app.py`)

```bash
# Case study: saved page + the 8 questions in data/customer_questions.txt (1 AI call)
python app.py

# A product page from a web link: the AI suggests the questions (2 AI calls)
python app.py --url https://shop.com/products/some-product

# Ask one question of your own
python app.py --question "Is it vegan?"

# Another page file, with AI-suggested questions
python app.py --page data/my_page.txt --suggest
```

The terminal shows each step: source inspection, the questions, the start of the selected context,
the AI call(s), the format and quote checks, the scores, and the saved files.

### Web app (for presentations: `web_app.py`)

```bash
python web_app.py
```

Opens in your browser at http://127.0.0.1:7860. It runs the same steps as `app.py` (both use
`pipeline.py`):

1. **Product page:** paste a link and click **Fetch page**, or paste the page text into the box, or
   click **Use saved example**. If the shop blocks the request, the app says so and explains how to
   paste the text instead.
2. **Customer questions:** click **✨ Suggest questions with AI**, then edit them. An empty box means
   the AI suggests them during the check.
3. **Run check:** a live progress log, then the results and solutions:
   - Score cards: question coverage, part coverage and the 80% target.
   - 📊 Answers · 📊 GEO facts · 🔧 Path to 80% · 🔧 Fix conflicts & claims · 🔧 FAQ draft ·
     🔍 Evidence · 📄 Full brief, and a download button for the brief.

**Show last saved result** loads the brief in `output/` without calling the AI: a backup when there is
no internet. The page shows the last saved result when it opens. The web app runs only on your own
computer.

**Troubleshooting:** if you see `FileNotFoundError` from `ssl.create_default_context`, your terminal
sets `SSL_CERT_FILE` to a file that does not exist (common in MSYS2 / Git Bash and Conda).
`ssl_fix.py` ignores that setting automatically and prints a note.

### Time and cost
| Run | AI calls | Time | Cost |
|---|---|---|---|
| Case study with saved questions | 1 | about 30 seconds | about 3 US cents |
| Web link or paste, AI-suggested questions | 2 | about 35 seconds | about 3.5 US cents |

## Output files

All files are saved in `output/`. Each run replaces them.

| File | What it is |
|---|---|
| `search_brief.md` | **The brief for the store team** (9 sections, see below) |
| `search_brief.json` | The raw, checked result: scores, plan, answers, facts, quote check |
| `context_sent.txt` | The exact page text sent to the AI (source evidence) |
| `last_failed_reply.txt` | Only if the AI reply fails the format check |

**Sections of the brief:** 1. AEO readiness score and path to 80% · 2. Answers by question, with
quotes · 3. GEO facts table · 4. Conflicting statements · 5. Vague claims · 6. Gaps to fix ·
7. FAQ draft with JSON-LD · 8. Quality checks · 9. How the brief was made.

**Result for the case study:** 3 of 8 questions fully answered (38%), 9 of 15 question parts
answered (60%). Not AEO-ready yet. About 5 to 6 fixes on 4 questions would reach the 80% target.

## How it works

```
web link ─▶ url_loader.py ─┐
pasted text ───────────────┼─▶ source_loader.py      clean, split into sections, select context
data/product_page_en.txt ──┘
                               question_suggester.py  AI call 1: questions (sees a summary only)
                               prompt_builder.py      role, task, audience, JSON format, rules
                               llm_client.py          OpenAI call (JSON mode, temperature 0)
                               output_checker.py      format check, status rule, scores, 80% plan
                               quote_checker.py       every quote must appear in the source
                               output_writer.py       brief (markdown), JSON, context file
pipeline.py  runs all the steps in order (run_check)
app.py       terminal version    ·    web_app.py  web version (Gradio)
```

**The AI collects evidence. Python makes the decisions.**
- The AI splits each question into parts and gives one exact quote for each answered part.
- Python checks every quote against the source. A quote that is not found does not count.
- Python decides each status with a fixed rule: all parts answered and no contradiction means
  *supported*, no part answered means *not supported*, anything in between means *partly supported*.
- Python calculates both scores and the path to 80%, so the numbers are always correct.
- Customer reviews are opinions: they cannot make an answer *supported*. Brand replies can.

## Error handling

| Case | What the user sees |
|---|---|
| Source file missing | `Error: Source file not found: data\missing.txt. Check the file name and the data/ folder.` |
| Source has no usable text | `Error: The source has no usable text (3 words of page text after cleaning)...` |
| Link without https:// | `Please enter a full web link that starts with https://` |
| Shop blocks the request (403) | `This shop blocks automatic fetching (status 403). Paste the page text instead, or use the saved example.` |
| Shop limits requests for a while (429) | `The shop is limiting requests right now (status 429, too many requests). Wait 30 seconds and click Fetch once more, or paste the page text instead.` |
| Page loads but has almost no text | `The page loaded, but it has almost no product text (it is probably built with scripts)...` |
| Double clicks while a job runs | Buttons are locked until the job is finished, so a second fetch or a second paid AI check cannot start |
| Page does not load or times out | A clear message, for example `The page did not answer within 20 seconds.` |
| No questions in the file | `Error: No questions found in ... Add one question per line.` |
| Question suggestion fails | The web app loads 8 general shop questions instead and says so |
| API key missing or wrong | `Error: OpenAI rejected the API key. Check OPENAI_API_KEY in your .env file.` |
| Rate limit, timeout, no internet, wrong model | A clear message for each, for example `Could not connect to OpenAI. Check your internet connection.` |
| Reply cut off | `Error: The AI reply was cut off before the end. Try fewer questions.` |
| Output does not match the format | For example `Expected 8 answers (one per question), but got 7.` The reply is saved to `output/last_failed_reply.txt` |
| Quote not found in the source | Not an error: the quote does not count as evidence, and the brief lists it in *Quality checks* |

Each module can be tested on its own, for example `python output_checker.py` (fake good and bad
replies), `python quote_checker.py` (sample quotes) or `python url_loader.py <link>`.

## Limitations

- **Many shops block automatic fetching.** Both shops I tested (The Female Company, & Other Stories)
  blocked the request (HTTP 429 and 403). For those shops, pasting the page text is the way in.
- **Fetched pages can miss content** that loads later with scripts, often reviews and Q&A.
- **Not every conflict, every run.** The fit-advice conflict is found every time. Others (4 vs 6
  tampons) are found in most runs but not all, even at temperature 0.
- **Q3 "heavy periods" is often marked not answered,** although a brand reply mentions heavy days.
- **FAQ wording is AI-written.** The quotes are checked by Python, but the answer text is not. One run
  wrote "Do not wash at 60°C" where the page only says "wash at 40°C". The brief asks for a review
  before publishing.
- **Suggested questions are AI guesses** about what shoppers ask, and change a little between runs.
  Real support tickets and search data would be better.
- **One snapshot.** The case-study brief reflects the page on 14 December 2026, not the live page.
- **A readiness score cannot guarantee** search rankings or AI citations.

## Next improvements

1. A **browser extension** that reads the page the user already has open, so no shop can block it.
2. A second, dedicated AI call that only looks for conflicting statements, to find them more reliably.
3. Read product pages through the Shopify API (with the store's permission).
4. Load questions from real support tickets, reviews and search queries.
5. Re-run the check after the brand adds the missing facts, and compare the scores.

## Project structure

```
sceo-search-brief/
├── README.md
├── AGENTS.md                 instructions for AI coding agents
├── app.py                    main entry point (terminal)
├── web_app.py                web version for presentations (Gradio)
├── pipeline.py               all steps in one function, used by both
├── url_loader.py             fetch a product page from a web link
├── source_loader.py          clean, split into sections, select context
├── question_suggester.py     AI call 1: suggest customer questions
├── prompt_builder.py         the check prompt (role, task, audience, format, rules)
├── llm_client.py             OpenAI call and error messages
├── output_checker.py         format check, status rule, scores, 80% plan
├── quote_checker.py          quote verification
├── output_writer.py          brief, JSON and context files
├── ssl_fix.py                ignores a broken SSL_CERT_FILE terminal setting (Windows)
├── data/
│   ├── product_page_en.txt   the case-study source
│   └── customer_questions.txt
├── output/                   generated brief (case-study example included)
├── docs/
│   └── model_comparison.md   gpt-4o-mini vs gpt-4.1
├── requirements.txt
└── .env.example
```
