/** "2026-12-30" as 30/12/2026, without passing through a time zone. */
export function formatDate(value: string | null | undefined): string {
	const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value || '')
	return match ? `${match[3]}/${match[2]}/${match[1]}` : '–'
}

/** Seconds as "2 h 5 min". */
export function formatSpan(seconds: number): string {
	const minutes = Math.round((seconds || 0) / 60)
	const hours = Math.floor(minutes / 60)
	return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`
}
