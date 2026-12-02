"""
Reading profiles (feature 019): read a meter with a short instruction written for
exactly that meter instead of the long generic prompt.

Pure helpers (prompt building, formatting with the profile's display format,
parsing the identification answer, look-alike detection) plus thin wrappers that
call the vision model through llm_client.

Profile texts are operator data: they are length-limited by the schema and inserted
into the prompt as a quoted data block that cannot be closed from inside.
"""
import json
import re
from pathlib import Path
from typing import Iterable, Optional

from app.services import llm_client
from app.services.ocr_pipeline import sanitize_reading

MAX_RECOGNITION = 300
MAX_INSTRUCTION = 800
_FENCE = '"""'

_READING_SCHEMA = {
    "type": "object",
    "properties": {"reading": {"type": ["string", "null"]}, "register": {"type": ["string", "null"]}},
    "required": ["reading", "register"],
}
_IDENTIFY_SCHEMA = {
    "type": "object",
    "properties": {"meter": {"type": ["string", "null"]}, "confidence": {"type": ["string", "null"]}},
    "required": ["meter", "confidence"],
}
_PROPOSAL_SCHEMA = {
    "type": "object",
    "properties": {
        "recognition": {"type": "string"}, "instruction": {"type": "string"},
        "digits": {"type": ["integer", "null"]}, "decimals": {"type": ["integer", "null"]},
        "register": {"type": ["string", "null"]},
    },
    "required": ["recognition", "instruction", "digits", "decimals", "register"],
}


def _data_block(text: str, limit: int) -> str:
    """Operator text as a quoted block; the fence itself is removed from the text."""
    clean = (text or "").replace(_FENCE, "''")[:limit]
    return f"{_FENCE}\n{clean}\n{_FENCE}"


def _parse_json(text: str) -> dict:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError, TypeError):
        m = re.search(r"\{.*\}", text or "", re.DOTALL)
        try:
            data = json.loads(m.group()) if m else {}
        except (json.JSONDecodeError, RecursionError):
            data = {}
    return data if isinstance(data, dict) else {}


# ── Reading with a profile ────────────────────────────────────────────────────

def build_reading_prompt(profile, last_reading: Optional[float]) -> str:
    lines = [
        "Read the utility meter in the image above.",
        "Instructions for exactly this meter (written by its operator):",
        _data_block(profile.instruction, MAX_INSTRUCTION),
    ]
    if last_reading is not None:
        lines.append(f"Previous reading of this meter: {last_reading:g} (the new reading is usually equal or a bit higher).")
    lines.append('Answer raw JSON only: {"reading": string|null, "register": string|null}')
    return "\n".join(lines)


def format_with_profile(raw, profile) -> tuple[Optional[str], bool]:
    """Format the model's reading with the profile's display format.

    Returns (value, needs_review). needs_review: the digit count does not fit the
    profile; the value is then returned as read (no silent reformatting)."""
    if raw is None:
        return None, False
    text = str(raw).strip().replace(",", ".")
    text = re.sub(r"[^\d.]", "", text)
    all_digits = re.sub(r"\D", "", text)
    if not all_digits:
        return None, False
    decimals, digits = profile.decimals, profile.digits
    if decimals is None:
        return text, False
    if "." in text:
        whole, frac = text.split(".", 1)
        frac = frac.replace(".", "")
    else:
        whole, frac = all_digits, ""

    if decimals == 0:
        value = all_digits
    elif digits and len(all_digits) == digits:
        value = f"{all_digits[:-decimals]}.{all_digits[-decimals:]}"
    elif frac and len(frac) > decimals and (not digits or len(whole) + decimals == digits):
        value = f"{whole}.{frac[:decimals]}"  # extra dial digits beyond the profile
    elif not frac and digits is None and len(all_digits) > decimals:
        value = f"{all_digits[:-decimals]}.{all_digits[-decimals:]}"
    else:
        value = text
    count = len(re.sub(r"\D", "", value))
    needs_review = bool(digits) and count != digits
    if needs_review:
        return text, True
    return value, False


def read_with_profile(filepath: Path, profile, last_reading: Optional[float] = None,
                      already_cropped: bool = False) -> dict:
    """One model call with the profile prompt. LLMError propagates (gateway down/config)."""
    model_profile = llm_client.get_profile()
    max_side = llm_client.CROPPED_MAX_SIDE if already_cropped else model_profile.max_side
    b64 = llm_client.encode_image(llm_client.load_image(filepath), max_side)
    text = llm_client.complete(b64, build_reading_prompt(profile, last_reading), _READING_SCHEMA, model_profile, 180.0)
    data = _parse_json(text)
    raw = sanitize_reading(data.get("reading"))
    value, review = format_with_profile(raw, profile)
    register = data.get("register")
    register = register.strip()[:16] if isinstance(register, str) and register.strip() and register.lower() != "null" else None
    return {"detected_value": value, "needs_review": review, "register": register, "profile_used": True}


# ── Identification ────────────────────────────────────────────────────────────

def build_identify_prompt(candidates: Iterable[tuple[str, str]]) -> str:
    lines = ["Which of these meters is shown in the photo above? Candidates (descriptions written by the operator):"]
    for cid, recognition in candidates:
        lines.append(f'- "{cid}": ' + (recognition or "").replace("\n", " ").replace('"', "'")[:MAX_RECOGNITION])
    lines.append('Answer raw JSON only: {"meter": "<candidate key>" or null if none fits, "confidence": "high"|"low"}')
    return "\n".join(lines)


def parse_identification(text: str, offered: list[str]) -> tuple[Optional[str], Optional[str]]:
    data = _parse_json(text)
    meter = data.get("meter")
    if not isinstance(meter, str) or meter not in offered:
        return None, None
    conf = data.get("confidence") if data.get("confidence") in ("high", "low") else "low"
    return meter, conf


def lookalikes(meters) -> set:
    """Ids of profiled meters whose recognition text equals another one's in the same
    property: identification cannot tell them apart (e.g. three identical oil tanks)."""
    seen: dict = {}
    for m in meters:
        key = (m.property_id, " ".join((m.profile.recognition or "").lower().split()))
        seen.setdefault(key, []).append(m.id)
    return {mid for ids in seen.values() if len(ids) > 1 for mid in ids}


def identify_meter(filepath: Path, candidates: list[tuple[str, str]]) -> tuple[Optional[str], Optional[str]]:
    model_profile = llm_client.get_profile()
    b64 = llm_client.encode_image(llm_client.load_image(filepath), model_profile.max_side)
    text = llm_client.complete(b64, build_identify_prompt(candidates), _IDENTIFY_SCHEMA, model_profile, 120.0)
    return parse_identification(text, [c[0] for c in candidates])


# ── Proposals ─────────────────────────────────────────────────────────────────

_PROPOSE_PROMPT = (
    "Describe the utility meter in the image above so that another reader can (1) recognise exactly this "
    "device among other meters and (2) read its counter correctly.\n"
    "- recognition: one sentence, max 250 characters: kind of meter, brand/model, shape, display kind "
    "(LCD / number drums / pointer dials / needle gauge), printed serial or ID if visible.\n"
    "- instruction: max 5 short sentences: where the counter is, how many digits/drums, which part is the "
    "fraction (red drums, pointer dials with their factors and positions, register codes), how to answer "
    "(example of the answer format).\n"
    "- digits: total number of digits of the answer (integer + fraction), or null.\n"
    "- decimals: number of fractional digits of the answer, or null.\n"
    "- register: register code shown on the display (e.g. 1.8.0), or null.\n"
    'Answer raw JSON only: {"recognition": "...", "instruction": "...", "digits": n|null, "decimals": n|null, "register": "..."|null}'
)

_IMPROVE_PROMPT = (
    "You read the meter in the image above with these instructions:\n{current}\n"
    "Your answer was {wrong!r}, the correct reading is {right!r}.\n"
    "Rewrite the instructions so that a reader gets this photo right next time. Keep everything that is "
    "still correct, add only concrete facts about THIS device that you can see in the photo (number of "
    "drums/digits, position and factor of dials, scale marks, separator). Max 5 short sentences.\n"
    'Answer raw JSON only: {{"instruction": "..."}}'
)


def _clamp_int(v, lo, hi):
    return v if isinstance(v, int) and lo <= v <= hi else None


def propose_profile(filepath: Path) -> dict:
    model_profile = llm_client.get_profile()
    b64 = llm_client.encode_image(llm_client.load_image(filepath), model_profile.max_side)
    data = _parse_json(llm_client.complete(b64, _PROPOSE_PROMPT, _PROPOSAL_SCHEMA, model_profile, 180.0))
    register = data.get("register")
    return {
        "recognition": str(data.get("recognition") or "")[:MAX_RECOGNITION],
        "instruction": str(data.get("instruction") or "")[:MAX_INSTRUCTION],
        "digits": _clamp_int(data.get("digits"), 1, 12),
        "decimals": _clamp_int(data.get("decimals"), 0, 6),
        "register": register if isinstance(register, str) and re.fullmatch(r"[0-9A-Z.:*]{1,16}", register) else None,
    }


def propose_improvement(filepath: Path, profile, wrong: Optional[str], right: str) -> str:
    model_profile = llm_client.get_profile()
    b64 = llm_client.encode_image(llm_client.load_image(filepath), model_profile.max_side)
    prompt = _IMPROVE_PROMPT.format(current=_data_block(profile.instruction, MAX_INSTRUCTION), wrong=wrong, right=right)
    data = _parse_json(llm_client.complete(b64, prompt, {"type": "object"}, model_profile, 180.0))
    return str(data.get("instruction") or "").replace(_FENCE, "''")[:MAX_INSTRUCTION]


def same_value(read: Optional[str], expected: str, decimals: Optional[int]) -> bool:
    """Compare a formatted reading with a stored value at the profile's precision."""
    if read is None:
        return False
    try:
        a, b = float(read), float(expected)
    except ValueError:
        return False
    places = decimals if decimals is not None else 3
    return round(a, places) == round(b, places)


def measure(photos: list[tuple[int, Path, str]], profiles: dict) -> dict:
    """Read every photo with each named profile. photos: (reading_id, path, expected value).
    Returns {"photos": [{reading_id, expected, <name>: value, <name>_ok: bool}], "<name>_ok": n}."""
    rows = []
    totals = {name: 0 for name in profiles}
    for reading_id, path, expected in photos:
        row = {"reading_id": reading_id, "expected": expected}
        for name, prof in profiles.items():
            result = read_with_profile(path, prof)
            ok = same_value(result["detected_value"], expected, prof.decimals)
            row[name] = result["detected_value"]
            row[f"{name}_ok"] = ok
            totals[name] += ok
        rows.append(row)
    return {"photos": rows, **{f"{n}_ok": v for n, v in totals.items()}}
