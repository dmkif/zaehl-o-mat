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

## R7 Measurement on the stored photos (2026-12-02, gateway Qwen3.5-9B, prototype harness)

49 stored photos with confirmed values (six meters):

| Meter | generic correct | profile correct | photos |
|---|---|---|---|
| Water meter, LCD (HYDRUS) | 10 | 9 | 14 |
| Oil level counter (PROTEUS) | 13 | 13 | 13 |
| Electricity, LCD (Holley) | 11 | 12 | 13 |
| Garden water, drums with red fraction (Optiline) | 4 | 2 | 7 |
| Water, drums + 4 pointer dials (MOM) | 0 | 0 | 1 |
| Water, drums + 4 pointer dials (Metherm) | 0 | 1 | 1 |
| **Total** | **38** | **37** | 49 |

Findings:
- On the long-known meters the generic prompt (tuned on exactly these meters since July) is already good; hand-written profiles do not beat it there and were worse for the Optiline and partly the HYDRUS (the prototype harness reformatted misread digit counts instead of flagging them like the service does with `needs_review`).
- Gains are on meters the generic prompt does not cover: two-way meter (example set), Metherm, one forced-separator case of the Holley.
- Some stored values are themselves wrong and count against both variants (one electricity value with swapped digits, a non-monotonic garden water series).
- Consequence: set a profile only where `scripts/profile_eval.py` shows it reads at least as well as the generic prompt; meters without a profile keep the generic prompt (FR-004). The improvement loop (US4) applies the same rule.
