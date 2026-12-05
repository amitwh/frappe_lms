import { serverTime } from '@/utils/dayjs'

/** The lesson row as the outline carries it. */
type LockableLesson = {
	lock_reason?: 'complete_first' | 'releases_at' | null
	blocked_by?: string | null
	release_at?: string | null
}

/**
 * Why a lesson is locked: the moment it opens, or the lesson to finish first.
 *
 * The server sends the reason with the outline (lock_reason, blocked_by,
 * release_at), so every place that shows a lock — the lesson page's sidebar
 * and the course page's chapter list — reads the same fields and says the
 * same thing.
 */
export function lessonLockLabel(lesson?: LockableLesson | null): string {
	if (lesson?.lock_reason === 'releases_at') {
		return __('Opens on {0}').format(releaseDate(lesson.release_at))
	}
	if (lesson?.lock_reason === 'complete_first' && lesson?.blocked_by) {
		return __('Finish {0} first').format(lesson.blocked_by)
	}
	return __('Complete the previous lessons to unlock this one')
}

// The release time is a naive server datetime in the site's timezone (IST on
// this estate), so it is read the way the app reads every other server time.
function releaseDate(value?: string | null): string {
	if (!value) return ''
	return serverTime(value).format('DD/MM/YYYY')
}
