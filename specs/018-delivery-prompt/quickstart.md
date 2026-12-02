# Quickstart: Delivery Question and Plausibility

1. Tests: `cd backend && python -m pytest tests/test_delivery_checks.py tests/test_delivery_prompt_api.py tests/test_oil_deliveries.py tests/test_oil_consumption.py -q`, `cd frontend && npx vitest run`.
2. October case (test data): readings 730 l (07.10.) and 1546 l (22.10.), about 3 l/day before. Saving the 1546 l reading returns a `delivery_question` with `suggested_liters` 850–880 (SC-001). The meter page opens the dialog.
3. Record 800 l: the delivery list marks it (`too_little`, expected ≈ 850–880). "Correct" → suggested amount → mark gone, the interval shows ≈ 45 l consumption (SC-002). "Amount is correct" instead → state `accepted`, mark gone.
4. Noise: 1353 → 1365 l gives no question and no mark (SC-003).
5. Read-only member: no `can_record`, dialog shows the note without the record button.
6. Migration: `alembic upgrade head` on a copy of production data; the delivery of 22.10.2026 shows as marked.
