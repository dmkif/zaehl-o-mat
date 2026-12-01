# Research: Delivery Question and Plausibility

## R1 Where the question comes from
- **Decision**: The server attaches `delivery_question` to the reading create/update response of oil meters. Bulk import saves readings through the same endpoint, so it gets the same object per reading.
- **Rationale**: One rule (feature 005's probable delivery) and one place; the client never decides (FR-010). No extra round trip.
- **Alternatives**: client compares with the previous value (duplicates the threshold logic, misses deliveries); separate check endpoint (extra call per save, easy to forget in bulk).

## R2 Which interval
- **Decision**: After saving, run `load_oil_results` for the meter's property and take the probable-delivery interval that has the saved reading as its start or end (a late-entered older reading can create a jump to the next reading).
- **Rationale**: Reuses feature 005 exactly (threshold, dismissals, recorded deliveries); covers edits and out-of-order entry.

## R3 Suggested amount
- **Decision**: `suggested = round(rise + rate × days)`, rate = 30-day rate of feature 015 if available, else yearly rate; without a rate the suggestion is the rise and `rate_basis = null`.
- **Rationale**: A delivery refills what was used in between too. October case: rise 816 l + 3.0 l/day × 15.5 days ≈ 862 l (SC-001 range 850–880; the 30-day rate at save time was 3.6 l/day → ≈ 871 l).
- **Alternatives**: rise only (systematically too low, the October error); yearly rate always (ignores winter pace).

## R4 Plausibility and tolerance
- **Decision**: For a delivery in interval (before, after]: `expected = (after − before) + rate × days`, `difference = liters − expected`; marked when `|difference| > max(20, 0.02 × liters)`; direction `too_little` / `too_much`; `amount_confirmed` turns a mark into `accepted`.
- **Rationale**: Gauge reading is ±10–20 l; 2 % covers large deliveries. Deliveries outside any reading interval (no reading after yet) are `unknown`, not marked.
- **Rate**: same choice as R3. The rate contains the clamped interval itself and is therefore slightly low; the October case lands in 850–880 l. Pinned by a test.

## R5 Storing "amount is correct"
- **Decision**: Boolean `amount_confirmed` on `oil_deliveries`, default false, set through the existing PATCH; changing `liters` resets it to false.
- **Rationale**: The decision belongs to that delivery; a separate table is overkill. Resetting on amount change keeps the check honest.

## R6 Client behaviour
- **Decision**: `DeliveryQuestion.vue` dialog opened by `MeterDetail` when the save response has a question; "record" posts to the existing delivery endpoint with the edited values (date limited to the interval on the client); "reading error" posts to the existing dismiss endpoint; closing = later. Bulk import lists questions in its summary with the same three actions. Users without `can_record` see the note without the record button.
