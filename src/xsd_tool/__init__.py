"""Generate XML Schemas (XSD 1.0) from sample XML and validate XML against them."""

from .generator import generate_xsd
from .validator import ValidationIssue, ValidationReport, validate

__all__ = ["ValidationIssue", "ValidationReport", "generate_xsd", "validate"]
__version__ = "2.0.0"
