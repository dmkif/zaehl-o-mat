# Quickstart

1. `cd backend && python -m pytest tests/test_profile_reading.py tests/test_profiles_api.py tests/test_profile_scan_paths.py -q`; full suites; `npx vitest run`.
2. Offline measurement (gateway): `python scripts/profile_eval.py --profiles <profiles.json> --set examples --set db:<export dir>` → table generic vs. profile per meter (SC-001).
3. After deploy: set the initial profiles (operator confirms), bulk-scan the 4 photos of 01.12.2026 → all assigned (SC-003).
