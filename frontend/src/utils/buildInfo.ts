/** The build this screen is running, and how it reads. */
export interface BuildInfo {
	version: string
	commit?: string | null
	built_at?: string | null
}

declare const __BUILD_INFO__: BuildInfo | undefined

export const running: BuildInfo =
	typeof __BUILD_INFO__ !== 'undefined'
		? __BUILD_INFO__!
		: { version: 'dev', commit: null, built_at: null }

const IST = new Intl.DateTimeFormat('en-GB', {
	timeZone: 'Asia/Kolkata',
	day: '2-digit',
	month: '2-digit',
	year: 'numeric',
	hour: '2-digit',
	minute: '2-digit',
	hour12: false,
})

/** "16.9.0 · b0ebe4e · 30/12/2026, 23:40" */
export function buildLabel(info: BuildInfo): string {
	const at = info.built_at ? new Date(info.built_at) : null
	return [
		info.version,
		info.commit?.slice(0, 12),
		at && !Number.isNaN(at.getTime()) ? IST.format(at) : null,
	]
		.filter(Boolean)
		.join(' · ')
}

/** Another build is being served than the one this screen loaded. */
export const isStale = (mine: BuildInfo, served: BuildInfo | null): boolean =>
	Boolean(
		served?.built_at && mine.built_at && served.built_at !== mine.built_at,
	)
