import re


_CASE_CITATION_RE = re.compile(
    r"\b(?P<kind>crp|c\.?\s*r\.?\s*p\.?|clrp|c\.?\s*l\.?\s*r\.?\s*p\.?|cr\.?\s*p\.?)s?"
    r"\s*(?:no\.?\s*)?[\s._/-]*(?P<number>\d{1,5})\s*[/._-]\s*(?P<year>\d{2,4})\b",
    re.IGNORECASE,
)
_CASE_OUTCOME_QUERY_RE = re.compile(
    r"\b(?:decid(?:e|ed|es|ing)|decision|ruling|outcome|disposition|"
    r"judg(?:ment|ement)|held)\b",
    re.IGNORECASE,
)
_CASE_DISPOSITION_RE = re.compile(
    r"\b(?:held|allowed|dismissed|set\s+aside|quashed?|affirmed|upheld|reversed|"
    r"remanded|disposed\s+of|rejected|granted|refused|maintained|vacated|"
    r"annulled|convicted|acquitted|ordered|directed)\b",
    re.IGNORECASE,
)


def extract_case_citations(text: str) -> set[tuple[str, str, str]]:
    citations = set()
    for match in _CASE_CITATION_RE.finditer(text):
        kind = re.sub(r"[^a-z]", "", match.group("kind").lower()).rstrip("s")
        number = str(int(match.group("number")))
        year = match.group("year")[-2:]
        citations.add((kind, number, year))
    return citations


def is_case_outcome_query(query: str) -> bool:
    return bool(_CASE_OUTCOME_QUERY_RE.search(query))


def has_case_disposition(text: str) -> bool:
    return bool(_CASE_DISPOSITION_RE.search(text))
