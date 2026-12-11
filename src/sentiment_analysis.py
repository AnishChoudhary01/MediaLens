"""Review-gated binary inference over a trusted collection, independent of any UI."""

import copy
import re
from datetime import datetime, timezone
from threading import RLock

from src.errors import ModelError, ValidationError
from src.predict_sentiment import predict_sentiment
from src.preprocess import MAX_BATCH_SIZE, validate_text

# Conservative abstention, not a complete Hindi/code-switching detector.
HINDI_CUES = frozenset(
    "aap aapka accha achha acha bahut bohot bhai hoga hain hamara humara kya kyun kyu "
    "nahi nahin nhi mujhe mera mere kaise kaisa abhi raha rahi rahe tum yeh woh dijiye".split()
)
POLICY_VERSION = "reviewed-english-v1"


def eligible(record):
    quality = record.get("quality", {})
    return (
        quality.get("eligible_reaction") is True
        and quality.get("content_type") == "reaction_candidate"
        and quality.get("event_relevance") in {"event_match", "context_match"}
    )


def english_gate(record):
    """Return an exclusion reason or None. Never replace source language/quality evidence."""
    label = record.get("language_label", "").casefold()
    if label and label not in {"en", "english", "english_candidate"}:
        return "language_not_supported_or_uncertain"
    evidence = record.get("language_evidence", {})
    for declared in (record.get("declared_languages", []), evidence.get("declared") or []):
        if not isinstance(declared, list) or any(
            not isinstance(code, str) or code.casefold().split("-")[0] != "en" for code in declared
        ):
            return "language_not_supported_or_uncertain"
    if evidence.get("detected") not in (None, "en"):
        return "language_not_supported_or_uncertain"
    try:
        cleaned = validate_text(record["original_text"])
    except ValidationError:
        return "invalid_or_non_english_text"
    words = re.findall(r"[a-z]+", cleaned)
    if len(words) < 4 or set(words) & HINDI_CUES:
        return "language_not_supported_or_uncertain"
    return None


class SentimentAnalyzer:
    def __init__(self, predictor=None):
        self.predictor = predictor if predictor is not None else predict_sentiment
        # The existing cached language identifier and model are shared within a worker.
        self._lock = RLock()

    def analyze(self, batch, reviewed):
        with self._lock:
            return self._analyze(batch, reviewed)

    def _analyze(self, batch, reviewed):
        records = batch["records"]
        keys = {(r["platform"], r["reaction_id"]) for r in records}
        if not isinstance(reviewed, set) or not reviewed <= keys:
            raise ValidationError("Review selection does not belong to this collection.")
        timestamp = datetime.now(timezone.utc).isoformat()
        outcomes, pending = [], []
        for record in records:
            key = (record["platform"], record["reaction_id"])
            approved = key in reviewed and eligible(record)
            reason = (
                "not_eligible"
                if not eligible(record)
                else "not_reviewed"
                if not approved
                else english_gate(record)
            )
            outcome = {
                "platform": key[0],
                "reaction_id": key[1],
                "status": "skipped",
                "sentiment": None,
                "reason": reason,
                "reviewed": approved,
                "reviewed_at": timestamp if approved else None,
                "english_validation": "not_checked" if not approved else "rejected" if reason else "accepted",
            }
            outcomes.append(outcome)
            if reason is None:
                pending.append((record, outcome))
        # No model access at all when the policy has excluded every record.
        for offset in range(0, len(pending), MAX_BATCH_SIZE):
            chunk = pending[offset : offset + MAX_BATCH_SIZE]
            texts = [record["original_text"] for record, _ in chunk]
            try:
                predicted = self.predictor(texts)
                labels = predicted["sentiment"].tolist()
                if (
                    len(labels) != len(texts)
                    or predicted["text"].tolist() != texts
                    or any(label not in {"Positive", "Negative"} for label in labels)
                ):
                    raise ModelError("Invalid binary model output.")
            except ModelError:
                raise
            except Exception as error:
                raise ModelError("Sentiment inference failed.") from error
            for (_, outcome), label in zip(chunk, labels, strict=True):
                outcome.update(status="analyzed", sentiment=label)
        counts = {
            "total": len(records),
            "eligible": sum(eligible(r) for r in records),
            "reviewed": sum(o["reviewed"] for o in outcomes),
            "analyzed": len(pending),
            "skipped": len(records) - len(pending),
            "Positive": sum(o["sentiment"] == "Positive" for o in outcomes),
            "Negative": sum(o["sentiment"] == "Negative" for o in outcomes),
        }
        return {
            "status": "ok" if pending else "insufficient_data",
            "model_id": "sentiment-v1",
            "policy_version": POLICY_VERSION,
            "generated_at": timestamp,
            "batch": copy.deepcopy(batch),
            "outcomes": outcomes,
            "counts": counts,
        }
