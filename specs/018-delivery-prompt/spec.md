# Feature Specification: Ask About an Oil Delivery When the Reading Is Saved

**Feature Branch**: `018-delivery-prompt`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Heizöl-Lieferung direkt beim Speichern einer Ablesung erkennen und nachfragen: Wenn eine neue Öltank-Ablesung deutlich über dem vorherigen Stand liegt (Sprung über der Schwelle aus Feature 005) und im Intervall keine Lieferung erfasst ist, fragt die App sofort im Ablese-Dialog bzw. nach dem Speichern (manuell, Foto-Scan, Bulk-Import), ob getankt wurde, mit vorausgefüllter Menge (Anstieg plus geschätzter Verbrauch im Intervall nach aktueller Rate) und Datum; Optionen: Lieferung erfassen (Menge/Datum/Preis korrigierbar), als Ablesefehler verwerfen, später. Zusätzlich: Hinweis, wenn eine erfasste Liefermenge kleiner ist als der Anstieg plus erwartetem Verbrauch (Bilanz negativ/geklemmt), damit die Menge korrigiert werden kann."

## Background

Feature 005 detects an unrecorded delivery from a large rise of the tank level and shows a notice — but only on the dashboard. The operator enters readings on the meter page, by photo scan or by bulk import, and does not see the notice at the moment it matters.

Real case (property "Daheim", 22.10.2026): the level went from 730 l (07.10.) to 1546 l (22.10.). The delivery was recorded right afterwards with 800 l. The level rose by 816 l, so the balance of these 15 days is 730 + 800 − 1546 = −16 l, which the calculation clamps to 0 l: the dashboard shows no consumption for 15 days, and October looks too low. At about 3 l/day the delivery was rather around 860 l (816 l rise + about 45 l used in the meantime), or one of the two readings is off. Nothing told the operator that the recorded amount does not fit the readings.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask right after saving a reading that shows a refill (Priority: P1)

When the operator saves an oil tank reading that is much higher than the previous one and no delivery is recorded in between, the app asks at once: "Did you get a delivery?" The question offers the delivered amount and date prefilled. The operator records the delivery in the same flow, marks the reading as a reading error, or postpones it (then the dashboard notice of feature 005 stays).

**Why this priority**: This is the moment the operator knows about the delivery (the ticket is at hand). Asking later on the dashboard leads to forgotten or guessed values.

**Independent Test**: Tank with last reading 730 l at 3 l/day; save a reading of 1546 l fifteen days later: right after saving, the question appears with about 861 l (816 l rise + 45 l estimated use) and the date range of the interval; recording it stores the delivery and the dashboard shows a consumption of about 45 l for these days instead of 0.

**Acceptance Scenarios**:

1. **Given** an oil tank and a new reading that rises above the jump threshold of feature 005, **When** it is saved by typing it in, **Then** the delivery question appears immediately on the same page.
2. **Given** the same situation, **When** the reading is saved from a photo scan, **Then** the same question appears after saving.
3. **Given** a bulk import with one or more such readings, **When** the import is finished, **Then** the summary lists each probable delivery with the same three choices.
4. **Given** the question, **When** it is shown, **Then** the amount is prefilled with the rise plus the estimated consumption in the interval (current rate × days of the interval), rounded to whole litres, and the operator sees how the value is made up ("Anstieg 816 l + ca. 45 l Verbrauch in 15 Tagen").
5. **Given** the question, **When** it is shown, **Then** the delivery date is prefilled with the date of the new reading and can be set to any time between the two readings; dates outside the interval are refused with a clear message.
6. **Given** "record delivery", **When** the operator corrects amount, date, price or supplier and confirms, **Then** the delivery is stored exactly as entered and the consumption figures use it.
7. **Given** "reading error", **When** chosen, **Then** the jump is dismissed as in feature 005 (it does not count as consumption and is not offered again).
8. **Given** "later", **When** chosen, **Then** nothing is stored and the dashboard notice of feature 005 remains.
9. **Given** a rise below the jump threshold (reading noise), **When** a reading is saved, **Then** no question appears.
10. **Given** a delivery already recorded in the interval, **When** the reading is saved, **Then** no delivery question appears (story 2 checks the amount instead).
11. **Given** a user who may only read the property, **When** a reading would trigger the question, **Then** they cannot save readings anyway (existing rights); a user who may enter readings but not deliveries sees a note that a manager should record the delivery, without the record button.

---

### User Story 2 - Warn when a recorded amount does not fit the readings (Priority: P1)

When a delivery is recorded (with the question of story 1, in the delivery form, or before the reading), and the resulting balance of the interval is clearly negative — the tank rose more than was delivered plus nothing was used — the app says so and suggests the amount that would fit. The same check marks existing deliveries in the delivery list and on the dashboard.

**Why this priority**: It is exactly the October case: the recorded 800 l make 15 days look like zero consumption. Without a hint nobody notices.

**Independent Test**: Readings 730 l and 1546 l fifteen days apart at 3 l/day and a recorded delivery of 800 l: the delivery list marks this delivery ("passt nicht zu den Ablesungen: erwartet ca. 861 l") and offers to correct it; after correcting to 861 l the mark disappears and the interval shows about 45 l consumption.

**Acceptance Scenarios**:

1. **Given** a recorded delivery whose interval balance (level before + delivered − level after) is below −tolerance, **When** the delivery list or the dashboard is shown, **Then** the delivery carries a visible note with the expected amount (rise + estimated consumption) and the difference.
2. **Given** the note, **When** the operator chooses "correct", **Then** the delivery form opens with the suggested amount prefilled; saving updates the delivery.
3. **Given** the note, **When** the operator chooses "amount is correct", **Then** the note is not shown again for this delivery (the deviation is accepted as reading inaccuracy).
4. **Given** a balance within the tolerance (gauge reading accuracy), **When** shown, **Then** no note appears.
5. **Given** a recorded delivery that is much larger than the rise plus expected use (the tank should be fuller), **When** shown, **Then** the same note appears with the opposite direction ("mehr geliefert als der Pegel zeigt").
6. **Given** story 1's question with a prefilled amount, **When** the operator lowers the amount so far that the balance is outside the tolerance, **Then** the question shows the same hint before confirming (saving is still allowed).
7. **Given** the existing delivery of 22.10.2026 (800 l) in "Daheim", **When** this feature is live, **Then** it is marked and can be corrected or accepted.

---

### Edge Cases

- Several tanks in one property (tank group of feature 015): a delivery belongs to the property and is assigned to the tank with the largest rise (feature 005). The question names the tank whose reading triggered it; a delivery into two tanks at once remains the known limitation of feature 005 (the second tank's rise shows up as its own question).
- The new reading is older than the latest reading (entered late): the interval is the one the reading falls into; question and check use that interval.
- No consumption rate yet (fewer than two known intervals): the prefilled amount is the rise only, and the explanation says that no estimate of the consumption was possible.
- Interval of only hours (reading taken the same day): the estimated consumption is near 0, the prefilled amount is about the rise.
- Editing an existing reading so that it now shows a jump: the question appears after the edit as for a new reading.
- Deleting the reading after the delivery was recorded: the delivery stays; the check of story 2 then uses the remaining neighbouring readings.
- Tolerance: the gauge is read to about ±10–20 l; the check must not fire for such deviations.
- The operator closes the question without choosing: same as "later".

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: After an oil tank reading is saved (typed, photo scan, edit), the system MUST check the interval to the neighbouring readings and, if the rise exceeds the jump threshold of feature 005 and no delivery is recorded in the interval, MUST ask the operator immediately whether a delivery took place.
- **FR-002**: After a bulk import, the system MUST present every probable delivery of the imported readings with the same choices.
- **FR-003**: The question MUST prefill the amount with rise + estimated consumption (current consumption rate × interval days, rounded to whole litres) and show how it is made up; without a rate the amount is the rise and the explanation says so.
- **FR-004**: The question MUST prefill the delivery date with the date of the new reading and MUST only accept dates within the interval.
- **FR-005**: The question MUST offer: record delivery (amount, date, price, supplier editable), reading error (dismiss as in feature 005), later (no change).
- **FR-006**: The record choice MUST only be offered to users who may record deliveries; others MUST see a note that a manager should record it.
- **FR-007**: For every recorded delivery the system MUST compare the interval balance with a tolerance and, outside the tolerance, mark the delivery in the delivery list and on the dashboard with the expected amount and the difference (too little or too much).
- **FR-008**: A marked delivery MUST offer "correct" (form with suggested amount) and "amount is correct" (accept; the mark is not shown again for this delivery).
- **FR-009**: The tolerance MUST cover normal gauge inaccuracy: a deviation of at most max(20 l, 2 % of the delivered amount) MUST NOT be marked.
- **FR-010**: Server-side rules decide whether a question or a mark is due; the interface only displays them (rights and checks stay on the server).
- **FR-011**: Existing behaviour stays: the dashboard notice of feature 005, the consumption calculation and the delivery form work as before; a postponed question leaves the notice in place.

### Key Entities

- **Delivery question**: Derived for one interval of one tank (from/to reading, rise, estimated consumption, suggested amount, date range, tank, property); not stored — "later" changes nothing, "reading error" stores the existing dismissal of feature 005.
- **Delivery plausibility**: Derived per recorded delivery: interval balance, expected amount, difference, direction (too little/too much), state (fits / marked / accepted by the operator).
- **Accepted deviation**: The operator's decision that a marked delivery amount is correct; stored with the delivery so the mark does not come back.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For the October case (730 l → 1546 l, 15 days, about 3 l/day) the question appears directly after saving the reading and suggests an amount between 850 and 880 l (816 l rise plus 15.5 days at the current rate of about 2–3.6 l/day).
- **SC-002**: The existing delivery of 22.10.2026 (800 l) is marked with an expected amount of about 850–880 l; after correcting it, the dashboard shows about 45 l consumption for 07.10.–22.10. instead of 0.
- **SC-003**: No question and no mark appear for rises or deviations within the gauge tolerance (verified with the noisy real readings of feature 005: 1353 → 1365 l).
- **SC-004**: Recording a delivery from the question takes one confirmation when the prefilled values are right.
- **SC-005**: All existing tests of features 005 and 015 pass unchanged.

## Assumptions

- The jump threshold and the clamping rule of feature 005 stay as they are; this feature only asks earlier and checks recorded amounts.
- "Current consumption rate" is the 30-day rate of feature 015 when available, else the yearly rate of feature 005.
- The question is shown in the app after the save; there are no push or mail notifications.
- An accepted deviation needs a small stored flag on the delivery (database migration, constitution IV).
- Bulk import shows the questions in its result summary, not one dialog per image.
