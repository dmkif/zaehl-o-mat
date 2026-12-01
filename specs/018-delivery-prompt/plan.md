# Implementation Plan: Ask About an Oil Delivery When the Reading Is Saved

**Branch**: `018-delivery-prompt` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/018-delivery-prompt/spec.md`

## Summary

Two server-side checks on top of feature 005, shown where the operator works:

1. **Delivery question**: after an oil reading is created or edited, the reading response carries an optional `delivery_question` when the interval around the reading is a probable delivery (feature 005 rule). It contains the rise, the estimated consumption (current rate × days), the suggested amount, the allowed date range and whether the caller may record deliveries. The meter page shows it as a dialog right after saving (typed or photo scan); the bulk import collects all questions in its summary. Recording uses the existing delivery endpoint; "reading error" uses the existing dismissal endpoint; "later" does nothing.
2. **Plausibility check**: every recorded delivery gets a derived `plausibility` (expected amount, difference, direction, state). Deliveries outside the tolerance max(20 l, 2 %) are marked in the delivery list and listed on the dashboard; "correct" opens the delivery form with the suggestion, "amount is correct" stores a new flag `amount_confirmed` on the delivery (one Alembic migration).

## Technical Context

**Language/Version**: Python 3.12 (FastAPI), TypeScript / Vue 3.5

**Primary Dependencies**: existing only (FastAPI, SQLAlchemy, Pydantic, Alembic; Vue, vue-i18n). No new dependency.

**Storage**: PostgreSQL (tests: SQLite). One additive column `oil_deliveries.amount_confirmed` (boolean, default false), migration `0010`.

**Testing**: pytest (pure tests for the new calculations, API tests incl. rights and negatives), vitest (dialog component, bulk summary helper), existing Playwright E2E must stay green (update selectors only if the page structure changes).

**Target Platform / Project Type**: self-hosted web app, backend + SPA.

**Performance Goals**: the question adds at most one oil calculation for the meter's property per saved oil reading (same cost as the dashboard notice today); plausibility for a delivery list is one calculation per property.

**Constraints**: additive API changes only; feature 005 numbers unchanged (FR-011); rights decided on the server (FR-010).

**Scale/Scope**: household: few tanks, tens of deliveries.

## Constitution Check

| Principle | Assessment |
|-----------|------------|
| I. Test-Backed | PASS: tests first for suggestion maths, tolerance, interval selection, response fields, rights, migration. Regression: feature 005/015 suites unchanged. |
| II. Graceful Degradation | PASS: no OCR/LLM involvement. |
| III. Access | PASS: question/plausibility only for meters/properties the caller may read; `can_record` from `has_property_access(write)`; accept flag via the existing update endpoint (write level). |
| IV. Migrations | PASS: `0010_delivery_amount_confirmed` (add column with server default false; downgrade drops it). |
| V. Deployment Parity | PASS, n/a: no env var. |
| VI. Brownfield | PASS: additive fields on `ReadingResponse`, `OilDeliveryResponse`, dashboard summary; existing flows unchanged. |
| VII. OWASP | A01: data only via existing access checks; A05: ORM only; A10: missing rate → explained fallback, no 500; others n/a. |
| VIII. Auth | PASS: no new unauthenticated endpoint. |
| IX. Validation | PASS: `amount_confirmed` is a bool in the Pydantic update model; date range enforced by the existing delivery validation plus the interval check on the client (server: delivery stays valid anywhere, as today). |
| X. Negative tests | PASS: unauthenticated, foreign property, read-only user (no `can_record`), malformed flag. |

## Project Structure

```text
backend/
├── alembic/versions/0010_delivery_amount_confirmed.py   # NEW
├── app/models.py                                        # OilDelivery.amount_confirmed
├── app/services/delivery_checks.py                      # NEW, pure: suggestion + plausibility
├── app/services/oil_loader.py                           # (reuse) results per property
├── app/routers/readings.py                              # create/update: attach delivery_question for oil meters
├── app/routers/oil_deliveries.py                        # list: plausibility per delivery; update: amount_confirmed
├── app/routers/dashboard.py                             # summary: oil_delivery_warnings
├── app/schemas/readings.py, schemas/oil_deliveries.py   # additive response fields
└── tests/test_delivery_checks.py, tests/test_delivery_prompt_api.py   # NEW

frontend/src/
├── components/DeliveryQuestion.vue      # NEW dialog (record / reading error / later)
├── components/OcrCapture.vue            # emit the saved reading (with question)
├── components/BulkImport.vue            # collect questions, show in summary
├── views/MeterDetail.vue                # open dialog after save/edit
├── views/OilDeliveries.vue              # plausibility mark + correct/accept
├── views/Dashboard.vue                  # list warnings next to the probable-delivery notices
├── utils/deliveryQuestion.ts (+ tests)  # explanation text, date-range check
└── locales/de.ts, en.ts
```

## Post-Design Constitution Re-check

All gates green. Risk carried into tasks: the plausibility uses the consumption rate that itself contains the clamped interval; tests pin the October numbers (expected about 861 l) so the behaviour is explicit.
