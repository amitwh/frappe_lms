"""Standalone tests for lms.lms.playback_token — no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_playback_token``.
Tokens that carry a *valid* signature over hostile payload bytes are crafted with
``_raw_token`` (signing is something any key holder can do); those tests exercise
the post-signature validation layers: UTF-8, JSON shape, claims, expiry, asset.
"""

import base64
import hashlib
import hmac
import json
import unittest

from lms.lms.playback_token import (
	PLAYBACK_TOKEN_TTL,
	TokenError,
	sign_token,
	verify_token,
)

KEY = b"unit-test-signing-key-material"
OTHER_KEY = b"a-completely-different-key"
USER = "learner@example.com"
ASSET = "MA-2026-00042"
OTHER_ASSET = "MA-2026-99999"
SID = "sess-7f3a2b"
NOW = 1_800_000_000.0
PAYLOAD = {"user": USER, "asset": ASSET, "sid": SID}


def mint(ttl=300, now=NOW, key=KEY, **overrides):
	claims = {**PAYLOAD, **overrides}
	return sign_token(key, claims, ttl, now=now)


def _raw_token(payload_bytes, key=KEY):
	"""Craft a well-signed token over arbitrary payload bytes (edge-case inputs)."""
	signature = hmac.new(key, payload_bytes, hashlib.sha256).digest()
	return f"{_b64url(payload_bytes)}.{_b64url(signature)}"


def _b64url(raw: bytes) -> str:
	return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class TestRoundtrip(unittest.TestCase):
	def test_roundtrip_returns_claims_with_exp(self):
		token = mint()
		claims = verify_token(KEY, token, asset=ASSET, now=NOW + 1)
		self.assertEqual(claims["user"], USER)
		self.assertEqual(claims["asset"], ASSET)
		self.assertEqual(claims["sid"], SID)
		self.assertEqual(claims["exp"], int(NOW + 300))

	def test_default_now_mints_a_currently_valid_token(self):
		token = sign_token(KEY, PAYLOAD, PLAYBACK_TOKEN_TTL)
		self.assertEqual(verify_token(KEY, token, asset=ASSET)["sid"], SID)

	def test_token_is_two_unpadded_base64url_segments(self):
		payload_seg, sig_seg = mint().split(".")
		for seg in (payload_seg, sig_seg):
			self.assertTrue(seg)
			for forbidden in ("=", "+", "/"):
				self.assertNotIn(forbidden, seg)
		pad = "=" * (-len(sig_seg) % 4)
		self.assertEqual(len(base64.urlsafe_b64decode(sig_seg + pad)), 32)  # SHA-256


class TestDeterminism(unittest.TestCase):
	def test_same_inputs_mint_identical_tokens(self):
		self.assertEqual(mint(), mint())

	def test_token_independent_of_claim_dict_order(self):
		reordered = {"sid": SID, "user": USER, "asset": ASSET}
		self.assertEqual(mint(), sign_token(KEY, reordered, 300, now=NOW))

	def test_sign_does_not_mutate_caller_payload(self):
		payload = dict(PAYLOAD)
		sign_token(KEY, payload, 300, now=NOW)
		self.assertEqual(payload, PAYLOAD)


class TestExpiry(unittest.TestCase):
	def test_expired_at_ttl_plus_one_second(self):
		token = mint()  # exp = NOW + 300
		with self.assertRaises(TokenError):
			verify_token(KEY, token, asset=ASSET, now=NOW + 301)

	def test_expired_exactly_at_exp(self):
		token = mint()
		with self.assertRaises(TokenError):
			verify_token(KEY, token, asset=ASSET, now=NOW + 300)

	def test_still_valid_just_before_exp(self):
		token = mint()
		claims = verify_token(KEY, token, asset=ASSET, now=NOW + 300 - 0.001)
		self.assertEqual(claims["sid"], SID)


class TestTampering(unittest.TestCase):
	def test_flipped_payload_character_rejected(self):
		payload_seg, sig_seg = mint().split(".")
		flipped = ("A" if payload_seg[0] != "A" else "B") + payload_seg[1:]
		with self.assertRaises(TokenError):
			verify_token(KEY, f"{flipped}.{sig_seg}", asset=ASSET, now=NOW)

	def test_flipped_signature_character_rejected(self):
		payload_seg, sig_seg = mint().split(".")
		flipped = sig_seg[:-1] + ("A" if sig_seg[-1] != "A" else "B")
		with self.assertRaises(TokenError):
			verify_token(KEY, f"{payload_seg}.{flipped}", asset=ASSET, now=NOW)

	def test_wrong_key_rejected(self):
		token = mint(key=KEY)
		with self.assertRaises(TokenError):
			verify_token(OTHER_KEY, token, asset=ASSET, now=NOW)


class TestAssetBinding(unittest.TestCase):
	def test_token_for_another_asset_rejected(self):
		token = mint()
		with self.assertRaises(TokenError):
			verify_token(KEY, token, asset=OTHER_ASSET, now=NOW)

	def test_asset_argument_is_keyword_only(self):
		token = mint()
		with self.assertRaises(TypeError):
			verify_token(KEY, token, OTHER_ASSET, now=NOW)


class TestMalformedShape(unittest.TestCase):
	GARBAGE_TOKENS = [
		"",
		"noseparator",
		".leaddot",
		"traildot.",
		"three.segments.here",
		"....",
		"!@#$%.^&*()",
		"validchars.invalid!chars",
	]

	def test_garbage_shapes_rejected(self):
		for token in self.GARBAGE_TOKENS:
			with self.subTest(token=token), self.assertRaises(TokenError):
				verify_token(KEY, token, asset=ASSET, now=NOW)

	def test_truncated_token_without_signature_rejected(self):
		with self.assertRaises(TokenError):
			verify_token(KEY, mint().split(".")[0], asset=ASSET, now=NOW)

	def test_non_string_token_rejected(self):
		for token in (None, 42, b"bytes-token", ["a", "b"]):
			with self.subTest(token=token), self.assertRaises(TokenError):
				verify_token(KEY, token, asset=ASSET, now=NOW)


class TestPayloadValidation(unittest.TestCase):
	"""Valid signatures over payloads that must still be rejected."""

	def test_non_utf8_payload_rejected(self):
		token = _raw_token(b"\xff\xfe\x00 not utf8 \x9c")
		with self.assertRaises(TokenError):
			verify_token(KEY, token, asset=ASSET, now=NOW)

	def test_non_json_payload_rejected(self):
		token = _raw_token(b"this is not json")
		with self.assertRaises(TokenError):
			verify_token(KEY, token, asset=ASSET, now=NOW)

	def test_non_object_json_payload_rejected(self):
		token = _raw_token(b"[1, 2, 3]")
		with self.assertRaises(TokenError):
			verify_token(KEY, token, asset=ASSET, now=NOW)

	def test_missing_required_claims_rejected(self):
		cases = [
			{"asset": ASSET, "sid": SID, "exp": int(NOW + 300)},  # no user
			{"user": USER, "sid": SID, "exp": int(NOW + 300)},  # no asset
			{"user": USER, "asset": ASSET, "exp": int(NOW + 300)},  # no sid
			{"user": USER, "asset": ASSET, "sid": SID},  # no exp
		]
		for claims in cases:
			with self.subTest(claims=claims), self.assertRaises(TokenError):
				verify_token(KEY, _raw_token(json.dumps(claims).encode()), asset=ASSET, now=NOW)

	def test_non_string_claims_rejected(self):
		for claim in ("user", "asset", "sid"):
			claims = {**PAYLOAD, claim: 42, "exp": int(NOW + 300)}
			with self.subTest(claim=claim), self.assertRaises(TokenError):
				verify_token(KEY, _raw_token(json.dumps(claims).encode()), asset=ASSET, now=NOW)

	def test_non_integer_exp_rejected(self):
		for exp in (str(int(NOW + 300)), int(NOW + 300) + 0.5, True):
			claims = {**PAYLOAD, "exp": exp}
			with self.subTest(exp=exp), self.assertRaises(TokenError):
				verify_token(KEY, _raw_token(json.dumps(claims).encode()), asset=ASSET, now=NOW)


class TestSignInputValidation(unittest.TestCase):
	def test_missing_claims_rejected(self):
		with self.assertRaises(ValueError):
			sign_token(KEY, {"user": USER, "asset": ASSET}, 300, now=NOW)

	def test_non_string_claims_rejected(self):
		with self.assertRaises(ValueError):
			sign_token(KEY, {"user": None, "asset": ASSET, "sid": SID}, 300, now=NOW)

	def test_caller_supplied_exp_rejected(self):
		with self.assertRaises(ValueError):
			sign_token(KEY, {**PAYLOAD, "exp": 4_102_444_800}, 300, now=NOW)

	def test_non_positive_ttl_rejected(self):
		for ttl in (0, -5):
			with self.subTest(ttl=ttl), self.assertRaises(ValueError):
				sign_token(KEY, PAYLOAD, ttl, now=NOW)


class TestTtlConstant(unittest.TestCase):
	def test_ttl_is_300_seconds(self):
		self.assertEqual(PLAYBACK_TOKEN_TTL, 300)


if __name__ == "__main__":
	unittest.main()
