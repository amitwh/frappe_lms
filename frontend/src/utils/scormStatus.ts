/** Whether what a package has reported so far finishes the lesson. SCORM 1.2 says
 * it in one value; 2004 splits it into completion and success, and a package that
 * finished but failed has not finished the lesson. */
export const STATUS_KEYS = [
	'cmi.core.lesson_status',
	'cmi.completion_status',
	'cmi.success_status',
]

export function isScormComplete(reported: Record<string, string>): boolean {
	const success = reported['cmi.success_status']
	if (success === 'failed') return false
	return (
		success === 'passed' ||
		reported['cmi.completion_status'] === 'completed' ||
		['passed', 'completed'].includes(reported['cmi.core.lesson_status'])
	)
}
