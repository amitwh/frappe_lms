# Copyright (c) 2026, FOSS United and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.connector import CLIENT_ID
from lms.lms.gateway import ensure_gateway_client_if_enabled


class TestGatewayOptIn(FrappeTestCase):
	def setUp(self):
		super().setUp()
		self._delete_gateway_client()

	def tearDown(self):
		self._delete_gateway_client()
		super().tearDown()

	def _delete_gateway_client(self):
		# A site that migrated before the gate keeps the client the bare call made;
		# the tests below want the absent state they each assume.
		if frappe.db.exists("OAuth Client", CLIENT_ID):
			frappe.delete_doc("OAuth Client", CLIENT_ID, force=True)

	def test_a_call_without_gateway_in_conf_creates_no_client(self):
		self.assertFalse(frappe.db.exists("OAuth Client", CLIENT_ID))
		with patch.dict(frappe.conf):
			frappe.conf.pop("mcp_gateway_url", None)
			ensure_gateway_client_if_enabled()
		self.assertFalse(frappe.db.exists("OAuth Client", CLIENT_ID))

	def test_b_call_with_gateway_in_conf_creates_the_client_for_that_gateway(self):
		with patch.dict(frappe.conf, {"mcp_gateway_url": "https://gateway.example.invalid"}):
			ensure_gateway_client_if_enabled()
			self.assertEqual(
				frappe.db.get_value("OAuth Client", CLIENT_ID, "redirect_uris"),
				"https://gateway.example.invalid/site/callback",
			)

	def test_c_hooks_point_at_the_gated_call_not_the_bare_one(self):
		frappe.cache.delete_value("app_hooks")
		for hook in ("after_install", "after_migrate"):
			handlers = frappe.get_hooks(hook)
			self.assertIn("lms.lms.gateway.ensure_gateway_client_if_enabled", handlers)
			self.assertNotIn("lms.lms.connector.ensure_gateway_client", handlers)
