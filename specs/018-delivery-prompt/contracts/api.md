# API Contract: Delivery Question and Plausibility (additive)

## Readings (create/update)
`POST /api/properties/{pid}/meters/{mid}/readings/` and `PATCH .../readings/{rid}`: response gets
```json
"delivery_question": null | {
  "meter_id": "…", "property_id": "…",
  "from_reading_id": 48, "to_reading_id": 62,
  "from_at": "2026-10-07T09:01:00Z", "to_at": "2026-10-22T20:49:00Z",
  "rise": 816, "estimated_consumption": 46, "rate_basis": "30d",
  "suggested_liters": 862, "can_record": true
}
```
Only for oil meters; null when the interval is not a probable delivery.

## Oil deliveries
`GET /api/properties/{pid}/oil-deliveries/`: each item gets
```json
"amount_confirmed": false,
"plausibility": {"state": "marked", "expected_liters": 861, "difference": -61, "direction": "too_little"}
```
`PATCH /api/properties/{pid}/oil-deliveries/{id}` accepts `"amount_confirmed": true|false` (write access); a changed `liters` resets it to false.

## Dashboard
`GET /api/dashboard/summary` gets `oil_delivery_warnings`: list of `{property_id, delivery_id, delivered_at, liters, expected_liters, difference, direction}` for marked deliveries of accessible properties.

## Errors
Existing rules: 401 unauthenticated, 403/404 foreign property or meter, 422 invalid body (e.g. non-bool `amount_confirmed`).
