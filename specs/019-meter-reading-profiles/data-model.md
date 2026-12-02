# Data Model: Reading Profiles

`meter_reading_profiles` (new, one per meter)
| Column | Type | Rule |
|---|---|---|
| meter_id | UUID PK, FK meters.id ON DELETE CASCADE | |
| recognition | text, not null | ≤ 300 chars |
| instruction | text, not null | ≤ 800 chars |
| digits | int null | 1..12, total digits incl. fractional |
| decimals | int null | 0..6 |
| register | varchar(16) null | `^[0-9A-Z.:*]{1,16}$` |
| updated_by_id | UUID null FK users SET NULL | |
| updated_at | timestamptz | |

Derived (not stored): ProfileProposal {recognition, instruction, digits, decimals, register, measurement?}; Measurement {photos: [{reading_id, expected, current, proposed}], current_ok, proposed_ok}.
