# Research: Reading Profiles

## R1 Prototype evidence
Gateway (Qwen3.5-9B), example set (12 photos), profiles hand-written from the device layouts: identification 12/12, reading 9/12 (generic prompt 6/12). The two-way meter's feed-in photo was reported as register 1.8.0, so the register is a hint, not a hard gate. Self-reflection ("what was missing") was useful for digital/drum meters and invented reasons for the needle gauge → proposals must be measured (FR-011).

## R2 Serial vs. parallel
4 classification calls: serial 40 s, parallel 39 s (one model slot; requests queue). Decision: serial (FR-008).

## R3 Bulk flow
Keep the generic first pass (it delivers the serial and today's matching incl. fuzzy/zoom); then: matched meter with profile → second, short profile read (replaces the value); no match → identification among accessible profiled meters, look-alikes excluded (same recognition text or same profile within the property → ask the user). The extra call costs a few seconds per photo but removes the format guessing; the hint-retry of today is not needed for profiled meters.

## R4 Formatting with the profile
Strip everything but digits and one separator. With known `decimals`: no separator → insert before the last `decimals` digits (digits count must equal `digits` if set); separator present at another position → keep digits, reposition (as today's per-type rule, now per meter); digit count ≠ `digits` → `needs_review = true`, value returned as read (FR-003). `decimals = 0` → integer.

## R5 Prompt shape
`[instruction as quoted data] + previous value line (if any) + 'Answer raw JSON only: {"reading": "...", "register": "..."|null}'`. Recognition texts for identification are listed as `- "<id>": <text>`; the answer must be one of the ids or null; anything else = no identification.

## R6 Measurement
For up to 10 most recent readings with a stored photo of the meter: read with profile A and B, compare with the confirmed value after formatting; report per photo and totals. Same function used by the improve endpoint and the offline script.
