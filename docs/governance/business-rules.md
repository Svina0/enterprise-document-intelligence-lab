# Business Rules Catalogue (v2.0 / GovTech v1.0)

## Insurance Domain (`ins-v2.0.0`)
- **20 proposed categories** (`CAT-01` through `CAT-20`), stored in `backend/app/config/insurance_taxonomy_v1.json`.
- **Ambiguity Guard:** Documents matching keywords from more than one category are automatically flagged `ambiguous = true` and routed to Human Review.
- **Required Field Validation:** Missing required fields (e.g., `claim_reference` or `loss_date` on `Claim Form`) fail validation and generate a `Pending Review` item.

## GovTech Maharashtra Domain (`gov-mh-v1.0.0`)
- Supports **English and Marathi Unicode** labels (`जिल्हा`, `तालुका`, `गाव`, `गट क्रमांक`, `फेरफार क्रमांक`).
- **Mandatory Human-in-the-Loop Policy:** Every GovTech document sets `review_required = true` regardless of validation pass/fail. Official 7/12 records are never auto-modified.

## Audit & Integrity Rules
- Duplicate `document_id` submissions return HTTP `409 Conflict`.
- Duplicate final review decisions (`Approved` / `Rejected`) return HTTP `409 Conflict`.
- Original extracted values are preserved alongside proposed corrections inside `reviews` and `audit_events`.
