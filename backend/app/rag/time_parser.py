import re
from typing import Optional

TIME_PATTERNS = {
    r"(\d+)\s*day": lambda m: int(m.group(1)),
    r"last\s+week": lambda m: 7,
    r"this\s+week": lambda m: 7,
    r"last\s+month": lambda m: 30,
    r"yesterday": lambda m: 1,
    r"today": lambda m: 1,
    # Arabic patterns
    r"آخر\s+(\d+)\s+(?:يوم|أيام)": lambda m: int(m.group(1)),
    r"آخر\s+يوم": lambda m: 1,
    r"الأسبوع\s+الماضي": lambda m: 7,
    r"أمس": lambda m: 1,
}


def extract_days_from_query(query: str) -> Optional[int]:
    """
    Extract a time window in days from a natural language query (English or Arabic).
    Returns None if no time expression is detected — caller keeps its existing filter.
    """
    query_lower = query.lower()
    for pattern, extractor in TIME_PATTERNS.items():
        m = re.search(pattern, query_lower)
        if m:
            return extractor(m)
    return None
