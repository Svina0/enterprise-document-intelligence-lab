# Enterprise Document Intelligence & Human Review Lab

> **Insurance Document Triage — Independent Proof of Value (v1.0)**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-0f766e?style=flat-square)](https://svina0.github.io/enterprise-document-intelligence-lab/)
[![Status](https://img.shields.io/badge/Status-v1.0%20Rule--Based%20POC-1b3a5c?style=flat-square)](#limitations)

## 1. Executive Summary
**Live Application:** https://svina0.github.io/enterprise-document-intelligence-lab/

This repository is an independent, synthetic-data proof of value demonstrating how unstructured insurance intake documents can be triaged, validated for mandatory fields, and routed into a **human-in-the-loop review queue**—without automating claim approval or rejection decisions.

It is designed as a clean, zero-dependency baseline for **AI Transformation, Solution Architecture, and Delivery Governance** discussions before introducing heavier infrastructure (FastAPI, OCR, or LLMs).

---

## 2. Business Problem (Hypothesis)
High-volume insurance operations (Underwriting, Claims Intake, Managed Care) frequently receive heterogeneous documents (notices of loss, policy schedules, hospital/medical invoices, and illegible scans) with missing metadata. Manual triage creates bottlenecks, inconsistent routing, and rework.

*Note: This problem statement is treated as a discovery hypothesis until validated with domain stakeholders and real operational metrics.*

---

## 3. What Is Implemented Today (v1.0)
- **Zero-Dependency Browser App:** Runs locally or via GitHub Pages using pure HTML5, CSS3, and Vanilla JavaScript (no backend, CDNs, or paid APIs).
- **Synthetic Dataset:** 15 fictional insurance records across Claim Documents, Policy Documents, Medical Bills, and Unknown items.
- **Deterministic Classifier (Case-Insensitive):** Explicit precedence order:
  1. `claim` → **Claim Document**
  2. `policy` → **Policy Document**
  3. `medical` or `hospital` → **Medical Bill**
  4. Otherwise → **Unknown**
- **Validation & Human Review Routing:**
  - Claim Documents require both a claim reference (`CLM-###`) and a date (`YYYY-MM-DD` or `DD/MM/YYYY`). Missing fields flag **Human Review Required**.
  - Unknown documents are always flagged for **Human Review Required**.
  - Never automatically approves or rejects any claim.
- **Interactive Dashboard:** Executive KPI cards, manual classification workspace, duplicate-ID validation, category/status filters, safe DOM rendering (XSS-safe `textContent`), dataset reset, and **CSV export**.

---

## 4. Architecture

### Current Architecture (v1.0 — Implemented)
```text
Browser UI (HTML5 / CSS3 / Vanilla JS)
  └── Synthetic Dataset (15 in-memory records)
        └── Rule-Based Classifier (explicit keyword precedence)
              └── Validation Engine (regex field checks)
                    └── Human Review Queue & KPI Dashboard
                          └── CSV Export