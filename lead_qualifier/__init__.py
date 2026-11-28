"""AI Lead Qualifier — score inbound freelance leads, flag the risky ones,
and draft the first reply. Free, offline, no API key needed."""

from .cli import VERSION, main, qualify_text

__version__ = VERSION

__all__ = ["VERSION", "__version__", "main", "qualify_text"]
