# 04 — Solution Architecture (Sprint 4 Increment 2)

## System Context & Trust Boundaries
```mermaid
flowchart LR
    U[Intake User / Reviewer] -->|HTTP Multipart or JSON| API[FastAPI Ingestion Boundary]
    subgraph TB1[Trust Boundary 1: Upload Hardening & Local OCR]
        API --> GUARD[10MB Cap + Magic-Byte Check + 20MP Pixel Guard]
        GUARD --> OCR[Tesseract 5.5.6 OCR / pypdf / UTF-8]
    end
    subgraph TB2[Trust Boundary 2: Deterministic Rules & Governance]
        OCR --> CLS[Taxonomy Classifier ins-v1.0.0 / gov-mh-v1.0.0]
        CLS --> EXT[OCR-Resilient Regex Extractor EN + Marathi]
        EXT --> VAL[Validation & Mandatory GovTech Human Gate]
    end
    subgraph TB3[Trust Boundary 3: Persistence & Audit]
        VAL --> DB[(Local SQLite: documents, reviews, audit_events)]
    end
    VAL -->|Review Required| REV[Human Review Queue]
    REV -->|Decision| DB
```
## Sprint 5 — Grounded RAG & Retrieval Governance Architecture
```mermaid
flowchart LR
    DOC[Incoming Document / OCR Text] --> INJ[OWASP LLM01 Prompt-Injection Scanner]
    DOC --> PII[PII Redaction Boundary]
    PII --> RET[Hybrid Retriever: BM25 + Word/Char-3gram TF-IDF]
    KB[(Synthetic KB v1: Insurance + GovTech)] --> ACL[Domain & Access-Level ACL Filter]
    ACL -->|standard only| RET
    RET --> TOOL[Read-Only Tool Gateway: lookup_domain_rules]
    TOOL --> VER[Citation & Groundedness Verifier]
    INJ -->|Injection Detected| HITL[Mandatory Human Review Gate]
    VER -->|Low Groundedness or GovTech| HITL
    VER --> AUD[(SQLite Audit: GROUNDED_ANALYSIS_COMPLETED)]
```
