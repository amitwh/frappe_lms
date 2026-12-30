/** Quiz attempts finished with no connection, sent when there is one again. The
 * server grades them then, and records each attempt once by its `client_ref`. */
import { call } from 'frappe-ui'
import { isOffline } from '@/offline/progressQueue'

export type QueuedQuiz = { quiz: string; results: string; client_ref: string }

/** Only a quiz that needs nothing from the server while it is being taken. */
export const offlineEligible = (
	quiz: Record<string, unknown> | null | undefined,
): boolean =>
	Boolean(
		quiz &&
		!Number(quiz.duration) &&
		!quiz.enable_proctoring &&
		!quiz.enable_scheduling &&
		!quiz.show_answers &&
		!quiz.max_attempts,
	)

const storageKey = (user: string) => `lms-offline-quizzes:${user}`

export function queuedQuizzes(user: string): QueuedQuiz[] {
	try {
		const list = JSON.parse(localStorage.getItem(storageKey(user)) || '[]')
		return Array.isArray(list) ? list : []
	} catch {
		return []
	}
}

const write = (user: string, list: QueuedQuiz[]) =>
	localStorage.setItem(storageKey(user), JSON.stringify(list))

export function queueQuiz(user: string, quiz: string, results: string): void {
	const client_ref =
		globalThis.crypto?.randomUUID?.() ??
		`${Date.now()}-${Math.random().toString(36).slice(2, 12)}`
	write(user, [...queuedQuizzes(user), { quiz, results, client_ref }])
}

let flushing = false

/** Answers the server will never accept. Anything else (a signed-out session, a
 * server fault, two sends at once) is worth asking again. */
const FINAL_REFUSALS = [
	'ValidationError',
	'DoesNotExistError',
	'MaximumAttemptsExceededError',
]

/** Returns how many attempts the server accepted. `onRefused` hears of each one
 * it will never take, so the learner is told rather than losing it in silence. */
export async function flushQuizzes(
	user: string,
	onRefused: (quiz: string) => void = () => {},
): Promise<number> {
	if (flushing) return 0
	flushing = true
	let sent = 0
	try {
		for (const item of queuedQuizzes(user)) {
			try {
				await call('lms.lms.doctype.lms_quiz.lms_quiz.submit_quiz', item)
				sent += 1
			} catch (error) {
				if (isOffline(error)) break
				console.error(error)
				const { exc_type } = error as { exc_type?: string }
				if (!FINAL_REFUSALS.includes(exc_type ?? '')) continue
				onRefused(item.quiz)
			}
			write(
				user,
				queuedQuizzes(user).filter(
					(left) => left.client_ref !== item.client_ref,
				),
			)
		}
	} finally {
		flushing = false
	}
	return sent
}
