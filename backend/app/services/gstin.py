import re
from dataclasses import dataclass

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")

INDIAN_STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman & Diu (Old)",
    "26": "Dadra & Nagar Haveli and Daman & Diu",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Old)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
    "99": "Centre Jurisdiction",
}

OCR_CONFUSION_PAIRS: dict[str, list[str]] = {
    "O": ["0"],
    "0": ["O"],
    "I": ["1"],
    "1": ["I", "L"],
    "L": ["1"],
    "S": ["5"],
    "5": ["S"],
    "B": ["8"],
    "8": ["B"],
    "Z": ["2"],
    "2": ["Z"],
    "G": ["6"],
    "6": ["G"],
}


@dataclass
class GSTINCheckResult:
    raw: str
    normalized: str
    is_valid: bool
    state_code: str | None = None
    state_name: str | None = None
    expected_checksum: str | None = None
    actual_checksum: str | None = None
    error_reason: str | None = None
    ocr_hint: str | None = None


def compute_gstin_checksum(first_14: str) -> str:
    """Official Indian GSTIN Mod-36 checksum calculation."""
    s = first_14.upper()
    if len(s) != 14:
        raise ValueError("Expected 14 characters to compute GSTIN checksum.")
    total = 0
    for idx, ch in enumerate(s):
        if ch not in GSTIN_CHARS:
            raise ValueError(f"Invalid GSTIN character '{ch}'.")
        factor = 1 if idx % 2 == 0 else 2
        val = GSTIN_CHARS.index(ch) * factor
        total += (val // 36) + (val % 36)
    check_val = (36 - (total % 36)) % 36
    return GSTIN_CHARS[check_val]


def make_valid_gstin(first_14: str) -> str:
    return first_14.upper() + compute_gstin_checksum(first_14)


def _find_ocr_confusion_hint(normalized: str) -> str | None:
    if len(normalized) != 15:
        return None
    # Try single-character OCR confusion swaps
    for idx, ch in enumerate(normalized):
        for alt in OCR_CONFUSION_PAIRS.get(ch, []):
            candidate = normalized[:idx] + alt + normalized[idx + 1 :]
            if (
                GSTIN_REGEX.match(candidate)
                and candidate[:2] in INDIAN_STATE_CODES
                and compute_gstin_checksum(candidate[:14]) == candidate[14]
            ):
                return (
                    f"Character {idx + 1} failed check — try replacing '{ch}' with '{alt}' "
                    f"(suggested valid GSTIN: {candidate})."
                )
    return None


def validate_gstin(gstin: str | None) -> GSTINCheckResult:
    if not gstin or not gstin.strip():
        return GSTINCheckResult(
            raw=gstin or "",
            normalized="",
            is_valid=False,
            error_reason="GSTIN is missing.",
        )

    normalized = re.sub(r"\s+", "", gstin).upper()
    if len(normalized) != 15:
        return GSTINCheckResult(
            raw=gstin,
            normalized=normalized,
            is_valid=False,
            error_reason=f"Expected 15 characters, got {len(normalized)}.",
            ocr_hint="Check for dropped or extra OCR characters around the GSTIN.",
        )

    state_code = normalized[:2]
    state_name = INDIAN_STATE_CODES.get(state_code)

    if not GSTIN_REGEX.match(normalized):
        hint = _find_ocr_confusion_hint(normalized)
        if not hint:
            if normalized[13] != "Z":
                hint = f"Character 14 must be 'Z' (found '{normalized[13]}' — check Z vs 2)."
            else:
                hint = "Verify 15-char format: 2-digit state + 10-char PAN + entity code + 'Z' + check char."
        return GSTINCheckResult(
            raw=gstin,
            normalized=normalized,
            is_valid=False,
            state_code=state_code if state_code.isdigit() else None,
            state_name=state_name,
            error_reason="GSTIN does not match the official 15-character structure.",
            ocr_hint=hint,
        )

    if not state_name:
        return GSTINCheckResult(
            raw=gstin,
            normalized=normalized,
            is_valid=False,
            state_code=state_code,
            error_reason=f"Unknown Indian state code '{state_code}'.",
            ocr_hint="Valid state codes are 01–38 (plus 97/99).",
        )

    expected = compute_gstin_checksum(normalized[:14])
    actual = normalized[14]
    if expected != actual:
        hint = _find_ocr_confusion_hint(normalized)
        if not hint:
            hint = f"Character 15 failed Mod-36 checksum — expected '{expected}', found '{actual}' (check 0/O, 1/I, 5/S, 8/B)."
        return GSTINCheckResult(
            raw=gstin,
            normalized=normalized,
            is_valid=False,
            state_code=state_code,
            state_name=state_name,
            expected_checksum=expected,
            actual_checksum=actual,
            error_reason=f"Mod-36 checksum mismatch (expected '{expected}', got '{actual}').",
            ocr_hint=hint,
        )

    return GSTINCheckResult(
        raw=gstin,
        normalized=normalized,
        is_valid=True,
        state_code=state_code,
        state_name=state_name,
        expected_checksum=expected,
        actual_checksum=actual,
    )
