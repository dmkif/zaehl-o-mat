# Data Model: Delivery Question and Plausibility

## Changed table

`oil_deliveries`
| Column | Type | Rule |
|--------|------|------|
| `amount_confirmed` (new) | boolean, not null, server default false | set true by "amount is correct"; reset to false whenever `liters` changes |

Migration `0010_delivery_amount_confirmed`: add column with server default `false`; downgrade drops it. Existing rows become `false` (the October delivery will be marked, SC-002).

## Derived objects (not stored)

**DeliveryQuestion** (per saved oil reading, only when the interval is a probable delivery)
| Field | Meaning |
|-------|---------|
| `meter_id`, `property_id` | tank and property |
| `from_reading_id`, `to_reading_id`, `from_at`, `to_at` | interval (date range for the delivery) |
| `rise` | level after − level before (litres) |
| `estimated_consumption` | rate × days, rounded; null without rate |
| `rate_basis` | `"30d"`, `"365d"` or null |
| `suggested_liters` | rise + estimated consumption, rounded |
| `can_record` | caller may record deliveries (write access) |

**DeliveryPlausibility** (per recorded delivery)
| Field | Meaning |
|-------|---------|
| `state` | `fits`, `marked`, `accepted`, `unknown` (no reading interval around the delivery) |
| `expected_liters` | rise + rate × days |
| `difference` | liters − expected (negative = too little) |
| `direction` | `too_little` / `too_much` / null |

Tolerance: `max(20, 0.02 × liters)`.
