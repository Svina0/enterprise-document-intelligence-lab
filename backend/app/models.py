from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

DomainType = Literal["insurance", "govtech"]
ReviewStatus = Literal[
    "Pending Review",
    "In Review",
    "Correction Proposed",
    "Approved",
    "Rejected",
    "Needs More Information",
]


class DocumentInput(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)
    domain: DomainType = "insurance"
    text: str = Field(..., min_length=1)


class ClassificationResult(BaseModel):
    document_id: str
    domain: str
    category_id: str
    document_type: str
    document_subtype: str
    matched_keywords: List[str]
    ambiguous: bool
    result_source: str = "deterministic_rule_baseline"
    rule_version: str
    model_version: Optional[str] = None
    review_recommendation: str


class ExtractionResult(BaseModel):
    document_id: str
    domain: str
    document_type: str
    extracted_fields: Dict[str, Any]
    extraction_source: str = "deterministic_regex_baseline"
    rule_version: str


class ValidationIssue(BaseModel):
    field: str
    code: str
    message: str


class ValidationResult(BaseModel):
    passed: bool
    issues: List[ValidationIssue]
    review_required: bool
    review_reasons: List[str]


class ProcessResponse(BaseModel):
    document_id: str
    domain: str
    rule_version: str
    processing_status: str
    classification: ClassificationResult
    extraction: ExtractionResult
    validation: ValidationResult
    review_id: Optional[str] = None
    review_status: Optional[str] = None
    audit_event_id: str
    ingestion_metadata: Optional[Dict[str, Any]] = None


class ReviewDecisionRequest(BaseModel):
    decision: Literal["Approved", "Rejected", "Correction Proposed", "Needs More Information"]
    reviewer_id: str = Field(default="demo_reviewer_local", min_length=1, max_length=64)
    reason: str = Field(..., min_length=3, max_length=500)
    proposed_corrections: Optional[Dict[str, Any]] = None


class RAGRetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000)
    domain: DomainType = "insurance"
    top_k: int = Field(default=3, ge=1, le=10)


class GroundedAnalyzeRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)
    domain: DomainType = "insurance"
    text: str = Field(..., min_length=1)
    top_k: int = Field(default=3, ge=1, le=5)


class MCPToolCallRequest(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=80)
    arguments: Dict[str, Any] = Field(default_factory=dict)
    caller: str = Field(default="api_client", min_length=1, max_length=64)


class AgentInvestigateRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)
    domain: DomainType = "insurance"
    text: str = Field(..., min_length=1)
    max_steps: int = Field(default=6, ge=1, le=10)
    timeout_seconds: float = Field(default=10.0, gt=0.05, le=30.0)
    top_k: int = Field(default=3, ge=1, le=5)


class MultiAgentInvestigateRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)
    domain: DomainType = "insurance"
    text: str = Field(..., min_length=1)
    max_handoffs: int = Field(default=3, ge=1, le=6)
    top_k: int = Field(default=3, ge=1, le=5)


class WorkflowCompareRequest(BaseModel):
    document_id: str = Field(..., min_length=1, max_length=64)
    domain: DomainType = "insurance"
    text: str = Field(..., min_length=1)
