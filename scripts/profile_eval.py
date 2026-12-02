#!/usr/bin/env python3
"""
Feature 019: measure reading profiles against photos with known values.

Compares the generic prompt (today's _llm_fallback) with each meter's profile prompt.

Photo sets (any number of --set):
  examples            Beispielzähler/ground-truth.json (needs "profile" keys via --map)
  db:<dir>            <dir>/labels.json + <dir>/img/ from a database export
                      (labels: file, meter, meter_type, value)

Profiles: JSON with {"profiles": {key: {recognition, instruction, digits, decimals, register}}}
(keep it outside the repository, e.g. in the gitignored Beispielzähler/: profiles contain serial numbers); --map maps a label's
meter name or image name to a profile key, e.g. --map Kaltwasser=hydrus.

Model access like the backend: GATEWAY_BASE_URL, GATEWAY_API_KEY, GATEWAY_PROFILE.
"""
import argparse
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from pydantic import SecretStr  # noqa: E402

from app.services import llm_client, ocr_pipeline, profile_reading  # noqa: E402


def load_set(spec: str) -> list[dict]:
    if spec == "examples":
        truth = json.loads((ROOT / "Beispielzähler" / "ground-truth.json").read_text(encoding="utf-8"))
        return [{"path": ROOT / "Beispielzähler" / k, "label": k, "meter_type": v["meter_type"], "value": v["reading"]}
                for k, v in truth.items() if not k.startswith("_")]
    if spec.startswith("db:"):
        d = Path(spec[3:])
        return [{"path": d / "img" / x["file"], "label": x["meter"], "meter_type": x["meter_type"], "value": x["value"]}
                for x in json.loads((d / "labels.json").read_text(encoding="utf-8"))]
    raise SystemExit(f"unknown set {spec}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", type=Path, required=True)
    ap.add_argument("--set", action="append", required=True)
    ap.add_argument("--map", action="append", default=[], help="label-substring=profile-key")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    s = llm_client.settings
    s.ocr_backend = "gateway"
    s.gateway_base_url = os.environ["GATEWAY_BASE_URL"]
    s.gateway_api_key = SecretStr(os.environ["GATEWAY_API_KEY"])
    s.gateway_profile = os.environ.get("GATEWAY_PROFILE", "local-only")
    s.gateway_timeout_s = 300.0

    profiles = {k: SimpleNamespace(**{f: v.get(f) for f in ("recognition", "instruction", "digits", "decimals", "register")})
                for k, v in json.loads(args.profiles.read_text(encoding="utf-8"))["profiles"].items()}
    mapping = dict(m.split("=", 1) for m in args.map)

    rows, per = [], {}
    for spec in args.set:
        for x in load_set(spec):
            key = next((v for k, v in mapping.items() if k in x["label"]), None)
            if key is None or not x["path"].is_file():
                continue
            prof = profiles[key]
            generic, _ = ocr_pipeline._llm_fallback(x["path"], meter_type=x["meter_type"])
            with_profile = profile_reading.read_with_profile(x["path"], prof)
            g_ok = profile_reading.same_value(generic, x["value"], prof.decimals)
            p_ok = profile_reading.same_value(with_profile["detected_value"], x["value"], prof.decimals)
            a = per.setdefault(key, [0, 0, 0])
            a[0] += g_ok
            a[1] += p_ok
            a[2] += 1
            rows.append({"set": spec, "label": x["label"], "expected": x["value"], "generic": generic,
                         "profile": with_profile["detected_value"], "needs_review": with_profile["needs_review"],
                         "generic_ok": g_ok, "profile_ok": p_ok})
            print(f"{x['label'][:28]:28} exp {x['value']:>10}  generic {str(generic):>12} {'OK' if g_ok else '--'}  "
                  f"profile {str(with_profile['detected_value']):>12} {'OK' if p_ok else '--'}", flush=True)
    print("\nper profile: generic / profile / photos")
    for k, (g, p, n) in per.items():
        print(f"  {k:10} {g:3} / {p:3} / {n}")
    print(f"TOTAL generic {sum(v[0] for v in per.values())}  profile {sum(v[1] for v in per.values())}  of {sum(v[2] for v in per.values())}")
    if args.json:
        args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
