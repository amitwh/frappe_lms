"""Which build the server is serving (written by frontend/buildInfo.js)."""

import json
from pathlib import Path

import frappe

import lms


@frappe.whitelist(methods=["POST"])
def get_build_info() -> dict:
	path = Path(frappe.get_app_path("lms", "public", "frontend", "build.json"))
	try:
		info = json.loads(path.read_text())
	except (OSError, ValueError):
		info = {}
	return {
		"version": info.get("version") or lms.__version__,
		"commit": info.get("commit"),
		"built_at": info.get("built_at"),
	}
