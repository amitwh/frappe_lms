# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Clear the content hash of every File row re-pointed into the pinned
documents tree.

create_document_asset moves an upload to /private/documents/<asset>/ and
re-points its File row there. Rows that kept their upload-time content hash
poisoned frappe's upload deduplication: a later upload of the same bytes
matched the row, adopted the pinned url, and frappe's own get_full_path —
which is_safe_path refuses for that tree — threw "Cannot access file path"
before the LMS ever ran. The re-point clears the hash going forward; this
patch clears it for rows already wrapped.
"""

import frappe


def execute():
	frappe.db.sql(
		"""UPDATE `tabFile`
		   SET content_hash = NULL
		   WHERE file_url LIKE '/private/documents/%%' AND content_hash IS NOT NULL"""
	)
