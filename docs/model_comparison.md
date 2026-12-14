# Model comparison: gpt-4o-mini vs gpt-4.1

Test date: 14 December 2026. Same source, same 8 questions, same prompt, temperature 0.

| Check | gpt-4o-mini | gpt-4.1 |
|---|---|---|
| Q1 size advice: "we recommend sizing down" vs "choose one size larger" | Missed the contradiction, marked supported | Found it and quoted both statements |
| Q2 absorbency: "approx. 4 tampons" vs "up to 6 tampons on heavy days" | Missed the contradiction | Found it |
| Q6 delivery time | Invented "delivery takes one day" from "shipping tomorrow" | "The delivery time is not specified on this page" |
| AEO coverage score | 4 of 8 (50%) | 2 of 8 (25%) |
| Tokens per run | about 3,900 in / 950 out | about 4,000 in / 1,900 out |
| Cost per run | about 0.1 cent | about 2 cents |
| Time per run | about 10 seconds | about 20 seconds |

**Decision:** gpt-4.1. Finding contradictions and refusing unsupported claims is the core of the audit. gpt-4o-mini invented a delivery time and missed two contradictions, so its cheaper cost is not worth it. At about 2 cents per run, 50 runs cost about €1.

**Design change that came from this test:** the AI no longer chooses the status. It splits each question into parts and marks each part answered or not, with a quote. Python then decides the status with a fixed rule (output_checker.py, `decide_status`).
