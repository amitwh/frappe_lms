# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import shutil

from frappe.model.document import Document

from lms.lms.media_paths import ASSET_NAME_PATTERN, hls_dir, key_path


class LMSMediaAsset(Document):
	"""One protected video: chunked upload -> AES-128 HLS transcode -> serving.

	No status logic lives here: status, received_bytes and error are owned by
	lms.lms.api_media (upload) and lms.lms.media_transcode (job), so every
	transition goes through those validated paths instead of form saves. The
	only controller behaviour is file lifecycle — ``on_trash`` removes
	everything the pipeline wrote for the row.
	"""

	def on_trash(self):
		"""Delete the asset's directory tree and AES key along with the row.

		Without this, the upload parts, the original, the HLS tree and the key
		would orphan on disk under private/media. The name guard is
		media_paths' own format check (the autoname holds it for every row);
		it keeps a hand-edited oddity from steering the delete anywhere but
		the asset's own directory. ``hls_dir`` composes that directory's child
		without creating it — ``asset_dir`` would mkdir — under the same
		validation, so its parent is the asset dir.
		"""
		if not ASSET_NAME_PATTERN.fullmatch(self.name or ""):
			return
		shutil.rmtree(hls_dir(self.name).parent, ignore_errors=True)
		key_path(self.name).unlink(missing_ok=True)
