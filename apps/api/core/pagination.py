"""Base64url cursor encoding/decoding helpers for public feeds and search pagination."""

from __future__ import annotations

import base64
import json
from typing import Any

from ninja.errors import HttpError


def encode_cursor(payload: dict[str, Any]) -> str:
    """Encode a JSON-serializable cursor dictionary to a compact base64url string."""
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> dict[str, Any]:
    """Decode a base64url cursor string, raising HTTP 400 (RFC 7807) if invalid."""
    if not cursor or not isinstance(cursor, str) or len(cursor) > 512:
        raise HttpError(400, "Invalid cursor.")
    padded = cursor + ("=" * ((4 - len(cursor) % 4) % 4))
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HttpError(400, "Invalid cursor.") from exc
    if not isinstance(data, dict):
        raise HttpError(400, "Invalid cursor.")
    return data


def decode_offset_cursor(cursor: str | None) -> int:
    """Decode an offset cursor ``{"o": <non-negative int>}`` or return 0 if None."""
    if cursor is None or cursor == "":
        return 0
    data = decode_cursor(cursor)
    offset = data.get("o")
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise HttpError(400, "Invalid cursor.")
    return offset


def encode_offset_cursor(offset: int) -> str:
    """Encode a non-negative integer offset into an opaque cursor."""
    return encode_cursor({"o": int(offset)})
