# AI Lead Qualifier

**Score every inbound freelance lead in seconds, spot the risky ones, and get a ready-to-send first reply.**

Freelancers get vague inquiries every day — "I need a website, what's your price?" — and each one costs ten minutes of reading, judging, and drafting a reply. Some of those leads are great. Some want free work, will only pay when *their* client pays, or expect unlimited revisions. This tool tells you which is which, before you spend the ten minutes.

Paste an inquiry (or a whole CSV of them) and get a **score out of 100**, a **verdict (Hot / Warm / Cold / Reject)**, the **red flags with the exact words that triggered them**, the **green flags**, the **questions you still need to ask**, and a **draft reply in your tone** — professional, friendly, or short.

## The problem it fills

Lead scoring lives inside paid CRMs (HubSpot, Pipedrive) or needs a large language model — an API key, an Ollama install, or a GPU. The free options are manual-entry web toys or generic prompt templates. Nothing free, local, and open-source scores a freelancer's *inbound inquiry* — budget, scope, timeline, fit, and tone — flags the classic freelancer traps, and drafts the first reply, with zero setup. That is the gap this tool fills.

## Features

- **Lead scoring (0–100, grade A–F)** across five dimensions with reasons for every point:
  - **Budget (25)** — stated amount vs. your minimum, ranges, hourly vs. project rates, cross-currency comparison (Rs. 150,000 ≈ $540)
  - **Scope (25)** — how clearly the work is described, and which service they actually want
  - **Timeline (15)** — real dates ("by 20 December"), relative dates ("in 2 weeks", "by Friday"), ASAP, flexible
  - **Fit (20)** — does the work match the services in your profile?
  - **Professionalism (15)** — name, contact details, referral, tone, minus red-flag penalties
- **Verdicts** — Hot (75+), Warm (55–74), Cold (35–54), Reject (under 35), each with a next step.
- **15 red flags** — free work / exposure, free sample / spec work, pay-when-paid, unlimited revisions, IP grab, price haggling, 24/7 availability, no budget, vague one-liner, and more. Every flag shows the exact snippet that triggered it and what to do about it.
- **High-severity cap** — a lead with a high-severity red flag can never score Hot or Warm, no matter how good the rest of the message looks.
- **8 green flags** — budget stated, deadline stated, referral, specific deliverables, long-term work, decision-maker, and more.
- **Reply drafts in 3 tones** — professional, friendly, short — plus a polite decline for Reject leads. Drafts use only facts found in the message; missing facts become questions to ask instead of guesses.
- **Batch mode** — score a CSV of inquiries and get Markdown, HTML, or CSV reports.
- **Lead pipeline** — save leads, move them through `new → replied → call → quoted → won/lost`, add notes, and see stats: win rate, average score of won vs. lost leads, most common red flags.
- **Freelancer profile** — your services, minimum budget, minimum hourly rate, booking link, default tone.
- **Money in integer minor units** — budgets never drift on floating point; USD, PKR, GBP, EUR, INR, AED.
- **100% local, no API key, no account, no uploads.** Python standard library only.

## Quick start

```bash
# No dependencies to install — Python 3.9+ only.
git clone https://github.com/hasnaat-anjum/ai-lead-qualifier.git
cd ai-lead-qualifier

# See it work on the 8 sample inquiries (1 Hot, 2 Warm, 3 Cold, 2 Reject)
python3 -m lead_qualifier demo

# Score one inquiry
python3 -m lead_qualifier qualify "Hi, I'm Sarah. I need a website redesign. Budget $1,200, deadline 20 December. sarah@example.com"

# Or paste it from a file
python3 -m lead_qualifier qualify --file inquiry.txt --save
```

## Usage

### Qualify one lead

```bash
python3 -m lead_qualifier qualify "YOUR INQUIRY TEXT"
python3 -m lead_qualifier qualify --file inquiry.txt --tone friendly --save
python3 -m lead_qualifier qualify --file inquiry.txt --format json   # machine-readable
python3 -m lead_qualifier qualify --file inquiry.txt --format md     # full report
cat inquiry.txt | python3 -m lead_qualifier qualify                  # stdin works too
```

Example output:

```
Score: 98/100 (Grade A) — Verdict: Hot
Reply today — this lead is ready to buy.

Score breakdown:
  Budget           25/25
      - Budget $1,200.00 stated (project basis).
      - Budget meets your minimum (full 25 pts).
  Scope            25/25
      - 90 words with a clear service (Website Development) and detail (25 pts).
  ...

Red flags: none
Green flags:
  + Budget stated, Deadline stated, Came by referral, ...

Questions to ask: none — the message covers everything needed.

Suggested reply:
Hi Sarah,
Thank you for contacting me about your website development project.
You mentioned a budget of $1,200.00. You mentioned a deadline of 20 December 2026.
Your message covers everything I need, so I will prepare a quote and share it shortly.
...
```

### Score a batch (CSV)

Your CSV needs an `inquiry` column (also accepts `message`, `text`, `body`). Optional `name`, `source` columns are used when present.

```bash
python3 -m lead_qualifier batch --input inquiries.csv --output report.md
python3 -m lead_qualifier batch --input inquiries.csv --format html --output report.html --save
python3 -m lead_qualifier batch --input inquiries.csv --format csv --output scored.csv
```

### Manage the pipeline

```bash
python3 -m lead_qualifier leads list                    # all leads
python3 -m lead_qualifier leads list --status quoted    # filter
python3 -m lead_qualifier leads list --verdict Hot
python3 -m lead_qualifier leads show 3                  # full record
python3 -m lead_qualifier leads update 3 --to replied --note "Sent quote"
python3 -m lead_qualifier leads update 3 --to quoted
python3 -m lead_qualifier leads update 3 --to won
python3 -m lead_qualifier leads note 3 --note "Called, very keen."
python3 -m lead_qualifier stats                          # win rate, averages, top red flags
```

Leads live in `~/.lead-qualifier/leads.json` (atomic saves with a `.bak` backup). Pass `--store path/to/leads.json` to use a different file.

### Set up your profile

```bash
python3 -m lead_qualifier profile show
python3 -m lead_qualifier profile set --name "Hasnaat Anjum" --min-budget "$500" --min-hourly "$15"
python3 -m lead_qualifier profile set --services "Website Development,SEO,AI Automation"
python3 -m lead_qualifier profile set --booking-link "https://cal.com/hasnaat" --tone friendly
```

The profile drives fit scoring (is the lead's service one you offer?) and budget scoring (is their budget at or above your minimum?). Defaults: minimum project budget $500, minimum hourly rate $15.

## Scoring rubric

| Dimension | Points | What earns them |
|---|---|---|
| Budget | 25 | Stated amount at/above your minimum (25), within half (18), far below (10), range (20), hourly rate vs. your minimum |
| Scope | 25 | 40+ words with a clear service (25), 20–39 words (15), under 15 words (5) |
| Timeline | 15 | Concrete date (15), relative date (12), flexible (10), only "ASAP" (6), none (0) |
| Fit | 20 | Service is one you offer (20), not offered (5), unclear (10) |
| Professionalism | 15 | Name, contact details, website, referral, greeting — minus red-flag penalties |

**Verdicts:** Hot 75+, Warm 55–74, Cold 35–54, Reject under 35. A high-severity red flag (free work, pay-when-paid, unlimited revisions, IP grab) caps the score at 54 — such a lead can never be Hot or Warm.

## Examples

The `examples/` folder has 8 sample inquiries covering the full range, plus the reports they produce:

| Sample | Score | Verdict | Why |
|---|---|---|---|
| `sample_inquiry_hot.txt` | 98 (A) | Hot | $1,200 budget, real deadline, referral, company website |
| `sample_inquiry_warm.txt` | 74 (C) | Warm | Real work, but $300 budget is below the $500 minimum |
| `sample_inquiry_warm_referral_pkr.txt` | 73 (C) | Warm | Referral + Rs. 100,000 budget, but logo work is not offered |
| `sample_inquiry_cold.txt` | 54 (D) | Cold | No budget, no timeline — needs qualifying first |
| `sample_inquiry_cold_haggle.txt` | 40 (F) | Cold | Haggling on price before the scope is even defined |
| `sample_inquiry_pay_when_paid.txt` | 54 (D) | Cold | Good budget and deadline, but payment depends on their client paying |
| `sample_inquiry_reject_exposure.txt` | 28 (F) | Reject | Wants free work for "exposure" |
| `sample_inquiry_reject_spec_work.txt` | 30 (F) | Reject | Demands a free sample before hiring |

- `examples/sample_inquiries.csv` — all 8 as a batch file
- `examples/sample_report.md` — full report for the Hot lead
- `examples/sample_batch_report.md` / `.html` / `.csv` — batch reports for all 8

## Tests

117 tests, standard library `unittest` only — no test framework to install:

```bash
python3 run_tests.py
```

## Project structure

```
ai-lead-qualifier/
├── lead_qualifier/
│   ├── __init__.py      # package entry, version
│   ├── __main__.py      # python -m lead_qualifier
│   ├── cli.py           # argparse commands: qualify, batch, leads, stats, profile, demo
│   ├── extract.py       # budget / timeline / contact / service / source extraction
│   ├── flags.py         # 15 red flags + 8 green flags (word-boundary matching)
│   ├── money.py         # integer minor-unit money, 6 currencies, ranges, k/m suffixes
│   ├── scoring.py       # 5-dimension rubric, verdicts, high-flag cap
│   ├── replies.py       # 3-tone reply drafts, polite decline, questions to ask
│   ├── profile.py       # freelancer profile (JSON, defaults included)
│   ├── store.py         # atomic JSON pipeline store, status workflow, stats
│   └── report.py        # Markdown / HTML / CSV report rendering
├── tests/               # 117 tests (money, extract, flags, scoring, replies, store, cli)
├── examples/            # 8 sample inquiries + generated reports
├── run_tests.py
├── requirements.txt     # empty — standard library only
└── README.md
```

## Who it helps

- **Freelancers** — stop spending ten minutes judging every vague inquiry; reply to the Hot ones first.
- **Agencies** — triage a shared inbox the same way, every time, with a paper trail.
- **Sellers and small businesses** — the same scoring works for any inbound request with a budget and a deadline.

## Honest limits

- This is rule-based analysis, not a language model: it finds what the message *says* (budget, dates, red-flag phrases), it does not understand nuance or sarcasm. Treat the score as a first read, not a final judgement.
- Currency conversion uses approximate fixed rates — close enough to compare a budget against your minimum, not for accounting.
- Dates like "by Friday" are resolved against today's date.

## License

MIT — free for personal and commercial use.
