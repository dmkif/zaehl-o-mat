---

description: "Task list for feature 018 - delivery question and plausibility"
---

# Tasks: Ask About an Oil Delivery When the Reading Is Saved

**Input**: `/specs/018-delivery-prompt/` (plan.md, spec.md, research.md, data-model.md, contracts/api.md, quickstart.md)

**Tests**: required (constitution I/X); write each test before its implementation and see it fail.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 Create empty test modules `backend/tests/test_delivery_checks.py` and `backend/tests/test_delivery_prompt_api.py` with the shared imports of `backend/tests/test_oil_deliveries.py`

## Phase 2: Foundational

- [X] T002 Write a migration test in `backend/tests/test_migration_0010.py` (column exists after upgrade, default false, removed on downgrade) following `backend/tests/test_migration_0009.py`
- [X] T003 Add `amount_confirmed` (Boolean, not null, server default false) to `OilDelivery` in `backend/app/models.py` and create `backend/alembic/versions/0010_delivery_amount_confirmed.py`; make T002 pass
- [X] T004 [P] Write pure tests in `backend/tests/test_delivery_checks.py` for `current_rate` (30-day rate, else yearly, else None), `suggest_delivery` (rise + rate × days rounded; October numbers 730 → 1546 over 15.49 days at 3.574 l/day give 871; without rate = rise) and `plausibility` (fits within max(20, 2 %), too_little / too_much outside, accepted when confirmed, unknown without a reading after the delivery)
- [X] T005 Implement `current_rate`, `suggest_delivery`, `plausibility` in `backend/app/services/delivery_checks.py` (pure, on the intervals/readings of feature 005/015); make T004 pass

## Phase 3: User Story 1 - Question after saving (P1) MVP

- [X] T006 [P] [US1] API tests in `backend/tests/test_delivery_prompt_api.py`: creating the October readings returns `delivery_question` with suggested 850–880 and the interval; noise rise (1353 → 1365) returns null; a recorded delivery in the interval returns null; a dismissed jump returns null; an edit (PATCH) that creates a jump returns the question; an older reading entered late returns the question for its interval; water/electricity readings never carry the field's object; `can_record` false for a member who may not write deliveries
- [X] T007 [US1] Add `DeliveryQuestion` schema and optional `delivery_question` to the reading response in `backend/app/schemas/readings.py`; compute it after create/update in `backend/app/routers/readings.py` (oil meters only, via `load_oil_results` of the property, probable interval containing the reading, `delivery_checks.suggest_delivery`, `has_property_access(..., "write")` for `can_record`); make T006 pass
- [X] T008 [P] [US1] Vitest tests in `frontend/src/utils/__tests__/deliveryQuestion.test.ts` for `explainSuggestion` (German text "Anstieg 816 l + ca. 55 l Verbrauch in 15 Tagen", rise-only text without rate) and `dateInRange`
- [X] T009 [US1] Implement `frontend/src/utils/deliveryQuestion.ts`; add i18n keys in `frontend/src/locales/de.ts` and `frontend/src/locales/en.ts`
- [X] T010 [US1] Create `frontend/src/components/DeliveryQuestion.vue` (record with editable amount/date/price/supplier, reading error → existing dismiss endpoint, later/close; note without record button when `can_record` is false) with a component test `frontend/src/components/__tests__/DeliveryQuestion.test.ts`
- [X] T011 [US1] Emit the saved reading from `frontend/src/components/OcrCapture.vue` (`reading-added` with the response) and open `DeliveryQuestion` in `frontend/src/views/MeterDetail.vue` after save and after edit
- [X] T012 [US1] Collect `delivery_question`s of saved readings in `frontend/src/components/BulkImport.vue` and show them in the import summary with the same three actions

## Phase 4: User Story 2 - Plausibility of recorded deliveries (P1)

- [X] T013 [P] [US2] API tests in `backend/tests/test_delivery_prompt_api.py`: the October delivery of 800 l is `marked` / `too_little` with expected 850–880; correcting to the suggestion gives `fits`; `amount_confirmed: true` gives `accepted`; changing `liters` resets `amount_confirmed`; dashboard `oil_delivery_warnings` lists only marked deliveries of accessible properties; 401/403 negatives; non-bool flag → 422
- [X] T014 [US2] Add `amount_confirmed` and `plausibility` to `OilDeliveryResponse` and `amount_confirmed` to `OilDeliveryUpdate` in `backend/app/schemas/oil_deliveries.py`; compute plausibility in the list endpoint and reset the flag on liters change in `backend/app/routers/oil_deliveries.py`; add `oil_delivery_warnings` to the summary in `backend/app/routers/dashboard.py`; make T013 pass
- [X] T015 [US2] Show the mark with "korrigieren" (form prefilled with the suggestion) and "Menge stimmt" (PATCH flag) in `frontend/src/views/OilDeliveries.vue`, and the warnings next to the probable-delivery notices in `frontend/src/views/Dashboard.vue`; i18n keys; extend a vitest test

## Phase 5: Polish

- [X] T016 [P] Run backend and frontend suites, `npm run build`, bandit; run the browser E2E (`scripts/e2e.sh`) and adapt selectors only if the page structure changed
- [X] T017 [P] Update `README.md` (delivery question, plausibility mark)
- [X] T018 Walk through `specs/018-delivery-prompt/quickstart.md`; prepare the PR text (migration 0010, additive API, October delivery will be marked)

## Dependencies

Phase 2 before stories; US1 and US2 share `delivery_checks.py` (T005) and are otherwise independent; polish last.

## Task summary

18 tasks: Setup 1, Foundational 4, US1 7, US2 3, Polish 3.
