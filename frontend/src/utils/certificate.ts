import { namespacedUrl } from '@/apiNamespace'

/** A certificate's PDF, rendered with the certificate's own template. */
export const certificateUrl = (certificate: string): string =>
	`/certificate?certificate_id=${encodeURIComponent(certificate)}`

/**
 * The certificate as a PDF. It is opened in a new tab, so it is a plain URL and not a request:
 * the namespace, which otherwise rides on fetch and XHR, has to be put on it here.
 */
export const certificatePdfUrl = ({
	name,
	template,
}: {
	name: string
	template: string
}): string =>
	namespacedUrl('/api/method/frappe.utils.print_format.download_pdf') +
	`?doctype=LMS+Certificate&name=${name}&format=${encodeURIComponent(
		template,
	)}&no_letterhead=1`
