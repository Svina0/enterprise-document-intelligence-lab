from abc import ABC, abstractmethod
import os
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


class AIExtractionOutput(BaseModel):
    proposed_category: str
    proposed_subtype: str
    extracted_fields: Dict[str, str]
    confidence_note: str


class BaseAIAdapter(ABC):
    @abstractmethod
    def analyze(self, document_id: str, text: str, domain: str) -> Optional[AIExtractionResponse]:
        """Return structured AI analysis or None if unavailable."""


class UnavailableAIAdapter(BaseAIAdapter):
    """Default adapter when no external LLM API key is configured."""

    def analyze(self, document_id: str, text: str, domain: str) -> Optional[AIExtractionResponse]:
        return None


def analyze_with_gemini(text: str, domain: str) -> Optional[dict]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None  # Uses deterministic fallback safely

    model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    from google import genai

    client = genai.Client(api_key=api_key)
    interaction = client.interactions.create(
        model=model,
        system_instruction=(
            f"You are a document triage assistant for the {domain} domain. "
            "Extract only facts present in the text. Never invent missing values."
        ),
        input=text,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": AIExtractionOutput.model_json_schema(),
        },
    )
    parsed = AIExtractionOutput.model_validate_json(interaction.output_text)
    return {
        **parsed.model_dump(),
        "model_version": model,
        "result_source": "gemini_interactions_api",
    }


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