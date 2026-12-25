"use strict";

/**
 * 15 Fictional Synthetic Insurance Records
 * Zero real client, personal, or confidential data.
 */
const INITIAL_RECORDS = [
  {
    id: "DOC-001",
    name: "Motor Collision FNOL",
    text: "First notice of loss claim CLM-1001 reported on 2026-10-02 for rear-bumper damage."
  },
  {
    id: "DOC-002",
    name: "Home Fire Claim Note",
    text: "Preliminary claim intake CLM-1002 received. Loss date missing from submission form."
  },
  {
    id: "DOC-003",
    name: "Comprehensive Auto Renewal",
    text: "Annual motor policy POL-5501 renewal schedule effective 2026-11-01 to 2027-10-31."
  },
  {
    id: "DOC-004",
    name: "Inpatient Billing Summary",
    text: "Hospital discharge summary and itemized medical bill dated 2026-09-18 for observation."
  },
  {
    id: "DOC-005",
    name: "Travel Cancellation Intake",
    text: "Trip cancellation claim submitted on 2026-10-05 without an assigned reference number."
  },
  {
    id: "DOC-006",
    name: "Commercial Property Policy",
    text: "Master policy endorsement POL-8820 updating warehouse deductible limits."
  },
  {
    id: "DOC-007",
    name: "Diagnostic Lab Invoice",
    text: "Outpatient medical diagnostic invoice for blood panel dated 2026-09-22."
  },
  {
    id: "DOC-008",
    name: "Unclassified Scan Packet",
    text: "Scanned cover sheet received by mailroom with illegible subject header."
  },
  {
    id: "DOC-009",
    name: "Health Cashless Pre-Auth",
    text: "Hospital cashless request linked to claim CLM-1009 dated 2026-10-10."
  },
  {
    id: "DOC-010",
    name: "Policyholder Address Update",
    text: "Signed customer request to update mailing address on life policy POL-3104."
  },
  {
    id: "DOC-011",
    name: "Pharmacy Receipt Batch",
    text: "Itemized hospital pharmacy bill totaling INR 4,250 on 2026-09-29."
  },
  {
    id: "DOC-012",
    name: "Cargo Transit Loss Report",
    text: "Marine claim CLM-1012 notification on 12/10/2026 regarding container moisture damage."
  },
  {
    id: "DOC-013",
    name: "Incomplete Mail Attachment",
    text: "Fax transmission page 1 of 2 with no readable insurance keywords."
  },
  {
    id: "DOC-014",
    name: "Group Health Policy Booklet",
    text: "Employer group policy POL-9040 terms, exclusions, and coverage summary."
  },
  {
    id: "DOC-015",
    name: "Emergency Room Receipt",
    text: "Emergency medical consultation receipt issued by city hospital on 2026-10-01."
  }
];

let documents = [];

/**
 * Rule-based classifier with explicit case-insensitive precedence:
 * 1. "claim" -> Claim Document
 * 2. "policy" -> Policy Document
 * 3. "medical" or "hospital" -> Medical Bill
 * 4. Otherwise -> Unknown
 */
function classifyDocument(text) {
  const normalized = String(text || "").toLowerCase();

  if (normalized.includes("claim")) {
    return "Claim Document";
  }
  if (normalized.includes("policy")) {
    return "Policy Document";
  }
  if (normalized.includes("medical") || normalized.includes("hospital")) {
    return "Medical Bill";
  }
  return "Unknown";
}

/**
 * Validation rules (illustrative POC rules only; never auto-approves or rejects claims).
 */
function validateDocument(category, text) {
  const content = String(text || "");

  if (category === "Claim Document") {
    const hasClaimRef = /\bCLM-\d{3,}\b/i.test(content);
    const hasDate = /\b(\d{4}-\d{2}-\d{2}|\d{2}\/\d{2}\/\d{4})\b/.test(content);

    const missing = [];
    if (!hasClaimRef) missing.push("claim reference (e.g., CLM-1001)");
    if (!hasDate) missing.push("date (YYYY-MM-DD or DD/MM/YYYY)");

    if (missing.length > 0) {
      return {
        validationStatus: "Incomplete",
        reviewStatus: "Human Review Required",
        reviewReason: "Missing " + missing.join(" and ") + "."
      };
    }

    return {
      validationStatus: "Complete",
      reviewStatus: "Cleared",
      reviewReason: "Claim reference and date detected."
    };
  }

  if (category === "Unknown") {
    return {
      validationStatus: "Unclassified",
      reviewStatus: "Human Review Required",
      reviewReason: "No recognized category keyword detected."
    };
  }

  return {
    validationStatus: "Complete",
    reviewStatus: "Cleared",
    reviewReason: "Category keyword matched standard triage rule."
  };
}

function buildRecord(raw) {
  const category = classifyDocument(raw.text);
  const validation = validateDocument(category, raw.text);
  return {
    id: raw.id.trim().toUpperCase(),
    name: (raw.name || "Untitled Document").trim(),
    text: raw.text.trim(),
    category: category,
    validationStatus: validation.validationStatus,
    reviewStatus: validation.reviewStatus,
    reviewReason: validation.reviewReason
  };
}

function renderDashboard() {
  const total = documents.length;
  const claims = documents.filter((d) => d.category === "Claim Document").length;
  const policies = documents.filter((d) => d.category === "Policy Document").length;
  const medical = documents.filter((d) => d.category === "Medical Bill").length;
  const reviewRequired = documents.filter((d) => d.reviewStatus === "Human Review Required").length;

  document.getElementById("kpiTotal").textContent = String(total);
  document.getElementById("kpiClaims").textContent = String(claims);
  document.getElementById("kpiPolicies").textContent = String(policies);
  document.getElementById("kpiMedical").textContent = String(medical);
  document.getElementById("kpiReview").textContent = String(reviewRequired);
}

function renderReviewQueue() {
  const categoryVal = document.getElementById("categoryFilter").value;
  const reviewVal = document.getElementById("reviewFilter").value;
  const tbody = document.getElementById("reviewTableBody");
  const emptyState = document.getElementById("emptyState");

  const filtered = documents.filter((doc) => {
    const matchesCategory = categoryVal === "ALL" || doc.category === categoryVal;
    const matchesReview = reviewVal === "ALL" || doc.reviewStatus === reviewVal;
    return matchesCategory && matchesReview;
  });

  // Safe DOM clearing (no innerHTML injection)
  tbody.textContent = "";

  if (filtered.length === 0) {
    emptyState.classList.remove("hidden");
    return;
  }

  emptyState.classList.add("hidden");

  filtered.forEach((doc) => {
    const tr = document.createElement("tr");

    const tdId = document.createElement("td");
    tdId.textContent = doc.id;

    const tdName = document.createElement("td");
    tdName.textContent = doc.name;

    const tdCategory = document.createElement("td");
    tdCategory.textContent = doc.category;

    const tdValidation = document.createElement("td");
    tdValidation.textContent = doc.validationStatus;

    const tdReason = document.createElement("td");
    tdReason.textContent = doc.reviewReason;

    const tdIndicator = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = doc.reviewStatus === "Human Review Required" ? "pill pill-review" : "pill pill-ok";
    badge.textContent = doc.reviewStatus;
    tdIndicator.appendChild(badge);

    tr.appendChild(tdId);
    tr.appendChild(tdName);
    tr.appendChild(tdCategory);
    tr.appendChild(tdValidation);
    tr.appendChild(tdReason);
    tr.appendChild(tdIndicator);

    tbody.appendChild(tr);
  });
}

function setFeedback(message, type) {
  const el = document.getElementById("formFeedback");
  el.textContent = message;
  el.className = "feedback " + (type || "");
}

function showLatestResult(record) {
  document.getElementById("resDocId").textContent = record.id;
  document.getElementById("resCategory").textContent = record.category;
  document.getElementById("resValidation").textContent = record.validationStatus;
  document.getElementById("resStatus").textContent = record.reviewStatus;
  document.getElementById("resReason").textContent = record.reviewReason;
  document.getElementById("latestResult").classList.remove("hidden");
}

function handleClassifySubmit(event) {
  event.preventDefault();

  const docIdRaw = document.getElementById("docIdInput").value.trim().toUpperCase();
  const docNameRaw = document.getElementById("docNameInput").value.trim();
  const docTextRaw = document.getElementById("docTextInput").value.trim();

  if (!docIdRaw || !docTextRaw) {
    setFeedback("Validation Error: Both Document ID and Synthetic Document Text are required.", "error");
    return;
  }

  const isDuplicate = documents.some((d) => d.id === docIdRaw);
  if (isDuplicate) {
    setFeedback("Validation Error: Document ID '" + docIdRaw + "' already exists in the queue.", "error");
    return;
  }

  const newRecord = buildRecord({
    id: docIdRaw,
    name: docNameRaw || "Manual Entry",
    text: docTextRaw
  });

  documents.unshift(newRecord);
  renderDashboard();
  renderReviewQueue();
  showLatestResult(newRecord);
  setFeedback("Success: Document " + newRecord.id + " classified and added to the queue.", "success");

  document.getElementById("classifyForm").reset();
}

function escapeCsvCell(value) {
  const str = String(value ?? "");
  return '"' + str.replace(/"/g, '""') + '"';
}

function exportCSV() {
  const headers = [
    "Document ID",
    "Document Name",
    "Category",
    "Validation Status",
    "Review Status",
    "Review Reason",
    "Synthetic Text"
  ];

  const rows = documents.map((d) => [
    d.id,
    d.name,
    d.category,
    d.validationStatus,
    d.reviewStatus,
    d.reviewReason,
    d.text
  ]);

  const csvLines = [headers, ...rows].map((row) => row.map(escapeCsvCell).join(","));
  const csvContent = csvLines.join("\r\n");

  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.setAttribute("href", url);
  link.setAttribute("download", "enterprise_doc_intelligence_review_export.csv");
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function resetDataset() {
  documents = INITIAL_RECORDS.map(buildRecord);
  document.getElementById("categoryFilter").value = "ALL";
  document.getElementById("reviewFilter").value = "ALL";
  document.getElementById("latestResult").classList.add("hidden");
  setFeedback("Dataset reset to the original 15 synthetic records.", "success");
  renderDashboard();
  renderReviewQueue();
}

document.addEventListener("DOMContentLoaded", function () {
  document.getElementById("classifyForm").addEventListener("submit", handleClassifySubmit);
  document.getElementById("clearFormBtn").addEventListener("click", function () {
    document.getElementById("classifyForm").reset();
    setFeedback("", "");
  });
  document.getElementById("categoryFilter").addEventListener("change", renderReviewQueue);
  document.getElementById("reviewFilter").addEventListener("change", renderReviewQueue);
  document.getElementById("exportCsvBtn").addEventListener("click", exportCSV);
  document.getElementById("resetDatasetBtn").addEventListener("click", resetDataset);

  // Initialize with 15 synthetic records
  resetDataset();
  setFeedback("", "");
});
