import frappe


def ensure_gateway_client_if_enabled():
	"""The `mcp-gateway` OAuth client, only where the site wants it. Upstream creates the
	client on every install and migrate whatever the site is for; this fork runs private
	learning sites, so the client is created only where the site sets `mcp_gateway_url` -
	the same setting that points a test site at another gateway."""
	if not frappe.conf.get("mcp_gateway_url"):
		return

	from lms.lms.connector import ensure_gateway_client

	ensure_gateway_client()
