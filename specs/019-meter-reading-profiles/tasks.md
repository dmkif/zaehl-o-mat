---

description: "Task list for feature 019 - reading profiles"
---

# Tasks: Two-Stage Reading with a Reading Profile per Meter

**Tests**: required (constitution I/X). The model is stubbed in tests; quality is measured offline (T020).

## Phase 1: Setup

- [X] T001 Create test modules `backend/tests/test_profile_reading.py`, `backend/tests/test_profiles_api.py`, `backend/tests/test_profile_scan_paths.py`

## Phase 2: Foundational

- [X] T002 Migration test `backend/tests/test_migration_0011.py` (table created, cascade, downgrade drops it)
- [X] T003 `MeterReadingProfile` in `backend/app/models.py` + `backend/alembic/versions/0011_meter_reading_profiles.py`; make T002 pass
- [X] T004 [P] Pure tests in `backend/tests/test_profile_reading.py`: `format_with_profile` (insert/reposition separator by decimals, integer for 0, `needs_review` on digit-count mismatch, garbage -> None), `build_reading_prompt` (instruction quoted as data, previous value line, JSON line, length limits), `build_identify_prompt` / `parse_identification` (only offered ids accepted, "none"/unknown -> None), `lookalikes` (same recognition text in a property)
- [X] T005 Implement those functions in `backend/app/services/profile_reading.py`; make T004 pass
- [X] T006 [P] `backend/app/schemas/profiles.py` (ProfileIn with length/range/pattern validation, ProfileOut, Proposal, Measurement)

## Phase 3: US1 - Read with the meter's profile (P1)

- [X] T007 [US1] Tests in `backend/tests/test_profile_scan_paths.py` (LLM stubbed): `/ocr/scan` with a profiled meter sends the profile prompt and returns the profile-formatted value + `register` + `needs_review` + `profile_used`; a meter without profile takes today's path unchanged; `/ocr/hint-rescan` uses the profile
- [X] T008 [US1] `read_with_profile(filepath, profile, last_reading, already_cropped)` in `backend/app/services/profile_reading.py` and the profile branch in `_run_ocr_on_file`, `scan_meter`, `hint_rescan_for_meter` of `backend/app/routers/ocr.py`; make T007 pass

## Phase 4: US2 - Identify the meter in bulk (P1)

- [X] T009 [US2] Tests: bulk item with serial match + profile -> profile read, `identified_by: "serial"`, no identify call; without match -> identify among accessible profiled meters -> `identified_by: "profile"` + profile read; look-alikes -> not assigned, candidates listed; model answers unknown id -> unassigned; foreign meters never offered
- [X] T010 [US2] `identify_meter(filepath, candidates)` in the service and the bulk flow in `backend/app/routers/ocr.py` (serial unchanged, serial processing); make T009 pass

## Phase 5: US3 - Profiles: CRUD and proposal (P2)

- [X] T011 [US3] API tests in `backend/tests/test_profiles_api.py`: GET/PUT/DELETE rights (admin/manager write, user read, stranger 403/404, 401), validation 422 (too long, bad register, digits range), propose (stub) returns a proposal without saving, 409 without photo, 503 without model, rate limit
- [X] T012 [US3] `backend/app/routers/profiles.py` + `propose_profile(filepath)` in the service; register router in `backend/app/main.py`; make T011 pass
- [X] T013 [US3] Frontend `frontend/src/components/ReadingProfile.vue` (view; manager edit form; "Vorschlag aus Foto") + test; wire into `frontend/src/views/MeterDetail.vue`; i18n

## Phase 6: US4 - Improve from a correction (P3)

- [X] T014 [US4] Tests: improve returns proposal + measurement over at most 10 recent photos; `offer` false when the proposal reads fewer photos than the current profile or misses the corrected photo; rights; 503 without model
- [X] T015 [US4] `propose_improvement` + `measure_profiles` in the service, `POST .../profile/improve` in `backend/app/routers/profiles.py`; make T014 pass
- [X] T016 [US4] Frontend `frontend/src/components/ProfileImprove.vue` (correct value -> proposal + per-photo measurement -> save) + test; button per reading with photo for managers in `MeterDetail.vue`

## Phase 7: Polish

- [X] T017 [P] Bulk UI shows `identified_by` / look-alike choice in `frontend/src/components/BulkImport.vue` (minimal: label "per Profil erkannt")
- [X] T018 [P] Full suites, build, bandit, browser E2E
- [X] T019 [P] README section "Ableseprofile"
- [X] T020 `scripts/profile_eval.py` (offline measurement: example set + DB export, generic vs. profile per meter) and record the result in `specs/019-meter-reading-profiles/research.md`; initial profile texts for the existing meters kept locally in `Beispielzähler/initial-profiles.json` (gitignored: contains serial numbers)
- [X] T021 PR text (migration 0011, additive API, measurement)

## Task summary

21 tasks.
