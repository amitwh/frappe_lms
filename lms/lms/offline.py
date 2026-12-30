"""What the app needs to work without a connection (see lms/offline/sw.js)."""

import os

import frappe

ASSET_TYPES = (".js", ".css", ".woff2")


@frappe.whitelist(methods=["POST"])
def get_offline_assets() -> list[str]:
	"""The build's own files, so saving a course can fetch every screen it may need."""
	root = frappe.get_app_path("lms", "public", "frontend", "assets")
	if not os.path.isdir(root):
		return []
	return sorted(
		f"/assets/lms/frontend/assets/{name}" for name in os.listdir(root) if name.endswith(ASSET_TYPES)
	)
