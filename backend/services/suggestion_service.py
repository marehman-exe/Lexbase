# suggestion_service.py — extract keyphrases from indexed chunks using TF-IDF.
#
# Called once after a document finishes ingestion (status → ready).
# Replaces any existing suggestions for that document so re-ingestion stays clean.
#
# Algorithm:
#   1. Collect the text of all chunks belonging to this document.
#   2. Run sklearn TfidfVectorizer with n-gram range (1,3) to score unigrams,
#      bigrams and trigrams.
#   3. Rank phrases, filter numeric/OCR noise, and turn useful topics into short
#      question prompts tied to the document text.
#
# The firm_id is always taken from the document row — never from the caller.

# uuid for generating unique row IDs, logging for non-fatal error reporting
import uuid
import logging
import re

# SQLAlchemy Session type used for database queries and inserts
from sqlalchemy.orm import Session

# ORM models for chunks, documents, and suggested query chip rows
from models.orm import Chunk, Document, SuggestedQuery

# Module-level logger for recording suggestion generation outcomes
logger = logging.getLogger(__name__)

# How many suggestion chips to produce per document
MAX_PER_DOC = 8

# A small list of legal stop-words that TF-IDF alone won't suppress because
# they appear in every document but carry no query intent.
_EXTRA_STOP = {
    "shall", "herein", "hereof", "thereof", "therein", "pursuant",
    "section", "article", "clause", "paragraph", "agreement", "party",
    "parties", "date", "page", "including", "without", "limitation",
    "provided", "notwithstanding", "ii", "iii", "iv", "vi", "vii",
    "dated", "document", "documents",
}

_CASE_CITATION = re.compile(r"^(?:crp|crps)\s+(\d{1,5})\s+(\d{2,4})$", re.IGNORECASE)
_APPROVED_QUESTIONS = {
    "what order did the court make?",
    "what notice is required to terminate the agreement?",
    "when can the agreement be terminated?",
    "what notice period or requirements apply?",
    "what evidence did the court rely on?",
    "what grounds were raised, and how did the court rule?",
    "what deadline or limitation period applies?",
    "which court has jurisdiction over the matter?",
    "who is liable, and what damages or indemnity apply?",
    "what payment or fee obligations apply?",
    "what terms govern renewal of the agreement?",
    "what duties or obligations does the document impose?",
}


def _question_for_phrase(phrase: str) -> str | None:
    """Map a document-derived legal topic to a focused research question."""
    phrase = phrase.strip().rstrip("?")
    lower_phrase = phrase.lower()
    if f"{lower_phrase}?" in _APPROVED_QUESTIONS:
        return f"{phrase}?"
    approved_citation = re.fullmatch(
        r"what did the court decide in crp (\d{1,5})/(\d{2,4})",
        lower_phrase,
    )
    if approved_citation:
        return f"What did the court decide in CRP {approved_citation.group(1)}/{approved_citation.group(2)}?"

    for prefix in (
        "what do the documents say about ",
        "how does the document address ",
        "what does the document say about ",
    ):
        if lower_phrase.startswith(prefix):
            phrase = phrase[len(prefix):]
            lower_phrase = phrase.lower()
            break

    citation = _CASE_CITATION.fullmatch(lower_phrase)
    if citation:
        question = f"What did the court decide in CRP {citation.group(1)}/{citation.group(2)}?"
    else:
        words = [
            word.strip(".,:;()[]{}")
            for word in lower_phrase.split()
        ]
        words = [word for word in words if word and word not in _EXTRA_STOP]
        topics = set(words)

        if {"court", "order"}.issubset(topics):
            question = "What order did the court make?"
        elif {"termination", "notice"}.issubset(topics):
            question = "What notice is required to terminate the agreement?"
        elif "termination" in topics:
            question = "When can the agreement be terminated?"
        elif "notice" in topics:
            question = "What notice period or requirements apply?"
        elif topics.intersection({"evidence", "proof", "witness"}):
            question = "What evidence did the court rely on?"
        elif topics.intersection({"petition", "appeal", "revision"}):
            question = "What grounds were raised, and how did the court rule?"
        elif topics.intersection({"limitation", "deadline", "time"}):
            question = "What deadline or limitation period applies?"
        elif "jurisdiction" in topics:
            question = "Which court has jurisdiction over the matter?"
        elif topics.intersection({"liability", "indemnity", "damages"}):
            question = "Who is liable, and what damages or indemnity apply?"
        elif topics.intersection({"payment", "rent", "fee"}):
            question = "What payment or fee obligations apply?"
        elif "renewal" in topics and topics.intersection({"lease", "contract", "agreement"}):
            question = "What terms govern renewal of the agreement?"
        else:
            return None

    # Ensure the generated question passes the same legal-intent guard as search.
    from services.query_guard import is_off_topic
    off_topic, _ = is_off_topic(question)
    if off_topic:
        return None
    return question


def _questions_from_document(texts: list[str], ranked_phrases: list[str]) -> list[str]:
    """Build only questions supported by identifiable legal topics in this document."""
    corpus = " ".join(texts).lower()
    questions: list[str] = []
    for match in re.finditer(r"\bcrps?\s+(\d{1,5})[/\s]+(\d{2,4})\b", corpus):
        question = f"What did the court decide in CRP {match.group(1)}/{match.group(2)}?"
        if question not in questions:
            questions.append(question)
        if len(questions) >= MAX_PER_DOC:
            return questions

    cues = (
        (r"\b(court|judge)\b.{0,80}\b(order|ordered|decree)\b|\b(order|decree)\b.{0,80}\b(court|judge)\b",
         "What order did the court make?"),
        (r"\b(appeal|petition|revision)\b",
         "What grounds were raised, and how did the court rule?"),
        (r"\b(evidence|proof|witness|testimony)\b",
         "What evidence did the court rely on?"),
        (r"\b(limitation period|time limit|deadline|within \w+ days)\b",
         "What deadline or limitation period applies?"),
        (r"\b(shall|must|is required to|are required to|obligation|duty)\b",
         "What duties or obligations does the document impose?"),
        (r"\b(notice|termination)\b",
         "What notice is required to terminate the agreement?"),
        (r"\b(jurisdiction|territorial jurisdiction)\b",
         "Which court has jurisdiction over the matter?"),
        (r"\b(liability|indemnity|damages)\b",
         "Who is liable, and what damages or indemnity apply?"),
    )
    for pattern, question in cues:
        if re.search(pattern, corpus, re.IGNORECASE) and question not in questions:
            questions.append(question)
        if len(questions) >= MAX_PER_DOC:
            return questions

    for phrase in ranked_phrases:
        question = _question_for_phrase(phrase)
        if question and question not in questions:
            questions.append(question)
        if len(questions) >= MAX_PER_DOC:
            break
    return questions


# Extract TF-IDF keyphrases from a document's chunks and save them as suggestions
def generate_suggestions(db: Session, document_id: uuid.UUID) -> None:
    """
    Extract keyphrases from document_id's chunks and store them as
    SuggestedQuery rows.  Existing rows for this document are deleted first
    so re-ingestion is idempotent.

    Silently skips if the document has no chunks (should not normally happen).
    """
    try:
        # Lazily import sklearn to avoid hard dependency at module import time
        from sklearn.feature_extraction.text import TfidfVectorizer  # lazy import
        import numpy as np
    except ImportError:
        logger.warning("scikit-learn not available — skipping suggestion generation")
        return

    # Look up the document row to obtain its firm_id for the suggestion rows
    doc: Document | None = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        return

    # Fetch the text of every chunk belonging to this document
    chunks = (
        db.query(Chunk.text)
        .filter(Chunk.document_id == document_id)
        .all()
    )
    if not chunks:
        return

    # Collect all chunk texts into a plain list for TF-IDF fitting
    texts = [row.text for row in chunks]

    # Delete stale suggestions for this document before writing new ones
    db.query(SuggestedQuery).filter(
        SuggestedQuery.document_id == document_id
    ).delete(synchronize_session=False)

    try:
        # Configure TF-IDF to score 1-to-3-gram phrases across all chunks
        vec = TfidfVectorizer(
            ngram_range=(1, 3),
            stop_words="english",
            max_features=200,
            min_df=1,          # phrase must appear in at least 1 chunk
            sublinear_tf=True, # log-scale term frequency
        )
        # Fit the vectoriser on all chunk texts and transform them into a matrix
        tfidf_matrix = vec.fit_transform(texts)
        feature_names = vec.get_feature_names_out()

        # Sum TF-IDF scores across all chunks → importance per phrase
        scores = np.asarray(tfidf_matrix.sum(axis=0)).flatten()
        # Sort phrase indices from highest to lowest importance score
        ranked_indices = scores.argsort()[::-1]  # descending

        ranked_phrases = [feature_names[idx] for idx in ranked_indices]
        selected = _questions_from_document(texts, ranked_phrases)

        # Build ORM row objects for each selected suggestion phrase
        rows = [
            SuggestedQuery(
                id=uuid.uuid4(),
                firm_id=doc.firm_id,
                document_id=doc.id,
                query_text=question,
            )
            for question in selected
        ]
        # Save all suggestion rows to the database in one operation
        db.bulk_save_objects(rows)
        db.commit()
        logger.info(
            "suggestion_service: %d research questions generated for document %s",
            len(rows), document_id,
        )

    except Exception as exc:
        # Never let suggestion failure break ingestion
        db.rollback()
        logger.warning("suggestion_service failed for %s: %s", document_id, exc)
