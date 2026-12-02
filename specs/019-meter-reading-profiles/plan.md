# Implementation Plan: Two-Stage Reading with a Reading Profile per Meter

**Branch**: `019-meter-reading-profiles` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

A new one-to-one table `meter_reading_profiles` holds per meter: recognition text, reading instruction, digits, decimals, register. A new service `profile_reading.py` builds the short profile prompt, formats the model's answer with the profile (FR-002/003), identifies a meter among candidates (FR-005), proposes a profile from a photo (FR-010) and an improvement from a correction (FR-011), and measures a profile on stored photos (FR-011/013). The scan paths use it: `scan`/`hint-rescan` with a selected meter read with its profile; `bulk-scan` keeps the first generic pass (it yields the serial), then reads matched meters with their profile and, without a match, identifies the meter among accessible profiled meters (skipping look-alikes, FR-007). Bulk stays serial (FR-008, measured). Meters without a profile keep today's behaviour (FR-004). Profile CRUD/propose/improve endpoints under the meter; a profile section and an improvement dialog on the meter page. An offline script measures generic vs. profile prompts on the example set and on the 49 stored photos.

## Technical Context

**Language/Version**: Python 3.12 (FastAPI), TypeScript/Vue 3.5. **Dependencies**: none new. **Storage**: PostgreSQL; migration `0011_meter_reading_profiles`. **Testing**: pytest with the LLM client stubbed (no model in CI), vitest, browser E2E unchanged; model quality measured with the offline script against the gateway. **Performance**: profile prompt is ~5 sentences (vs. ~30 lines); identification only without serial match; propose/improve are rate-limited (LLM cost). **Constraints**: additive API; meters without profile unchanged.

## Constitution Check

| Principle | Assessment |
|-----------|------------|
| I Tests | Pure tests (prompt build, formatting, classification parsing, look-alike rule, measurement maths), API tests (CRUD rights, propose/improve with stubbed model, scan/bulk paths with stubbed model). |
| II Degradation | LLM disabled → profile endpoints for propose/improve return 503 like other LLM features; reading falls back to today's paths. |
| III Access | profile read = property read; write/propose/improve = property write (manager/admin); candidates for identification = accessible meters only. |
| IV Migrations | `0011` creates the table (FK meter, cascade delete); downgrade drops it. |
| V Parity | no env var. |
| VI Brownfield | additive fields in scan/bulk results (`register`, `needs_review`, `identified_by`); no change without profiles. |
| VII OWASP | A01 per-meter access; A03 none new; A05 ORM only; **LLM prompt injection**: profile texts are operator-entered data, length-limited (FR-012), inserted as quoted data blocks; model output validated (sanitize_reading, digit checks, meter id must be one of the offered candidates); A07 rate limits on propose/improve; A10 model errors → 503/none, never 500. |
| VIII Auth | no unauthenticated endpoint. |
| IX Validation | Pydantic: lengths, digits 1..12, decimals 0..6, register pattern `^[0-9A-Z.:*]{1,16}$`. |
| X Negatives | 401, foreign meter, read-only member writes, oversize texts, invalid register, LLM disabled. |

## Project Structure

```text
backend/alembic/versions/0011_meter_reading_profiles.py   # NEW
backend/app/models.py                                     # MeterReadingProfile (+ Meter.profile relationship)
backend/app/schemas/profiles.py                           # NEW
backend/app/services/profile_reading.py                   # NEW (prompts, formatting, identify, propose, improve, measure)
backend/app/routers/profiles.py                           # NEW: /properties/{pid}/meters/{mid}/profile[...]
backend/app/routers/ocr.py                                # scan / hint-rescan / bulk use profiles
backend/app/main.py                                       # include router
backend/tests/test_profile_reading.py, test_profiles_api.py, test_profile_scan_paths.py   # NEW
scripts/profile_eval.py                                   # NEW offline measurement (example set + DB export)
frontend/src/components/ReadingProfile.vue                # NEW profile section (view/edit/propose)
frontend/src/components/ProfileImprove.vue                # NEW dialog (correct value -> proposal + measurement -> save)
frontend/src/views/MeterDetail.vue                        # wire both
frontend/src/locales/de.ts, en.ts
```
