"""
Blind Screening Anonymizer
============================
Detects and redacts PII from resume text using pattern matching + NLP-light rules.
Designed to be fast and dependency-light (no heavy ML at runtime for anonymization).

Supported PII types:
  - PERSON_NAME      → [CANDIDATE]
  - EMAIL            → [EMAIL_REDACTED]
  - PHONE            → [PHONE_REDACTED]
  - ADDRESS          → [ADDRESS_REDACTED]
  - AGE / DOB        → [AGE_REDACTED]
  - GENDER           → [GENDER_NEUTRAL] (pronoun normalization)
  - URL / PHOTO      → [URL_REDACTED]
  - NATIONAL_ID      → [ID_REDACTED]
  - LINKEDIN_URL     → [PROFILE_REDACTED]
"""

import re
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Regex patterns (compiled once at module load)
# ─────────────────────────────────────────────

_PATTERNS: Dict[str, re.Pattern] = {
    # Email
    "EMAIL": re.compile(
        r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b",
        re.IGNORECASE
    ),
    # Phone (India + international formats)
    "PHONE": re.compile(
        r"(\+?\d[\d\s\-\(\)]{7,}\d)",
        re.IGNORECASE
    ),
    # LinkedIn
    "LINKEDIN": re.compile(
        r"(https?://)?(www\.)?linkedin\.com/in/[\w\-/]+",
        re.IGNORECASE
    ),
    # Generic URL
    "URL": re.compile(
        r"https?://[^\s\"'>]+",
        re.IGNORECASE
    ),
    # Age: "Age: 28", "28 years old", "DOB: 01/01/1990"
    "AGE_EXPLICIT": re.compile(
        r"\b(age|aged|dob|date\s+of\s+birth)\s*[:\-]?\s*[\d/\-]+",
        re.IGNORECASE
    ),
    "AGE_PHRASE": re.compile(
        r"\b\d{1,2}\s*(years?\s*old|yr\s*old)\b",
        re.IGNORECASE
    ),
    # Date of birth patterns
    "DOB_DATE": re.compile(
        r"\b(0?[1-9]|[12]\d|3[01])[\/\-](0?[1-9]|1[0-2])[\/\-](19|20)\d{2}\b"
    ),
    # Address-like patterns (simplified)
    "ADDRESS": re.compile(
        r"\b\d{1,5}\s+[A-Za-z0-9\s,\.]+(?:street|st|avenue|ave|road|rd|lane|ln|"
        r"drive|dr|blvd|boulevard|nagar|colony|sector|phase)\b",
        re.IGNORECASE
    ),
    # PIN codes / Zip codes
    "PINCODE": re.compile(r"\b[1-9]\d{5}\b|\b\d{5}(?:-\d{4})?\b"),
    # National ID (Aadhaar-like, SSN-like)
    "NATIONAL_ID": re.compile(
        r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b"
    ),
    # Gender mentions
    "GENDER_HE": re.compile(r"\b(he|him|his)\b", re.IGNORECASE),
    "GENDER_SHE": re.compile(r"\b(she|her|hers)\b", re.IGNORECASE),
    "GENDER_FIELD": re.compile(
        r"\b(gender|sex)\s*[:\-]\s*(male|female|m|f|other|prefer not to say)\b",
        re.IGNORECASE
    ),
    # Marital status
    "MARITAL": re.compile(
        r"\b(marital\s+status|married|single|divorced|widowed)\b",
        re.IGNORECASE
    ),
    # Nationality / religion (can introduce bias)
    "NATIONALITY_FIELD": re.compile(
        r"\b(nationality|religion|caste)\s*[:\-]\s*[\w\s]+",
        re.IGNORECASE
    ),
}

# Common name-indicating phrases (heuristic)
_NAME_PREFIXES = re.compile(
    r"\b(Mr\.?|Mrs\.?|Ms\.?|Dr\.?|Prof\.?)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})",
    re.IGNORECASE
)
_NAME_HEADER = re.compile(
    r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\s*$",
    re.MULTILINE
)


# ─────────────────────────────────────────────
# Replacement tokens
# ─────────────────────────────────────────────

_REPLACEMENTS = {
    "EMAIL": "[EMAIL_REDACTED]",
    "PHONE": "[PHONE_REDACTED]",
    "LINKEDIN": "[PROFILE_REDACTED]",
    "URL": "[URL_REDACTED]",
    "AGE_EXPLICIT": "[AGE_REDACTED]",
    "AGE_PHRASE": "[AGE_REDACTED]",
    "DOB_DATE": "[DOB_REDACTED]",
    "ADDRESS": "[ADDRESS_REDACTED]",
    "PINCODE": "[PINCODE_REDACTED]",
    "NATIONAL_ID": "[ID_REDACTED]",
    "GENDER_HE": "they",
    "GENDER_SHE": "they",
    "GENDER_FIELD": "[GENDER_REDACTED]",
    "MARITAL": "[PERSONAL_INFO_REDACTED]",
    "NATIONALITY_FIELD": "[PERSONAL_INFO_REDACTED]",
    "NAME_PREFIX": "[CANDIDATE]",
    "NAME_HEADER": "[CANDIDATE]",
}


@dataclass
class AnonymizationResult:
    """Result of anonymization pass."""
    anonymized_text: str
    pii_detected: Dict[str, int] = field(default_factory=dict)
    rules_applied: List[str] = field(default_factory=list)
    original_length: int = 0
    anonymized_length: int = 0

    @property
    def pii_types_found(self) -> List[str]:
        return [k for k, v in self.pii_detected.items() if v > 0]


class ResumeAnonymizer:
    """
    Stateless anonymizer — thread-safe, can be shared across requests.
    
    Usage:
        anonymizer = ResumeAnonymizer(config)
        result = anonymizer.anonymize(raw_text)
    """

    def __init__(self, config: Optional[Dict] = None):
        """
        Args:
            config: Dict with boolean flags:
                anonymize_name, anonymize_email, anonymize_phone,
                anonymize_age, anonymize_gender, anonymize_address,
                anonymize_url, anonymize_national_id, anonymize_marital,
                anonymize_nationality
        """
        cfg = config or {}
        self.rules = {
            "anonymize_name":        cfg.get("anonymize_name", True),
            "anonymize_email":       cfg.get("anonymize_email", True),
            "anonymize_phone":       cfg.get("anonymize_phone", True),
            "anonymize_age":         cfg.get("anonymize_age", True),
            "anonymize_gender":      cfg.get("anonymize_gender", True),
            "anonymize_address":     cfg.get("anonymize_address", True),
            "anonymize_url":         cfg.get("anonymize_url", True),
            "anonymize_national_id": cfg.get("anonymize_national_id", True),
            "anonymize_marital":     cfg.get("anonymize_marital", True),
            "anonymize_nationality": cfg.get("anonymize_nationality", True),
        }

    def anonymize(self, text: str) -> AnonymizationResult:
        """
        Apply all enabled anonymization rules to the input text.
        Returns AnonymizationResult with anonymized text and metadata.
        """
        if not text or not text.strip():
            raise ValueError("Resume text cannot be empty")

        result = AnonymizationResult(
            anonymized_text=text,
            original_length=len(text)
        )

        text = result.anonymized_text

        # Order matters — most specific first to avoid double-replacement

        # 1. Email (before URL, as emails contain @)
        if self.rules["anonymize_email"]:
            text, count = self._replace_pattern(text, "EMAIL")
            result.pii_detected["EMAIL"] = count
            if count:
                result.rules_applied.append("anonymize_email")

        # 2. LinkedIn (before generic URL)
        if self.rules["anonymize_url"]:
            text, count = self._replace_pattern(text, "LINKEDIN")
            result.pii_detected["LINKEDIN"] = count
            text, url_count = self._replace_pattern(text, "URL")
            result.pii_detected["URL"] = url_count
            if count or url_count:
                result.rules_applied.append("anonymize_url")

        # 3. Phone
        if self.rules["anonymize_phone"]:
            text, count = self._replace_pattern(text, "PHONE")
            result.pii_detected["PHONE"] = count
            if count:
                result.rules_applied.append("anonymize_phone")

        # 4. National ID
        if self.rules["anonymize_national_id"]:
            text, count = self._replace_pattern(text, "NATIONAL_ID")
            result.pii_detected["NATIONAL_ID"] = count
            if count:
                result.rules_applied.append("anonymize_national_id")

        # 5. Age / DOB
        if self.rules["anonymize_age"]:
            text, c1 = self._replace_pattern(text, "AGE_EXPLICIT")
            text, c2 = self._replace_pattern(text, "AGE_PHRASE")
            text, c3 = self._replace_pattern(text, "DOB_DATE")
            total = c1 + c2 + c3
            result.pii_detected["AGE_DOB"] = total
            if total:
                result.rules_applied.append("anonymize_age")

        # 6. Address
        if self.rules["anonymize_address"]:
            text, c1 = self._replace_pattern(text, "ADDRESS")
            text, c2 = self._replace_pattern(text, "PINCODE")
            total = c1 + c2
            result.pii_detected["ADDRESS"] = total
            if total:
                result.rules_applied.append("anonymize_address")

        # 7. Gender
        if self.rules["anonymize_gender"]:
            text, c1 = self._replace_pattern(text, "GENDER_FIELD")
            text, c2 = self._replace_pattern(text, "GENDER_HE")
            text, c3 = self._replace_pattern(text, "GENDER_SHE")
            total = c1 + c2 + c3
            result.pii_detected["GENDER"] = total
            if total:
                result.rules_applied.append("anonymize_gender")

        # 8. Marital status
        if self.rules["anonymize_marital"]:
            text, count = self._replace_pattern(text, "MARITAL")
            result.pii_detected["MARITAL"] = count

        # 9. Nationality / religion / caste
        if self.rules["anonymize_nationality"]:
            text, count = self._replace_pattern(text, "NATIONALITY_FIELD")
            result.pii_detected["NATIONALITY"] = count

        # 10. Name (last — most likely to cause false positives)
        if self.rules["anonymize_name"]:
            text, c1 = self._replace_name_prefix(text)
            text, c2 = self._replace_name_header(text)
            total = c1 + c2
            result.pii_detected["NAME"] = total
            if total:
                result.rules_applied.append("anonymize_name")

        result.anonymized_text = text.strip()
        result.anonymized_length = len(result.anonymized_text)
        return result

    # ── private helpers ──────────────────────────────────────────────

    @staticmethod
    def _replace_pattern(text: str, key: str) -> Tuple[str, int]:
        """Replace all matches for a named pattern. Returns (new_text, match_count)."""
        pattern = _PATTERNS[key]
        replacement = _REPLACEMENTS[key]
        matches = pattern.findall(text)
        new_text = pattern.sub(replacement, text)
        return new_text, len(matches)

    @staticmethod
    def _replace_name_prefix(text: str) -> Tuple[str, int]:
        """Replace 'Mr. John Smith' → '[CANDIDATE]'."""
        matches = _NAME_PREFIXES.findall(text)
        new_text = _NAME_PREFIXES.sub(_REPLACEMENTS["NAME_PREFIX"], text)
        return new_text, len(matches)

    @staticmethod
    def _replace_name_header(text: str) -> Tuple[str, int]:
        """
        Replace standalone title-cased name on its own line (common in resumes).
        'John Smith' on a line by itself → '[CANDIDATE]'
        Only replaces if line has 2-4 title-case words (heuristic for name).
        """
        count = 0
        lines = text.split("\n")
        new_lines = []
        for line in lines:
            stripped = line.strip()
            match = _NAME_HEADER.match(stripped)
            if match:
                words = stripped.split()
                if 2 <= len(words) <= 4 and all(w[0].isupper() for w in words):
                    new_lines.append(_REPLACEMENTS["NAME_HEADER"])
                    count += 1
                    continue
            new_lines.append(line)
        return "\n".join(new_lines), count
