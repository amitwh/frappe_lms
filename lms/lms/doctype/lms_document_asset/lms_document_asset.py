# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import shutil

import frappe
from frappe import _
from frappe.model.document import Document

from lms.lms.document_paths import ASSET_NAME_PATTERN, derivative_path


class LMSDocumentAsset(Document):
	"""One protected document: upload wrap -> (office) soffice PDF derivative -> serving.

	No status logic lives here: kind, office_type, status and
	pdf_derivative_path are owned by lms.lms.api_documents (upload) and
	lms.lms.document_convert (job), so every transition goes through those
	validated paths instead of form saves. The only controller behaviour is
	file lifecycle — ``on_trash`` removes everything the pipeline wrote for
	the row, mirroring LMS Media Asset.
	"""

	def on_trash(self):
		"""Delete the asset's directory and its re-pointed File row along with the row.

		This runs BEFORE frappe's own link check (delete_doc calls on_trash
		first), so a link that would have refused the delete must be refused
		here instead — otherwise the rmtree below destroys files the later
		LinkExistsError rollback cannot bring back. ``LMS Download Log`` is
		the one linking doctype (an append-only audit trail): an asset with
		download logs must be refused before anything on disk is touched.
		Lesson content references are JSON strings, not Link fields, and the
		File row is cleaned up below, so neither needs a guard.

		Without the File cleanup, trashing leaves a File row aimed at the
		pinned originals tree that the rmtree below empties — a dangling row
		whose ``get_full_path`` resolves to a file that no longer exists.
		The name guard is document_paths' own format check (the autoname
		holds it for every row); it keeps a hand-edited oddity from steering
		the delete anywhere but the asset's own directory.
		``derivative_path`` composes that directory's child without creating
		it — ``asset_dir`` would mkdir — under the same validation, so its
		parent is the asset dir.
		"""
		if frappe.db.exists("LMS Download Log", {"document_asset": self.name}):
			frappe.throw(_("Asset {0} has download logs; delete them first.").format(self.name))
		frappe.db.delete("File", {"attached_to_doctype": "LMS Document Asset", "attached_to_name": self.name})
		if not ASSET_NAME_PATTERN.fullmatch(self.name or ""):
			return
		shutil.rmtree(derivative_path(self.name).parent, ignore_errors=True)
