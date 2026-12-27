# 05 — Operational Swimlane (Sprint 7 Dual-Domain Governed Triage)

```mermaid
sequenceDiagram
    participant Intake as Intake / Upload Layer
    participant Sup as Supervisor Agent
    participant Spec1 as IntakeSpecialist
    participant Spec2 as PolicySpecialist (Zero Raw PII)
    participant Spec3 as GovernanceRiskSpecialist
    participant Human as Authorized Reviewer / Officer

    Intake->>Sup: Validated text (OCR / PDF / JSON)
    Sup->>Spec1: Handoff 1 (classify + extract + dup check)
    Spec1-->>Sup: Structured fields + rule_version
    Sup->>Spec2: Handoff 2 (redacted query + doc_type only)
    Spec2-->>Sup: Authorized policy citations + verification score
    Sup->>Spec3: Handoff 3 (validation + injection + unsafe-action check)
    Spec3-->>Sup: Approval gate decision + risk reasons
    alt Approval Required (GovTech / High-Value / Ambiguous / Injection / Degraded)
        Sup->>Human: Queue pending review with full audit & citations
        Human-->>Intake: Approved / Rejected / Correction Proposed (finalized once)
    else Clean Low-Risk Insurance Intake
        Sup-->>Intake: Ready for straight-through intake
    end
```
