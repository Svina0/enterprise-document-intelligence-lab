# Stakeholder Map (Illustrative — Insurance Domain)

| Stakeholder Group | Primary Interest | Key Concern / Risk | Role in Triage Workflow |
|---|---|---|---|
| **Claims Intake / Operations** | Fast, accurate document routing | Manual rework from missing reference IDs or dates | Reviews flagged exceptions in the Human Review Queue |
| **Underwriting Operations** | Timely access to policy schedules and endorsements | Misrouted claim or billing attachments delaying quotes | Consumes correctly routed Policy Documents |
| **Managed Care / Billing Review** | Clean separation of medical and hospital invoices | Incomplete or mixed packets slowing bill processing | Consumes Medical Bills; escalates ambiguous items |
| **Compliance & Risk Governance** | Auditability, explainability, zero unauthorized automation | Black-box AI making unapproved claim decisions | Approves rule definitions, disclaimers, and human-in-the-loop gates |
| **IT & Solution Architecture** | Maintainability, security, and clean upgrade path | Premature complexity before business rules are validated | Owns transition from v1.0 POC to FastAPI / OCR / LLM architecture |

*Note: Stakeholder roles above represent generalized BFSI/insurance operating models, not a specific organization.*
