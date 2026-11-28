"""Freelancer profile: who you are, what you offer, what you charge.

The profile drives fit scoring (does the lead's service match what you
offer?) and budget scoring (is their budget at or above your minimum?).
It is a plain JSON file so the freelancer can edit it by hand if they like.
"""

from __future__ import annotations

import json
import os

DEFAULT_PROFILE = {
    "name": "Hasnaat Anjum",
    "title": "Freelance AI Automation & Frontend Developer",
    "services": [
        "Website Development",
        "AI Automation",
        "SEO",
        "Social Media Marketing",
        "Digital Marketing",
    ],
    "min_budget_minor": 50000,          # $500.00 in minor units
    "min_budget_currency": "USD",
    "min_hourly_minor": 1500,           # $15.00/hour
    "min_hourly_currency": "USD",
    "booking_link": "",
    "default_tone": "professional",
}

# The services the extractor can detect; profile services must be a subset
# of these names to match (see extract.SERVICES).
KNOWN_SERVICES = [
    "Website Development", "SEO", "Logo & Branding",
    "Social Media Marketing", "Video Editing", "eBay & Marketplace",
    "Graphic Design", "Copywriting", "AI Automation", "Digital Marketing",
]


def default_profile_path() -> str:
    home = os.path.expanduser("~")
    return os.path.join(home, ".lead-qualifier", "profile.json")


def load_profile(path: str | None = None) -> dict:
    """Load the profile JSON, falling back to the built-in default."""
    path = path or default_profile_path()
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        merged = dict(DEFAULT_PROFILE)
        merged.update(data)
        return merged
    return dict(DEFAULT_PROFILE)


def save_profile(profile: dict, path: str | None = None) -> str:
    """Save the profile JSON (creating the folder if needed)."""
    path = path or default_profile_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(profile, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return path


def validate_profile(profile: dict):
    """Return a list of problems with a profile, empty when it is fine."""
    problems = []
    if not profile.get("name"):
        problems.append("name is missing")
    services = profile.get("services") or []
    unknown = [s for s in services if s not in KNOWN_SERVICES]
    if unknown:
        problems.append("unknown services: %s (known: %s)"
                        % (", ".join(unknown), ", ".join(KNOWN_SERVICES)))
    if not services:
        problems.append("no services listed — fit scoring will be neutral")
    min_budget = profile.get("min_budget_minor")
    if min_budget is not None and (not isinstance(min_budget, int) or min_budget < 0):
        problems.append("min_budget_minor must be a non-negative integer (minor units)")
    return problems
