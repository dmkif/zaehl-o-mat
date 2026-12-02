# API Contract (additive)

`GET /api/properties/{pid}/meters/{mid}/profile` (read) → profile or `null` (200; no profile is not an error).
`PUT  .../profile` (write) body {recognition, instruction, digits?, decimals?, register?} → profile.
`DELETE .../profile` (write) → 204.
`POST .../profile/propose` (write, rate-limited) body {reading_id?} (default latest reading with photo) → proposal (not saved). 409 if the meter has no photo; 503 if no model.
`POST .../profile/improve` (write, rate-limited) body {reading_id, correct_value} → {proposal, measurement}; `offer: bool` (false when worse / corrected photo still wrong).

Scan results (`/ocr/scan`, `/ocr/hint-rescan`, bulk items) gain: `register` (str|null), `needs_review` (bool), `identified_by` ("serial"|"profile"|null), `profile_used` (bool).
Errors as usual: 401, 403/404, 422, 429, 503.
