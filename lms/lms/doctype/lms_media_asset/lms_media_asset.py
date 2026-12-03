# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class LMSMediaAsset(Document):
	"""One protected video: chunked upload -> AES-128 HLS transcode -> serving.

	Deliberately no controller logic. Status, received_bytes and error are
	owned by lms.lms.api_media (upload) and lms.lms.media_transcode (job), so
	every transition goes through those validated paths instead of form saves.
	"""

	pass
