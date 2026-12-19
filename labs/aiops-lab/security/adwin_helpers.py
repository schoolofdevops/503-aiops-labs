"""Pure helper for security/adwin.py, kept apart so the offline tests can import it without river or pandas."""


def near_midpoint(hits, mid, width):
    """The flagged sample numbers from the midpoint up to `width` samples after it."""
    return [h for h in hits if mid <= h <= mid + width]
