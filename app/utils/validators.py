"""
Request payload validators.
"""
from typing import Dict, List


def validate_submit_payload(payload: Dict) -> List[str]:
    """Validate resume submission payload. Returns list of error strings."""
    errors = []

    if "text" not in payload:
        errors.append("'text' field is required")
    elif not isinstance(payload["text"], str):
        errors.append("'text' must be a string")
    elif len(payload["text"].strip()) < 50:
        errors.append("'text' must be at least 50 characters")
    elif len(payload["text"]) > 200_000:
        errors.append("'text' exceeds maximum length of 200,000 characters")

    if "file_name" in payload and not isinstance(payload["file_name"], str):
        errors.append("'file_name' must be a string")

    if "job_role" in payload and not isinstance(payload["job_role"], str):
        errors.append("'job_role' must be a string")

    return errors
