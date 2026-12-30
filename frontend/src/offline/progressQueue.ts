/** Lessons finished with no connection, sent when there is one again. The server
 * records a lesson once however often it is told, so sending twice is safe. */
import { call } from 'frappe-ui'

export type Completion = { lesson: string; course: string }

const storageKey = (user: string) => `lms-offline-progress:${user}`

export function queued(user: string): Completion[] {
	try {
		const list = JSON.parse(localStorage.getItem(storageKey(user)) || '[]')
		return Array.isArray(list) ? list : []
	} catch {
		return []
	}
}

const write = (user: string, list: Completion[]) =>
	localStorage.setItem(storageKey(user), JSON.stringify(list))

export function queueCompletion(user: string, completion: Completion): void {
	const list = queued(user)
	if (!list.some((item) => item.lesson === completion.lesson))
		write(user, [...list, completion])
}

/** A request that never reached the server carries no answer from it. */
export const isOffline = (error: unknown): boolean =>
	navigator.onLine === false ||
	(error instanceof TypeError && !('exc_type' in (error as object)))

let flushing = false

/** Returns how many completions the server accepted. */
export async function flushCompletions(user: string): Promise<number> {
	if (flushing) return 0
	flushing = true
	let sent = 0
	try {
		for (const item of queued(user)) {
			try {
				await call(
					'lms.lms.doctype.course_lesson.course_lesson.save_progress',
					item,
				)
				sent += 1
			} catch (error) {
				// Still no connection: keep this one and the rest for next time.
				if (isOffline(error)) break
				// The server refused it; asking again would get the same answer.
				console.error(error)
			}
			write(
				user,
				queued(user).filter((left) => left.lesson !== item.lesson),
			)
		}
	} finally {
		flushing = false
	}
	return sent
}
