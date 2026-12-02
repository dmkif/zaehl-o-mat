# Feature Specification: Two-Stage Reading with a Reading Profile per Meter

**Feature Branch**: `019-meter-reading-profiles`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "Zweistufige Ablesung mit Ableseprofil pro Zähler: Jeder Zähler bekommt ein Ableseprofil (kurze Erkennungsbeschreibung, Ableseanleitung, Anzeigeformat: Stellen, Nachkommastellen, Register). Stufe 1 bestimmt den Zähler (Seriennummer-Treffer überspringt die Stufe; sonst Klassifizierung gegen die Profilbeschreibungen der zugänglichen Zähler), Stufe 2 liest mit dem kurzen Profil-Prompt des Zählers. Profile werden beim ersten Foto vom Modell vorgeschlagen und vom Verwalter bestätigt; bei einer Korrektur fragt die App das Modell, welche Information gefehlt hat, und schlägt eine Profiländerung vor, die nur nach Messung gegen die gespeicherten Fotos des Zählers übernommen wird. Bulk-Import seriell. Datenbasis: 49 Fotos mit Werten aus der Datenbank plus Beispielbilder."

## Background

The local vision model (about 9B parameters) reads meters with one long, generic prompt that has to cover every kind of display. Measured on the example photos it gets 6 of 12 readings right: it forces one decimal on every electricity meter (the new two-way meter shows whole kWh), it does not know that the main water meter has 5 drums plus 4 pointer dials, and each new rule makes the prompt longer and the model worse.

A prototype with two stages did better on the same 12 photos: first "which of our meters is this?" (12 of 12 correct), then a short instruction written for exactly that meter (9 of 12 correct). Bulk scans also fail today when a meter has no serial number or the model misreads one digit of it.

Asking the model afterwards "what information was missing?" gives useful hints for some meters (digit count, dial order) and invented explanations for others (needle gauge). Such hints are therefore only suggestions that must prove themselves on the meter's stored photos.

There are 49 stored photos with confirmed values in the database plus the example set; they are the measurement basis.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Readings use the meter's own reading profile (Priority: P1)

Each meter can have a reading profile: a short description to recognise it on a photo, a short reading instruction, and the display format (number of digits, decimal places, register code). When a photo is scanned for a meter with a profile, the model gets that meter's short instruction instead of the long generic prompt, and the result is checked against the meter's display format.

**Why this priority**: This is where the measured gain comes from (6 → 9 of 12) and it fixes the two-way meter's forced decimal without code per meter type.

**Independent Test**: Give the two-way meter the profile "6 digits, whole kWh, register code left"; scan the photo of its consumption register: the reading is 263 (not 26.3) and the register 1.8.0 is reported.

**Acceptance Scenarios**:

1. **Given** a meter with a profile, **When** a photo is scanned for that meter (meter page or after it was identified), **Then** the meter's reading instruction is used and the value is formatted with the profile's decimal places (e.g. 0 for the two-way meter, 1 for the old electricity meter, 3 for water).
2. **Given** a meter without a profile, **When** a photo is scanned, **Then** the current generic prompt and behaviour are used unchanged.
3. **Given** a profile with a register code, **When** the model reports a different register, **Then** the scan result says so (the warning of feature 017 can build on it).
4. **Given** a reading that does not match the profile's digit count, **When** it is returned, **Then** the result is marked for review instead of being silently reformatted.
5. **Given** the last confirmed reading of the meter, **When** the profile instruction is sent, **Then** the previous value is included as context as today (hint), unchanged in meaning.

---

### User Story 2 - Identify the meter first when the serial number does not settle it (Priority: P1)

In a bulk scan (or a scan without a selected meter) the app first tries the serial number. If no meter matches, it asks the model which of the user's accessible meters with a profile is shown, using the profiles' recognition descriptions, and then reads with that meter's instruction. If the model cannot decide, the photo stays unassigned as today.

**Why this priority**: Today's bulk scan of 01.12. assigned 1 of 4 photos; the oil tank has no serial number at all.

**Independent Test**: Bulk scan of the oil tank photo (no serial) and of the old electricity meter with a misread serial: both are assigned to the right meter and read with their profiles.

**Acceptance Scenarios**:

1. **Given** a photo whose serial number matches a meter, **When** scanned, **Then** no identification step is made (no extra model call) and the matched meter's profile is used.
2. **Given** a photo without matching serial, **When** scanned, **Then** the model chooses among the accessible meters with a profile and the result names the chosen meter and whether the choice was confident.
3. **Given** the model answers "none" or an unknown meter, **When** scanned, **Then** the photo stays unassigned and the generic reading result is shown as today.
4. **Given** several photos in a bulk scan, **When** processed, **Then** they are processed one after another (measured: parallel requests bring no speed-up on the single model slot).
5. **Given** a user with access to only some properties, **When** meters are identified, **Then** only meters of those properties are candidates.

---

### User Story 3 - Create a profile from a photo (Priority: P2)

For a meter without a profile, a manager can ask the app to propose one from a stored photo of the meter: the model describes how to recognise the meter and how its display is read; the manager edits and saves it. Profiles can be edited any time.

**Why this priority**: Without a simple way to create profiles, US1/US2 help only meters someone writes profiles for by hand.

**Independent Test**: For a main water meter with drums and pointer dials, "Profil vorschlagen" produces a description and instruction mentioning drums and red pointer dials; after saving, a scan uses it.

**Acceptance Scenarios**:

1. **Given** a meter with at least one stored photo, **When** a manager asks for a proposal, **Then** a recognition description, a reading instruction and a display format are proposed for editing; nothing is saved until confirmed.
2. **Given** a proposal, **When** saved, **Then** the profile applies to the next scan of that meter.
3. **Given** a user who may only read the property, **When** viewing a meter, **Then** they see whether a profile exists but cannot create or change it.
4. **Given** the existing meters, **When** this feature is introduced, **Then** profiles for them can be set from the prototype texts (initial set), not created automatically without confirmation.

---

### User Story 4 - Improve a profile from corrections, only if it measures better (Priority: P3)

When a manager corrects a value that came from a scan, they can ask for a profile improvement: the app shows the photo, the wrong and the right value to the model, asks which information was missing, and turns the answer into a proposed profile change. Before it is offered for saving, the proposal is measured against the stored photos of this meter with confirmed values: it is only offered when it reads at least as many of them correctly as the current profile and gets the corrected photo right.

**Why this priority**: Valuable for continuous improvement, but depends on US1–US3 and costs model time.

**Independent Test**: Correct the main water meter's reading; the proposed change is measured on its stored photos and the result ("aktuell 0/1, Vorschlag 1/1") is shown before saving.

**Acceptance Scenarios**:

1. **Given** a corrected scan value, **When** the manager asks for an improvement, **Then** a proposed profile text and the measurement (current vs. proposed, per photo) are shown.
2. **Given** a proposal that reads fewer stored photos correctly than the current profile, **When** measured, **Then** it is not offered for saving and the reason is shown.
3. **Given** a meter with many stored photos, **When** measured, **Then** at most the 10 most recent photos are used and the time needed is shown beforehand.

---

### Edge Cases

- The same meter model twice (three identical oil tanks): identification cannot tell them apart by appearance; the bulk scan must then ask the user to choose among them (the profile description alone is not enough).
- A photo of a register the profile does not expect (feed-in photo while the consumption meter is selected): reported, not silently saved (builds on feature 017).
- A profile instruction that is very long: limited in length so the short-prompt advantage remains.
- The model is unreachable: scan errors as today; no fallback to guessing a meter.
- Stored photo files missing: such readings are skipped in measurements.
- A profile change must never change stored readings.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each meter MUST be able to hold one reading profile: recognition description, reading instruction, display format (digits, decimal places, optional register code).
- **FR-002**: A scan for a meter with a profile MUST use the profile's instruction (plus the existing previous-value hint) instead of the generic prompt and MUST format the value with the profile's decimal places.
- **FR-003**: A value whose digit count differs from the profile MUST be marked for review, not reformatted.
- **FR-004**: Meters without a profile MUST behave exactly as today.
- **FR-005**: A scan without a serial number match MUST, if the user has accessible meters with profiles, ask the model to choose among them by their recognition descriptions and then read with the chosen meter's instruction; an unknown or "none" answer leaves the photo unassigned.
- **FR-006**: A serial number match MUST skip the identification step.
- **FR-007**: Meters with identical recognition descriptions in the same property MUST NOT be auto-assigned by identification; the user chooses.
- **FR-008**: Bulk scans MUST process photos one after another.
- **FR-009**: Managers and admins of a property MUST be able to view, create, edit and delete profiles of its meters; read-only members can only see whether a profile exists. Rules are enforced on the server.
- **FR-010**: Managers MUST be able to request a profile proposal from a stored photo; the proposal is only saved after confirmation.
- **FR-011**: After correcting a scanned value, managers MUST be able to request an improvement proposal that is measured on up to 10 recent stored photos of the meter with confirmed values and offered only if it is not worse than the current profile and reads the corrected photo right.
- **FR-012**: Profile texts MUST be length-limited (recognition ≤ 300 characters, instruction ≤ 800 characters) and treated as data in prompts (no secrets, no instructions to ignore rules).
- **FR-013**: The measurement of profiles against stored photos MUST be repeatable offline by the operator with the confirmed readings as ground truth.

### Key Entities

- **Reading profile**: belongs to one meter; recognition description, reading instruction, digits, decimal places, register code (optional), last changed by/when.
- **Profile proposal**: not stored; model-generated text for a new profile or an improvement, with its measurement result.
- **Measurement**: per proposal and photo: expected value (confirmed reading), value read with current profile, value read with proposed profile.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the example set plus the stored photos with confirmed values, readings with profiles are correct at least as often as with the generic prompt for every meter, and overall more often (target: example set 9 of 12 or better, previously 6).
- **SC-002**: Meter identification picks the right meter for at least 95 % of the photos whose meter has a profile and a distinct appearance.
- **SC-003**: A bulk scan like the one of 01.12.2026 (4 photos) assigns all photos of meters with profiles, including the oil tank without serial number.
- **SC-004**: A scan with a profile is not slower than today's generic scan (short instruction instead of the long prompt; identification only without serial match).
- **SC-005**: Existing scan tests and the browser E2E pass unchanged for meters without profiles.

## Assumptions

- The model stays Qwen3.5-9B on the gateway; the approach does not depend on a particular model.
- Profiles are per meter (not per meter type), because meters of one type differ (old vs. two-way electricity meter).
- Initial profiles for the existing meters are taken from the prototype texts and set after deployment by the operator (or with the operator's confirmation).
- Profile texts are written in English for the model; the interface around them is German.
- Adding the profile requires a database migration (constitution IV).
- The needle gauge of the oil tanks remains the weakest case; a dedicated image-analysis approach is out of scope.
