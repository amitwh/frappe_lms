"""HMAC-signed playback tokens for protected media (frappe-free core).

A token authorises one user to stream one media asset for a short window. It is
two unpadded base64url segments joined by a dot::

	<b64url(payload_json)>.<b64url(hmac_sha256(key, payload_json_bytes))>

The signature covers the exact payload bytes carried in the token: ``sign_token``
serialises the claims once and MACs those bytes; ``verify_token`` MACs the bytes
decoded from the received segment — never a re-serialised copy of the parsed
claims — and compares digests with ``hmac.compare_digest`` (constant time).

Claims: ``user`` (str), ``asset`` (str, the LMS Media Asset name), ``sid`` (str,
caller-generated session id), ``exp`` (int epoch, set here from ttl + now). A
token minted for asset A fails verification against asset B, so a token lifted
from one asset's playlist is useless on another's segment or key endpoint.

Only the standard library is used; the frappe glue (fetching ``encryption_key``
from site config) belongs to the serving API.
"""

import base64
import binascii
import hmac
import json
import time

PLAYBACK_TOKEN_TTL = 300
"""Seconds a playback token stays valid after minting."""

_DIGEST = "sha256"
_REQUIRED_STR_CLAIMS = ("user", "asset", "sid")


class TokenError(Exception):
	"""A playback token is malformed, forged, expired or bound to another asset."""


def _b64url_encode(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
	"""Strict base64url decode: any character outside the alphabet raises."""
	padded = segment + "=" * (-len(segment) % 4)
	return base64.b64decode(padded, altchars=b"-_", validate=True)


def _mac(key: bytes, payload_bytes: bytes) -> bytes:
	return hmac.new(key, payload_bytes, _DIGEST).digest()


def _validated_claims(payload: dict) -> dict:
	"""Copy ``payload`` after checking the three caller-supplied string claims."""
	if not isinstance(payload, dict):
		raise ValueError(f"payload must be a dict of claims, got {payload!r}")
	claims = dict(payload)
	for name in _REQUIRED_STR_CLAIMS:
		if not isinstance(claims.get(name), str):
			raise ValueError(f"payload claim {name!r} must be a string, got {claims.get(name)!r}")
	return claims


def sign_token(key: bytes, payload: dict, ttl_seconds: int, now: float | None = None) -> str:
	"""Mint a token over ``payload`` ({user, asset, sid}) expiring in ``ttl_seconds``.

	``exp`` is owned by the signer: passing it in ``payload`` raises, so a stale
	caller value can never be silently shipped. ``now`` defaults to ``time.time()``
	and exists so callers and tests can pin the clock.
	"""
	claims = _validated_claims(payload)
	if "exp" in claims:
		raise ValueError("payload must not carry an 'exp' claim; sign_token sets it from ttl_seconds")
	if not isinstance(ttl_seconds, int) or isinstance(ttl_seconds, bool) or ttl_seconds <= 0:
		raise ValueError(f"ttl_seconds must be a positive integer, got {ttl_seconds!r}")
	issued_at = time.time() if now is None else now
	claims["exp"] = int(issued_at + ttl_seconds)
	payload_bytes = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode("utf-8")
	return f"{_b64url_encode(payload_bytes)}.{_b64url_encode(_mac(key, payload_bytes))}"


def verify_token(key: bytes, token: str, *, asset: str, now: float | None = None) -> dict:
	"""Check a token's signature, expiry and asset binding; return its claims.

	``asset`` is keyword-only and mandatory: the segment/key endpoints pass the
	asset from the URL, so a token minted for asset A must fail on asset B.
	Raises ``TokenError`` when the token is not two well-formed base64url
	segments, the signature does not match, the payload is not a UTF-8 JSON
	object carrying the required claims, it has expired, or its ``asset`` claim
	differs from ``asset``. ``now`` defaults to ``time.time()``.
	"""
	if not isinstance(token, str):
		raise TokenError(f"Playback token must be a string, got {type(token).__name__}")
	parts = token.split(".")
	if len(parts) != 2 or not parts[0] or not parts[1]:
		raise TokenError("Playback token must be two non-empty base64url segments joined by '.'")
	try:
		payload_bytes = _b64url_decode(parts[0])
		signature = _b64url_decode(parts[1])
	except (binascii.Error, ValueError) as exc:
		raise TokenError(f"Playback token segments are not valid base64url: {exc}") from exc
	if not hmac.compare_digest(_mac(key, payload_bytes), signature):
		raise TokenError("Playback token signature mismatch")
	try:
		payload_text = payload_bytes.decode("utf-8")
	except UnicodeDecodeError as exc:
		raise TokenError("Playback token payload is not valid UTF-8") from exc
	try:
		claims = json.loads(payload_text)
	except json.JSONDecodeError as exc:
		raise TokenError("Playback token payload is not valid JSON") from exc
	if not isinstance(claims, dict):
		raise TokenError("Playback token payload must be a JSON object")
	for name in _REQUIRED_STR_CLAIMS:
		if name not in claims:
			raise TokenError(f"Playback token payload is missing the {name!r} claim")
		if not isinstance(claims[name], str):
			raise TokenError(f"Playback token claim {name!r} must be a string")
	exp = claims.get("exp")
	if not isinstance(exp, int) or isinstance(exp, bool):
		raise TokenError("Playback token claim 'exp' must be an integer epoch")
	checked_at = time.time() if now is None else now
	if checked_at >= exp:
		raise TokenError(f"Playback token expired at {exp}")
	if claims["asset"] != asset:
		raise TokenError(f"Playback token is not valid for asset {asset!r}")
	return claims
