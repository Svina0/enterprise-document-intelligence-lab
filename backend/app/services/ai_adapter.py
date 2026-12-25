from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AIExtractionResponse(BaseModel):
    proposed_category: str
    proposed_subtype: str
    extracted_fields: Dict[str, Any] = Field(default_factory=dict)
    uncertainty_indicator: str  # calibrated qualitative label, never fabricated %
    evidence_references: List[str] = Field(default_factory=list)
    model_version: str
    result_source: str
    review_recommendation: str


class BaseAIAdapter(ABC):
    @abstractmethod
    def analyze(self, document_id: str, text: str, domain: str) -> Optional[AIExtractionResponse]:
        """Return structured AI analysis or None if unavailable."""


class UnavailableAIAdapter(BaseAIAdapter):
    """Default adapter when no external LLM API key is configured."""

    def analyze(self, document_id: str, text: str, domain: str) -> Optional[AIExtractionResponse]:
        return None


def get_ai_adapter(provider: str = "none") -> BaseAIAdapter:
    # Future sprints can plug in local Ollama / Gemini / Claude adapters here
    return UnavailableAIAdapter()


def analyze_with_fallback(
    document_id: str,
    text: str,
    domain: str,
    deterministic_category: str,
    deterministic_subtype: str,
    deterministic_fields: Dict[str, Any],
    provider: str = "none",
) -> AIExtractionResponse:
    adapter = get_ai_adapter(provider)
    ai_result = adapter.analyze(document_id, text, domain)
    if ai_result is not None:
        return ai_result

    evidence = [f"Matched field key: {k}" for k in deterministic_fields.keys()]
    return AIExtractionResponse(
        proposed_category=deterministic_category,
        proposed_subtype=deterministic_subtype,
        extracted_fields=deterministic_fields,
        uncertainty_indicator="uncalibrated_rule_baseline",
        evidence_references=evidence or ["No regex evidence extracted; review raw text."],
        model_version="none_deterministic_fallback",
        result_source="deterministic_rule_baseline_fallback",
        review_recommendation=(
            "Mandatory human review required (GovTech policy)."
            if domain == "govtech"
            else "Review required if validation issues or ambiguity exist."
        ),
    )
