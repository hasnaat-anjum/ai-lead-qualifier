"""Report rendering: Markdown, HTML and CSV for leads and the pipeline.

The HTML report is a single self-contained file (inline CSS, no JavaScript,
no external files) so it can be emailed or opened anywhere. Nothing here
touches the network.
"""

from __future__ import annotations

import csv
import html
import io

from .money import format_money


def _esc(text) -> str:
    return html.escape(str(text) if text is not None else "")


def _flag_line(flag: dict) -> str:
    line = "- **%s** (%s): %s" % (flag["label"], flag.get("severity", ""), flag["explanation"])
    if flag.get("evidence"):
        line += '\n  > "%s"' % flag["evidence"]
    if flag.get("action"):
        line += "\n  - *Do this:* %s" % flag["action"]
    return line


def lead_report_md(facts: dict, result: dict, reply: str, questions) -> str:
    """Markdown report for a single qualified lead."""
    contact = facts.get("contact", {})
    budget = facts.get("budget", {})
    timeline = facts.get("timeline", {})
    lines = []
    lines.append("# Lead Qualification Report")
    lines.append("")
    lines.append("**Score:** %d/100 (Grade %s) — **Verdict: %s**"
                 % (result["score"], result["grade"], result["verdict"]))
    lines.append("")
    lines.append("> %s" % result["advice"])
    lines.append("")
    lines.append("## What the lead said")
    lines.append("")
    lines.append("```")
    lines.append(facts.get("text", "").strip())
    lines.append("```")
    lines.append("")
    lines.append("## Facts found")
    lines.append("")
    lines.append("- **Name:** %s" % (contact.get("name") or "—"))
    lines.append("- **Email:** %s" % (contact.get("email") or "—"))
    lines.append("- **Phone:** %s" % (contact.get("phone") or "—"))
    lines.append("- **Website:** %s" % (contact.get("website") or "—"))
    lines.append("- **Service:** %s" % (facts.get("service") or "—"))
    if budget.get("stated"):
        if budget.get("high") is not None:
            lines.append("- **Budget:** %s - %s (%s)"
                         % (format_money(budget["amount"]), format_money(budget["high"]),
                            budget.get("basis") or "project"))
        else:
            lines.append("- **Budget:** %s (%s)"
                         % (format_money(budget["amount"]), budget.get("basis") or "project"))
    else:
        lines.append("- **Budget:** not stated")
    lines.append("- **Timeline:** %s" % (timeline.get("label") or "not stated"))
    source = facts.get("source")
    lines.append("- **Source:** %s" % (
        "%s%s" % (source["kind"], " (%s)" % source["detail"] if source.get("detail") else "")
        if source else "—"))
    lines.append("- **Length:** %d words, %d question(s)" % (facts.get("words", 0), facts.get("questions", 0)))
    lines.append("")
    lines.append("## Score breakdown")
    lines.append("")
    for name, dim in result["dimensions"].items():
        lines.append("### %s — %d/%d" % (name, dim["points"], dim["max"]))
        for reason in dim["reasons"]:
            lines.append("- %s" % reason)
        lines.append("")
    if result.get("red_flags"):
        lines.append("## Red flags (%d)" % len(result["red_flags"]))
        lines.append("")
        for flag in result["red_flags"]:
            lines.append(_flag_line(flag))
        lines.append("")
    if result.get("green_flags"):
        lines.append("## Green flags (%d)" % len(result["green_flags"]))
        lines.append("")
        for flag in result["green_flags"]:
            lines.append("- **%s:** %s" % (flag["label"], flag["explanation"]))
        lines.append("")
    if questions:
        lines.append("## Questions to ask")
        lines.append("")
        for question in questions:
            lines.append("- %s" % question)
        lines.append("")
    lines.append("## Suggested reply")
    lines.append("")
    lines.append("```")
    lines.append(reply)
    lines.append("```")
    lines.append("")
    lines.append("*Generated locally by AI Lead Qualifier — no data left your machine.*")
    return "\n".join(lines)


def _verdict_badge(verdict: str) -> str:
    colors = {"Hot": "#15803d", "Warm": "#a16207", "Cold": "#0369a1", "Reject": "#b91c1c"}
    return '<span style="color:%s;font-weight:bold">%s</span>' % (colors.get(verdict, "#333"), verdict)


def leads_table_html(rows) -> str:
    """HTML table of scored leads (rows are dicts from batch qualification)."""
    out = ['<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse">',
           "<tr><th>#</th><th>Name</th><th>Service</th><th>Budget</th><th>Score</th>"
           "<th>Verdict</th><th>Red flags</th><th>Next step</th></tr>"]
    for row in rows:
        out.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d (%s)</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            _esc(row.get("id", "")),
            _esc(row.get("name") or "—"),
            _esc(row.get("service") or "—"),
            _esc(row.get("budget") or "—"),
            row.get("score", 0), _esc(row.get("grade", "")),
            _verdict_badge(row.get("verdict", "")),
            _esc(", ".join(row.get("red_flags", [])) or "none"),
            _esc(row.get("advice", "")),
        ))
    out.append("</table>")
    return "\n".join(out)


def batch_report_html(rows, stats: dict) -> str:
    """Self-contained HTML report for a batch of qualified leads."""
    hot = sum(1 for r in rows if r.get("verdict") == "Hot")
    warm = sum(1 for r in rows if r.get("verdict") == "Warm")
    avg = round(sum(r.get("score", 0) for r in rows) / len(rows), 1) if rows else 0
    parts = [
        "<!DOCTYPE html><html><head><meta charset='utf-8'>",
        "<title>Lead Qualification Batch Report</title></head>",
        "<body style='font-family:sans-serif;max-width:900px;margin:24px auto;padding:0 16px'>",
        "<h1>Lead Qualification Batch Report</h1>",
        "<p>%d leads qualified — %d Hot, %d Warm, average score %.1f/100.</p>"
        % (len(rows), hot, warm, avg),
        leads_table_html(rows),
        "<h2>Pipeline stats</h2>",
        "<p>Total leads in pipeline: %d. Won: %d. Lost: %d. Win rate: %s.</p>" % (
            stats.get("total", 0), stats.get("won", 0), stats.get("lost", 0),
            ("%s%%" % stats["win_rate"]) if stats.get("win_rate") is not None else "—"),
        "<p><em>Generated locally by AI Lead Qualifier — no data left your machine.</em></p>",
        "</body></html>",
    ]
    return "\n".join(parts)


def batch_report_md(rows, stats: dict) -> str:
    """Markdown report for a batch of qualified leads."""
    hot = sum(1 for r in rows if r.get("verdict") == "Hot")
    warm = sum(1 for r in rows if r.get("verdict") == "Warm")
    avg = round(sum(r.get("score", 0) for r in rows) / len(rows), 1) if rows else 0
    lines = ["# Lead Qualification Batch Report", "",
             "%d leads qualified — %d Hot, %d Warm, average score %.1f/100."
             % (len(rows), hot, warm, avg), "",
             "| # | Name | Service | Budget | Score | Verdict | Red flags | Next step |",
             "|---|------|---------|--------|-------|---------|-----------|-----------|"]
    for row in rows:
        lines.append("| %s | %s | %s | %s | %d (%s) | %s | %s | %s |" % (
            row.get("id", ""), row.get("name") or "—", row.get("service") or "—",
            row.get("budget") or "—", row.get("score", 0), row.get("grade", ""),
            row.get("verdict", ""), ", ".join(row.get("red_flags", [])) or "none",
            row.get("advice", "")))
    lines += ["", "## Pipeline stats", "",
              "- Total leads: %d" % stats.get("total", 0),
              "- Won: %d, Lost: %d" % (stats.get("won", 0), stats.get("lost", 0)),
              "- Win rate: %s" % (("%s%%" % stats["win_rate"])
                                  if stats.get("win_rate") is not None else "—")]
    if stats.get("top_red_flags"):
        lines.append("- Most common red flags: %s" % ", ".join(
            "%s (%d)" % (f["flag"], f["count"]) for f in stats["top_red_flags"]))
    lines.append("")
    lines.append("*Generated locally by AI Lead Qualifier — no data left your machine.*")
    return "\n".join(lines)


def leads_to_csv(rows) -> str:
    """CSV export of scored leads."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "name", "email", "service", "budget", "timeline",
                     "score", "grade", "verdict", "red_flags", "green_flags",
                     "status", "advice"])
    for row in rows:
        writer.writerow([
            row.get("id", ""), row.get("name") or "", row.get("email") or "",
            row.get("service") or "", row.get("budget") or "",
            row.get("timeline") or "", row.get("score", ""),
            row.get("grade", ""), row.get("verdict", ""),
            "; ".join(row.get("red_flags", [])),
            "; ".join(row.get("green_flags", [])),
            row.get("status", ""), row.get("advice", ""),
        ])
    return buffer.getvalue()
