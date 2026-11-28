"""Command-line interface for AI Lead Qualifier.

Commands:
  qualify   Score one inquiry (text, --file, or stdin) and draft a reply.
  batch     Score every inquiry in a CSV file and write a report.
  leads     Manage the pipeline: list, show, update status, add a note.
  stats     Show pipeline statistics and the win rate.
  profile   Show or change your freelancer profile.
  demo      Run the 8 sample inquiries and print the summary table.

All commands work offline. Nothing is uploaded anywhere.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import date

from .extract import extract_facts
from .flags import detect_flags
from .money import format_money
from .profile import (KNOWN_SERVICES, default_profile_path, load_profile,
                      save_profile, validate_profile)
from .replies import draft_reply, questions_to_ask
from .report import batch_report_html, batch_report_md, lead_report_md, leads_to_csv
from .scoring import score_lead
from .store import (STATUSES, add_lead, add_note, compute_stats, get_lead,
                    load_store, save_store, update_status, default_store_path)

VERSION = "1.0.0"


def qualify_text(text: str, profile: dict, ref: date | None = None):
    """Qualify one inquiry and return (facts, result, reply, questions)."""
    facts = extract_facts(text, ref=ref)
    flags = detect_flags(facts)
    result = score_lead(facts, flags, profile)
    questions = questions_to_ask(facts, profile)
    reply = draft_reply(facts, result, profile, profile.get("default_tone", "professional"))
    return facts, result, reply, questions


def _row_from_qualification(lead_id, facts: dict, result: dict, status: str = "new"):
    contact = facts.get("contact", {})
    budget = facts.get("budget", {})
    return {
        "id": lead_id,
        "name": contact.get("name"),
        "email": contact.get("email"),
        "service": facts.get("service"),
        "budget": str(budget["amount"]) if budget.get("amount") else None,
        "timeline": facts.get("timeline", {}).get("label"),
        "score": result["score"],
        "grade": result["grade"],
        "verdict": result["verdict"],
        "red_flags": [f["label"] for f in result.get("red_flags", [])],
        "green_flags": [f["label"] for f in result.get("green_flags", [])],
        "status": status,
        "advice": result["advice"],
    }


def _print_analysis(facts: dict, result: dict, reply: str, questions, show_reply=True):
    print("Score: %d/100 (Grade %s) — Verdict: %s"
          % (result["score"], result["grade"], result["verdict"]))
    print(result["advice"])
    print()
    print("Score breakdown:")
    for name, dim in result["dimensions"].items():
        print("  %-16s %2d/%2d" % (name, dim["points"], dim["max"]))
        for reason in dim["reasons"]:
            print("      - %s" % reason)
    if result.get("red_flags"):
        print()
        print("Red flags:")
        for flag in result["red_flags"]:
            print("  ! [%s] %s — %s" % (flag["severity"], flag["label"], flag["explanation"]))
            if flag.get("evidence"):
                print('      "%s"' % flag["evidence"])
    if result.get("green_flags"):
        print()
        print("Green flags:")
        for flag in result["green_flags"]:
            print("  + %s — %s" % (flag["label"], flag["explanation"]))
    if questions:
        print()
        print("Questions to ask:")
        for question in questions:
            print("  ? %s" % question)
    if show_reply:
        print()
        print("Suggested reply:")
        print("-" * 60)
        print(reply)
        print("-" * 60)


def _read_text(args) -> str:
    if args.file:
        with open(args.file, "r", encoding="utf-8") as handle:
            return handle.read()
    if args.text:
        return args.text
    if not sys.stdin.isatty():
        return sys.stdin.read()
    print("Paste the inquiry, then press Ctrl+D (Ctrl+Z on Windows):", file=sys.stderr)
    return sys.stdin.read()


def cmd_qualify(args, profile: dict) -> int:
    text = _read_text(args)
    if not text.strip():
        print("Error: no inquiry text given.", file=sys.stderr)
        return 2
    facts, result, reply, questions = qualify_text(text, profile)
    tone = args.tone or profile.get("default_tone", "professional")
    reply = draft_reply(facts, result, profile, tone)

    if args.format == "json":
        print(json.dumps({
            "score": result["score"], "grade": result["grade"],
            "verdict": result["verdict"], "advice": result["advice"],
            "dimensions": {k: {"points": v["points"], "max": v["max"], "reasons": v["reasons"]}
                           for k, v in result["dimensions"].items()},
            "red_flags": result["red_flags"], "green_flags": result["green_flags"],
            "questions": questions, "reply": reply,
            "facts": {
                "name": facts["contact"].get("name"),
                "email": facts["contact"].get("email"),
                "service": facts.get("service"),
                "budget": str(facts["budget"]["amount"]) if facts["budget"].get("amount") else None,
                "timeline": facts["timeline"].get("label"),
                "source": facts.get("source"),
            },
        }, indent=2, default=str))
    elif args.format == "md":
        print(lead_report_md(facts, result, reply, questions))
    else:
        _print_analysis(facts, result, reply, questions)

    if args.save:
        store = load_store(args.store)
        lead = add_lead(store, facts, result, source=args.source)
        save_store(store, args.store)
        print()
        print("Saved as lead #%d (status: new)." % lead["id"])
    return 0


# CSV header aliases accepted by `batch`.
TEXT_COLUMNS = ["inquiry", "message", "text", "body", "lead"]
NAME_COLUMNS = ["name", "sender", "from", "client"]
SOURCE_COLUMNS = ["source", "channel", "where"]


def _pick_column(fieldnames, candidates):
    lowered = {name.lower().strip(): name for name in (fieldnames or [])}
    for candidate in candidates:
        if candidate in lowered:
            return lowered[candidate]
    return None


def cmd_batch(args, profile: dict) -> int:
    if not os.path.exists(args.input):
        print("Error: file not found: %s" % args.input, file=sys.stderr)
        return 2
    with open(args.input, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        text_col = _pick_column(fieldnames, TEXT_COLUMNS)
        name_col = _pick_column(fieldnames, NAME_COLUMNS)
        source_col = _pick_column(fieldnames, SOURCE_COLUMNS)
        if text_col is None:
            print("Error: CSV needs an inquiry column (one of: %s)."
                  % ", ".join(TEXT_COLUMNS), file=sys.stderr)
            return 2
        rows = []
        errors = []
        store = load_store(args.store) if args.save else None
        for line_no, row in enumerate(reader, start=2):
            text = (row.get(text_col) or "").strip()
            if not text:
                errors.append("line %d: empty inquiry, skipped" % line_no)
                continue
            facts, result, _reply, _questions = qualify_text(text, profile)
            if name_col and (row.get(name_col) or "").strip():
                facts["contact"]["name"] = (row.get(name_col) or "").strip()
            source = (row.get(source_col) or "").strip() if source_col else "csv"
            if args.save:
                lead = add_lead(store, facts, result, source=source or "csv")
                row_out = _row_from_qualification(lead["id"], facts, result)
            else:
                row_out = _row_from_qualification(line_no - 1, facts, result)
            rows.append(row_out)
        if args.save:
            save_store(store, args.store)

    stats = compute_stats(load_store(args.store))
    if args.format == "html":
        output = batch_report_html(rows, stats)
    elif args.format == "csv":
        output = leads_to_csv(rows)
    else:
        output = batch_report_md(rows, stats)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(output)
        print("Wrote %s (%d leads)." % (args.output, len(rows)))
    else:
        print(output)
    for error in errors:
        print("Warning: %s" % error, file=sys.stderr)
    hot = sum(1 for r in rows if r["verdict"] == "Hot")
    print("Qualified %d leads: %d Hot, %d Warm, %d Cold, %d Reject."
          % (len(rows), hot,
             sum(1 for r in rows if r["verdict"] == "Warm"),
             sum(1 for r in rows if r["verdict"] == "Cold"),
             sum(1 for r in rows if r["verdict"] == "Reject")))
    return 0


def cmd_leads(args, profile: dict) -> int:
    store = load_store(args.store)
    if args.action == "list":
        leads = store["leads"]
        if args.status:
            leads = [l for l in leads if l.get("status") == args.status]
        if args.verdict:
            leads = [l for l in leads if l.get("verdict") == args.verdict]
        if not leads:
            print("No leads yet. Run `qualify --save` or `batch --save` first.")
            return 0
        print("%-4s %-22s %-24s %-7s %-8s %-10s" % ("ID", "Name", "Service", "Score", "Verdict", "Status"))
        for lead in leads:
            print("%-4d %-22s %-24s %-7s %-8s %-10s" % (
                lead.get("id", 0), (lead.get("name") or "—")[:22],
                (lead.get("service") or "—")[:24],
                "%d (%s)" % (lead.get("score", 0), lead.get("grade", "")),
                lead.get("verdict", ""), lead.get("status", "")))
        return 0
    if args.action == "show":
        lead = get_lead(store, args.id)
        if lead is None:
            print("Error: no lead with id %d." % args.id, file=sys.stderr)
            return 2
        print(json.dumps(lead, indent=2, ensure_ascii=False))
        return 0
    if args.action == "update":
        try:
            lead = update_status(store, args.id, args.to, args.note or "")
        except ValueError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 2
        save_store(store, args.store)
        print("Lead #%d is now %s." % (lead["id"], lead["status"]))
        return 0
    if args.action == "note":
        try:
            lead = add_note(store, args.id, args.note)
        except ValueError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 2
        save_store(store, args.store)
        print("Note added to lead #%d." % lead["id"])
        return 0
    print("Error: unknown leads action: %s" % args.action, file=sys.stderr)
    return 2


def cmd_stats(args, profile: dict) -> int:
    stats = compute_stats(load_store(args.store))
    print("Pipeline: %d leads" % stats["total"])
    print("By status: %s" % ", ".join(
        "%s=%d" % (s, stats["by_status"].get(s, 0)) for s in STATUSES if stats["by_status"].get(s, 0)))
    print("By verdict: %s" % ", ".join(
        "%s=%d" % (v, c) for v, c in stats["by_verdict"].items() if c))
    if stats["win_rate"] is not None:
        print("Win rate: %s%% (%d won of %d decided)"
              % (stats["win_rate"], stats["won"], stats["decided"]))
    else:
        print("Win rate: no decided leads yet")
    if stats["avg_score_won"] is not None:
        print("Average score of won leads: %s" % stats["avg_score_won"])
    if stats["avg_score_lost"] is not None:
        print("Average score of lost leads: %s" % stats["avg_score_lost"])
    if stats["top_red_flags"]:
        print("Most common red flags:")
        for item in stats["top_red_flags"]:
            print("  - %s (%d)" % (item["flag"], item["count"]))
    return 0


def cmd_profile(args, profile: dict) -> int:
    path = args.profile or default_profile_path()
    if args.action == "show":
        print("Profile: %s" % path)
        print("  Name: %s" % profile.get("name"))
        print("  Title: %s" % profile.get("title"))
        print("  Services: %s" % ", ".join(profile.get("services") or []))
        min_budget = profile.get("min_budget_minor")
        if min_budget is not None:
            from .money import Money
            print("  Minimum budget: %s"
                  % format_money(Money(min_budget, profile.get("min_budget_currency", "USD"))))
        hourly = profile.get("min_hourly_minor")
        if hourly is not None:
            from .money import Money
            print("  Minimum hourly rate: %s"
                  % format_money(Money(hourly, profile.get("min_hourly_currency", "USD"))))
        print("  Booking link: %s" % (profile.get("booking_link") or "—"))
        print("  Default tone: %s" % profile.get("default_tone"))
        problems = validate_profile(profile)
        if problems:
            print("  Warnings:")
            for problem in problems:
                print("    - %s" % problem)
        return 0
    if args.action == "set":
        if args.name:
            profile["name"] = args.name
        if args.services:
            profile["services"] = [s.strip() for s in args.services.split(",") if s.strip()]
        if args.min_budget is not None:
            from .money import Money, parse_money
            money = parse_money(args.min_budget)
            if money is None:
                print("Error: could not parse budget: %s" % args.min_budget, file=sys.stderr)
                return 2
            profile["min_budget_minor"] = money.minor
            profile["min_budget_currency"] = money.currency
        if args.min_hourly is not None:
            from .money import Money, parse_money
            money = parse_money(args.min_hourly)
            if money is None:
                print("Error: could not parse hourly rate: %s" % args.min_hourly, file=sys.stderr)
                return 2
            profile["min_hourly_minor"] = money.minor
            profile["min_hourly_currency"] = money.currency
        if args.booking_link is not None:
            profile["booking_link"] = args.booking_link
        if args.tone:
            if args.tone not in ("professional", "friendly", "short"):
                print("Error: tone must be professional, friendly or short.", file=sys.stderr)
                return 2
            profile["default_tone"] = args.tone
        problems = validate_profile(profile)
        if problems:
            print("Warning: %s" % "; ".join(problems), file=sys.stderr)
        save_profile(profile, path)
        print("Profile saved to %s." % path)
        return 0
    print("Error: unknown profile action: %s" % args.action, file=sys.stderr)
    return 2


def cmd_demo(args, profile: dict) -> int:
    samples_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "examples")
    files = sorted(f for f in os.listdir(samples_dir)
                   if f.startswith("sample_inquiry_") and f.endswith(".txt"))
    if not files:
        print("Error: no sample inquiries found in %s" % samples_dir, file=sys.stderr)
        return 2
    print("AI Lead Qualifier — demo on %d sample inquiries" % len(files))
    print("%-28s %-24s %-7s %-8s %s" % ("Sample", "Service", "Score", "Verdict", "Top red flag"))
    for filename in files:
        with open(os.path.join(samples_dir, filename), "r", encoding="utf-8") as handle:
            text = handle.read()
        facts, result, _reply, _questions = qualify_text(text, profile)
        top_flag = result["red_flags"][0]["label"] if result["red_flags"] else "none"
        print("%-28s %-24s %-7s %-8s %s" % (
            filename.replace("sample_inquiry_", "").replace(".txt", ""),
            (facts.get("service") or "—")[:24],
            "%d (%s)" % (result["score"], result["grade"]),
            result["verdict"], top_flag))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lead-qualifier",
        description="Score inbound freelance leads, flag the risky ones, and draft the first reply. "
                    "Free, offline, no API key needed.")
    parser.add_argument("--version", action="version", version="lead-qualifier " + VERSION)
    parser.add_argument("--profile", default=None, help="path to profile JSON")
    parser.add_argument("--store", default=None, help="path to leads store JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("qualify", help="Score one inquiry and draft a reply.")
    p.add_argument("text", nargs="?", help="the inquiry text (or omit to read stdin)")
    p.add_argument("--file", help="read the inquiry from a file")
    p.add_argument("--tone", choices=["professional", "friendly", "short"],
                   help="reply tone (default: profile default)")
    p.add_argument("--format", choices=["text", "json", "md"], default="text",
                   help="output format")
    p.add_argument("--save", action="store_true", help="save the lead to the pipeline")
    p.add_argument("--source", default="manual", help="where the lead came from")
    p.set_defaults(func=cmd_qualify)

    p = sub.add_parser("batch", help="Score every inquiry in a CSV file.")
    p.add_argument("--input", required=True, help="CSV file with an inquiry column")
    p.add_argument("--output", help="write the report to this file")
    p.add_argument("--format", choices=["md", "html", "csv"], default="md",
                   help="report format")
    p.add_argument("--save", action="store_true", help="save the leads to the pipeline")
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser("leads", help="Manage the lead pipeline.")
    p.add_argument("action", choices=["list", "show", "update", "note"])
    p.add_argument("id", nargs="?", type=int, help="lead id (show/update/note)")
    p.add_argument("--status", help="filter by status (list)")
    p.add_argument("--verdict", help="filter by verdict (list)")
    p.add_argument("--to", help="new status (update)")
    p.add_argument("--note", help="note text (update/note)")
    p.set_defaults(func=cmd_leads)

    p = sub.add_parser("stats", help="Show pipeline statistics.")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("profile", help="Show or change your freelancer profile.")
    p.add_argument("action", choices=["show", "set"])
    p.add_argument("--name", help="your name")
    p.add_argument("--services", help="comma-separated services you offer")
    p.add_argument("--min-budget", help="minimum project budget, e.g. $500")
    p.add_argument("--min-hourly", help="minimum hourly rate, e.g. $15")
    p.add_argument("--booking-link", help="link for leads to book a call")
    p.add_argument("--tone", choices=["professional", "friendly", "short"],
                   help="default reply tone")
    p.set_defaults(func=cmd_profile)

    p = sub.add_parser("demo", help="Run the sample inquiries and show the scores.")
    p.set_defaults(func=cmd_demo)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    profile = load_profile(args.profile)
    return args.func(args, profile)


if __name__ == "__main__":
    sys.exit(main())
