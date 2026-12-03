# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class LMSDownloadLog(Document):
	"""One audited original-document download, written by the serving code only.

	Append-only: no role holds create, write or delete on the doctype, and the
	only writer is ``get_protected_document`` (lms/lms/api_documents.py), which
	inserts with ``ignore_permissions=True`` after the entitlement and
	``allow_download`` gates pass. There is no update or delete path — a log
	row that could be edited after the fact would not be an audit trail.
	"""
