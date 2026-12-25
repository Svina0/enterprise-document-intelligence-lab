# API Contract (v3.0.0)

| Method | Endpoint | Request Body | Response / Status |
|---|---|---|---|
| `GET` | `/health` | None | `200` `{ status, version, mode }` |
| `GET` | `/api/v1/categories?domain=insurance\|govtech` | Query param | `200` versioned JSON taxonomy |
| `POST` | `/api/v1/documents/classify` | `DocumentInput` | `200` `ClassificationResult` |
| `POST` | `/api/v1/documents/extract` | `DocumentInput` | `200` `ExtractionResult` |
| `POST` | `/api/v1/documents/analyze` | `DocumentInput` | `200` `AIExtractionResponse` (uses deterministic fallback when AI unavailable) |
| `POST` | `/api/v1/documents/process` | `DocumentInput` | `200` `ProcessResponse` (`409` on duplicate `document_id`) |
| `GET` | `/api/v1/reviews` | None | `200` list of review records |
| `GET` | `/api/v1/reviews/{review_id}` | Path param | `200` review record (`404` if missing) |
| `POST` | `/api/v1/reviews/{review_id}/decision` | `ReviewDecisionRequest` | `200` updated review + `audit_event_id` (`409` on duplicate final decision) |
| `GET` | `/api/v1/audit/{document_id}` | Path param | `200` immutable audit event list |
