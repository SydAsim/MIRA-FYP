"""Deterministic speech policy and claim permit authorization for MIRA.

ZERO framework or LLM SDK imports.
"""

from .classifier import classify_claim_type, is_decisive_claim
from .evaluator import (
    PermitValidationResult,
    ReceiptEvaluation,
    evaluate_receipt_applicability,
    validate_claim_permit,
)
from .templates import (
    REQUIRED_VARIABLES,
    TEMPLATES,
    SpeechTemplateId,
    render_speech_template,
)

__version__ = "0.1.0"

__all__ = [
    "PermitValidationResult",
    "REQUIRED_VARIABLES",
    "ReceiptEvaluation",
    "SpeechTemplateId",
    "TEMPLATES",
    "classify_claim_type",
    "evaluate_receipt_applicability",
    "is_decisive_claim",
    "render_speech_template",
    "validate_claim_permit",
]
