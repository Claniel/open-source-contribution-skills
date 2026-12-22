"""Turn a number of seconds into something a person can read."""

__version__ = "0.4.0"

UNITS = (("d", 86400), ("h", 3600), ("m", 60), ("s", 1))


def format_duration(seconds, parts=2):
    """Return a short text such as '1h 30m' with at most `parts` units."""
    seconds = int(seconds)
    if seconds < 0:
        raise ValueError("a duration cannot be negative")
    words = []
    for name, size in UNITS:
        if seconds > size:
            count, seconds = divmod(seconds, size)
            words.append(f"{count}{name}")
    return " ".join(words[:parts]) or "0s"
