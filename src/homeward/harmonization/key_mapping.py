"""Cross-system identity mapping.

Oracle travelers and SQL Server loyalty members never shared keys. Agents typed
the Oracle reference into loyalty in three formats ('T-000123', '123', 'TRV123'),
and often left it empty, in which case the member is matched on email.

Booking references in payments and surveys are free text: 'BK123', 'BK-000123', ' bk123 '.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

UNMATCHED = "UNMATCHED"

_TRAVELER_REF = re.compile(r"^(?:T-|TRV)?0*(\d+)$", re.IGNORECASE)
_BOOKING_REF = re.compile(r"^(?:BK-?)?0*(\d+)$", re.IGNORECASE)


def normalize_email(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text or None


def parse_traveler_ref(value: object) -> int | None:
    if value is None:
        return None
    match = _TRAVELER_REF.match(str(value).strip())
    return int(match.group(1)) if match else None


def parse_booking_ref(value: object) -> int | None:
    if value is None:
        return None
    match = _BOOKING_REF.match(str(value).strip())
    return int(match.group(1)) if match else None


def traveler_key(traveler_id: object) -> str:
    return f"T{int(str(traveler_id)):08d}"


def member_key(member_id: object) -> str:
    return f"M{int(str(member_id)):08d}"


def build_key_map(travelers: Iterable[dict[str, Any]], members: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map every loyalty member to an Oracle traveler.

    Match order: parsed oracle_traveler_ref, then normalized email. Members that
    match neither are kept with match_method UNMATCHED so they are not lost.
    """
    traveler_ids: set[int] = set()
    by_email: dict[str, int] = {}
    for traveler in travelers:
        if traveler.get("traveler_id") in (None, ""):
            continue
        tid = int(str(traveler["traveler_id"]))
        traveler_ids.add(tid)
        email = normalize_email(traveler.get("email"))
        if email and "@" in email:
            # First traveler with an email wins, deterministically by id.
            if email not in by_email or tid < by_email[email]:
                by_email[email] = tid

    mapping = []
    claimed: dict[int, int] = {}
    for member in sorted(members, key=lambda m: int(str(m.get("member_id")))):
        member_id = int(str(member["member_id"]))
        ref = parse_traveler_ref(member.get("oracle_traveler_ref"))
        email = normalize_email(member.get("email"))
        traveler_id: int | None = None
        method = UNMATCHED
        if ref is not None and ref in traveler_ids:
            traveler_id, method = ref, "ORACLE_REF"
        elif email and email in by_email:
            traveler_id, method = by_email[email], "EMAIL"

        if traveler_id is not None and traveler_id in claimed:
            # Two members pointing at one traveler: keep the first, flag the second.
            method = "DUPLICATE_MEMBER"
        elif traveler_id is not None:
            claimed[traveler_id] = member_id

        mapping.append({
            "member_id": str(member_id),
            "traveler_id": None if traveler_id is None else str(traveler_id),
            "traveler_key": traveler_key(traveler_id) if traveler_id is not None and method != "DUPLICATE_MEMBER"
            else member_key(member_id),
            "match_method": method,
            "oracle_traveler_ref": member.get("oracle_traveler_ref"),
            "email": email,
        })
    return mapping
