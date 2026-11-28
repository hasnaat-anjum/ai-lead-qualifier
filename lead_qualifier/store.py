"""Lead pipeline store: every qualified lead, saved locally.

Leads live in one JSON file, written atomically (temp file + rename) with
a .bak copy of the previous version, so a crash mid-save never loses the
pipeline. Statuses follow a fixed workflow:

    new -> replied -> call -> quoted -> won
                                 -> lost
    new -> declined

A lead's history records every status change with a timestamp, so the
freelancer can see how long each lead sat at each stage.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone

STATUSES = ["new", "replied", "call", "quoted", "won", "lost", "declined"]

# Allowed next statuses for each current status.
TRANSITIONS = {
    "new": ["replied", "declined"],
    "replied": ["call", "quoted", "lost", "declined"],
    "call": ["quoted", "lost", "declined"],
    "quoted": ["won", "lost", "declined"],
    "won": [],
    "lost": ["replied"],      # a lost lead can come back
    "declined": ["replied"],  # a declined lead can be revived
}


def default_store_path() -> str:
    home = os.path.expanduser("~")
    return os.path.join(home, ".lead-qualifier", "leads.json")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_store() -> dict:
    return {"version": 1, "leads": []}


def load_store(path: str | None = None) -> dict:
    path = path or default_store_path()
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict) and "leads" in data:
            return data
    return new_store()


def save_store(store: dict, path: str | None = None) -> str:
    """Atomic save: write temp, keep a .bak of the old file, rename over."""
    path = path or default_store_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(store, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    if os.path.exists(path):
        shutil.copyfile(path, path + ".bak")
    os.replace(tmp_path, path)
    return path


def next_lead_id(store: dict) -> int:
    ids = [lead.get("id", 0) for lead in store.get("leads", [])]
    return (max(ids) if ids else 0) + 1


def add_lead(store: dict, facts: dict, result: dict, source: str = "manual",
             received: str | None = None) -> dict:
    """Add a qualified lead to the store and return the record."""
    contact = facts.get("contact", {})
    budget = facts.get("budget", {})
    timeline = facts.get("timeline", {})
    lead = {
        "id": next_lead_id(store),
        "received": received or _now_iso(),
        "source": source,
        "name": contact.get("name"),
        "email": contact.get("email"),
        "phone": contact.get("phone"),
        "website": contact.get("website"),
        "service": facts.get("service"),
        "budget": str(budget["amount"]) if budget.get("amount") else None,
        "budget_high": str(budget["high"]) if budget.get("high") else None,
        "budget_basis": budget.get("basis"),
        "timeline": timeline.get("label"),
        "score": result.get("score"),
        "grade": result.get("grade"),
        "verdict": result.get("verdict"),
        "red_flags": [f["label"] for f in result.get("red_flags", [])],
        "green_flags": [f["label"] for f in result.get("green_flags", [])],
        "status": "new",
        "notes": [],
        "text": facts.get("text", ""),
        "history": [{"at": _now_iso(), "status": "new", "note": "Lead qualified"}],
    }
    store["leads"].append(lead)
    return lead


def get_lead(store: dict, lead_id: int):
    for lead in store.get("leads", []):
        if lead.get("id") == lead_id:
            return lead
    return None


def update_status(store: dict, lead_id: int, new_status: str, note: str = "") -> dict:
    """Move a lead to a new status, enforcing the workflow transitions."""
    if new_status not in STATUSES:
        raise ValueError("Unknown status: %s (valid: %s)" % (new_status, ", ".join(STATUSES)))
    lead = get_lead(store, lead_id)
    if lead is None:
        raise ValueError("No lead with id %d" % lead_id)
    current = lead.get("status", "new")
    if new_status != current and new_status not in TRANSITIONS.get(current, []):
        raise ValueError("Cannot move a lead from %s to %s (allowed: %s)"
                         % (current, new_status, ", ".join(TRANSITIONS.get(current, [])) or "none"))
    if new_status != current:
        lead["status"] = new_status
        lead["history"].append({"at": _now_iso(), "status": new_status, "note": note or ""})
    return lead


def add_note(store: dict, lead_id: int, note: str) -> dict:
    lead = get_lead(store, lead_id)
    if lead is None:
        raise ValueError("No lead with id %d" % lead_id)
    lead["notes"].append({"at": _now_iso(), "text": note})
    return lead


def compute_stats(store: dict) -> dict:
    """Pipeline statistics: funnel, win rate, score averages, top red flags."""
    leads = store.get("leads", [])
    by_status = {s: 0 for s in STATUSES}
    by_verdict = {"Hot": 0, "Warm": 0, "Cold": 0, "Reject": 0}
    flag_counts = {}
    won_scores, lost_scores = [], []
    for lead in leads:
        by_status[lead.get("status", "new")] = by_status.get(lead.get("status", "new"), 0) + 1
        verdict = lead.get("verdict")
        if verdict in by_verdict:
            by_verdict[verdict] += 1
        for flag in lead.get("red_flags", []):
            flag_counts[flag] = flag_counts.get(flag, 0) + 1
        if lead.get("status") == "won" and isinstance(lead.get("score"), int):
            won_scores.append(lead["score"])
        if lead.get("status") == "lost" and isinstance(lead.get("score"), int):
            lost_scores.append(lead["score"])
    decided = by_status["won"] + by_status["lost"]
    win_rate = (by_status["won"] / decided * 100) if decided else None

    def _avg(values):
        return round(sum(values) / len(values), 1) if values else None

    top_flags = sorted(flag_counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    return {
        "total": len(leads),
        "by_status": by_status,
        "by_verdict": by_verdict,
        "won": by_status["won"],
        "lost": by_status["lost"],
        "decided": decided,
        "win_rate": round(win_rate, 1) if win_rate is not None else None,
        "avg_score_won": _avg(won_scores),
        "avg_score_lost": _avg(lost_scores),
        "top_red_flags": [{"flag": name, "count": count} for name, count in top_flags],
    }
