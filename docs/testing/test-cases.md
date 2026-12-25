# Acceptance Test Matrix (v1.0)

| ID | Scenario | Expected Result | Status |
|---|---|---|---|
| TC01 | Initial load | 15 records loaded; KPIs show `15 / 5 / 4 / 4 / 4` | Verified (Live Screenshot) |
| TC02 | Claim with reference & date | Classified as Claim Document, `Cleared` | Pending manual run |
| TC03 | Claim without date | Classified as Claim Document, `Human Review Required` | Pending manual run |
| TC04 | Unknown document | Classified as Unknown, `Human Review Required` | Pending manual run |
| TC05 | Policy document | Classified as Policy Document, `Cleared` | Pending manual run |
| TC06 | Medical bill | Classified as Medical Bill, `Cleared` | Pending manual run |
| TC07 | Category filter | Table filters to selected category only | Pending manual run |
| TC08 | Review-status filter | Table filters to selected review status only | Pending manual run |
| TC09 | Duplicate Document ID | Form rejects duplicate with error message | Pending manual run |
| TC10 | Empty input | Form rejects empty ID or text | Pending manual run |
| TC11 | CSV export | Downloads valid CSV of current queue | Pending manual run |
| TC12 | Reset dataset | Restores original 15 records (`15 / 5 / 4 / 4 / 4`) | Pending manual run |
| TC13 | Mobile viewport | Layout wraps cleanly without horizontal clipping | Pending manual run |
| TC14 | Console check | Zero JavaScript errors in DevTools (`F12`) | Pending manual run |
