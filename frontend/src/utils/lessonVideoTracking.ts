// Shared watch-progress tracker for the lesson's protected video players.
//
// The players report (asset, playhead, duration) as they play; Lesson.vue
// seeds the tracker's map from the lesson's stored watch rows and reads it
// back when assembling the tracking payload. Entries are keyed by the Media
// Asset name — never by the ephemeral blob: URL a <video> element carries —
// so a row survives reloads and resumes at the pause point.

export interface LessonVideoTrackingRow {
	/** Stored source: an asset name (MA-YYYY-NNNNN) for protected videos. */
	source: string
	watch_time?: number
	last_position?: number
}

export interface LessonVideoTracking {
	/** Player-side report: the playhead position and the video duration. */
	report(asset: string, position: number, seconds: number): void
	/** The pause point to resume at; 0 when nothing is known. */
	resumeFor(asset: string): number
	/** The furthest watched seconds; 0 when nothing is known. */
	watchedFor(asset: string): number
}

export const LESSON_VIDEO_TRACKING = 'lessonVideoTracking'

const ASSET_SOURCE_PATTERN = /^MA-\d{4}-\d{5}$/

export const isAssetSource = (source: string): boolean =>
	ASSET_SOURCE_PATTERN.test(source)

export function createLessonVideoTracking(
	rows: LessonVideoTrackingRow[] = [],
	onReport?: (report: {
		asset: string
		position: number
		seconds: number
	}) => void
): LessonVideoTracking {
	const entries = new Map<string, { watched: number; position: number }>()
	rows.forEach((row) => {
		if (!isAssetSource(row.source)) return
		entries.set(row.source, {
			watched: Number(row.watch_time) || 0,
			position: Number(row.last_position) || 0,
		})
	})
	return {
		report(asset, position, seconds) {
			if (!asset || !Number.isFinite(position) || position < 0) return
			const cap = Number.isFinite(seconds) && seconds > 0 ? seconds : Infinity
			const entry = entries.get(asset) ?? { watched: 0, position: 0 }
			// The pause point is last-write-wins; the watched total only ever
			// moves forward, capped by the reported duration.
			entry.position = position
			entry.watched = Math.max(entry.watched, Math.min(position, cap))
			entries.set(asset, entry)
			onReport?.({ asset, position, seconds })
		},
		resumeFor: (asset) => entries.get(asset)?.position ?? 0,
		watchedFor: (asset) => entries.get(asset)?.watched ?? 0,
	}
}
