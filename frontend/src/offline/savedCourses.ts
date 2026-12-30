/** Saving a course on this device, and remembering which ones are saved. */
import { call } from 'frappe-ui'

const storageKey = (user: string) => `lms-offline-courses:${user}`

export function savedCourses(user: string): Record<string, number> {
	try {
		return JSON.parse(localStorage.getItem(storageKey(user)) || '{}')
	} catch {
		return {}
	}
}

const remember = (user: string, courses: Record<string, number>) =>
	localStorage.setItem(storageKey(user), JSON.stringify(courses))

/** The quizzes a lesson places, in its text or inside its videos. */
export function lessonQuizzes(content: string | null | undefined): string[] {
	try {
		const blocks: { type: string; data?: any }[] =
			JSON.parse(content || '{}').blocks ?? []
		return blocks
			.flatMap((block) => {
				if (block.type === 'quiz') return [block.data?.quiz]
				return (block.data?.quizzes ?? []).map((row: any) => row?.quiz)
			})
			.filter(Boolean)
	} catch {
		return []
	}
}

/** The lesson files a lesson's content points at. Protected video and documents
 * are reached through their own endpoints and are not among them. */
export function lessonFiles(content: string | null | undefined): string[] {
	const found = (content || '').match(
		/(?:\/api\/method\/lms\.lms\.doctype\.course_lesson\.course_lesson\.serve_resource\?file_url=|(?<![\w/.])\/files\/)[^"'\\<>]+/g,
	)
	return [...new Set(found ?? [])]
}

type Outline = { lessons?: { number: string }[] }[]

async function fetchAll(
	urls: string[],
	init: RequestInit,
	step: () => void,
): Promise<number> {
	let failed = 0
	const queue = [...urls]
	const worker = async () => {
		for (let url = queue.shift(); url; url = queue.shift()) {
			const response = await fetch(url, init)
			if (response.ok) await response.arrayBuffer()
			else failed += 1
			step()
		}
	}
	await Promise.all(Array.from({ length: 4 }, worker))
	return failed
}

/**
 * Ask for everything the course's screens ask for, so the worker has a copy of
 * each answer. Returns how many files could not be fetched.
 */
export async function saveCourse(
	course: string,
	user: string,
	progress: (done: number, total: number) => void,
): Promise<{ lessons: number; failed: number }> {
	if (!navigator.serviceWorker.controller)
		throw new Error(__('Reload the page once, then save the course.'))

	await call('lms.lms.utils.get_course_details', { course })
	await call('lms.lms.api.get_user_info')
	// What the app reads before it can draw a lesson; the timer that completes a
	// reading lesson waits for the settings.
	await call('lms.lms.api.get_lms_settings')
	await call('lms.lms.api.get_sidebar_settings')
	await call('lms.lms.api.get_branding')
	await call('lms.lms.utils.get_programs')
	await call('lms.lms.api.get_certification_details', { course })
	await call('lms.lms.utils.get_course_outline', { course, progress: false })
	const outline: Outline = await call('lms.lms.utils.get_course_outline', {
		course,
		progress: true,
	})
	const numbers = outline.flatMap((chapter) =>
		(chapter.lessons ?? []).map((lesson) => lesson.number),
	)

	const files = new Set<string>()
	const quizzes = new Set<string>()
	let done = 0
	let total = numbers.length
	const step = () => progress(++done, total)
	for (const number of numbers) {
		const [chapter, lesson] = number.split('-')
		const data = await call('lms.lms.utils.get_lesson', {
			course,
			chapter,
			lesson,
		})
		lessonFiles(data?.content).forEach((file) => files.add(file))
		lessonQuizzes(data?.content).forEach((quiz) => quizzes.add(quiz))
		step()
	}
	// A quiz the server refuses now (not open yet) is simply not saved.
	for (const quiz of quizzes)
		await call('lms.lms.utils.get_quiz_with_questions', { quiz }).catch(
			() => null,
		)

	const assets: string[] = await call('lms.lms.offline.get_offline_assets')
	total += assets.length + files.size
	await fetchAll(assets, { credentials: 'include' }, step)
	const failed = await fetchAll(
		[...files],
		{ credentials: 'include', headers: { 'X-LMS-Save-Offline': '1' } },
		step,
	)
	// The page itself, for opening the app with no connection.
	await fetch(window.location.pathname, { headers: { Accept: 'text/html' } })

	remember(user, { ...savedCourses(user), [course]: Date.now() })
	return { lessons: numbers.length, failed }
}

export async function forgetCourses(user: string): Promise<void> {
	remember(user, {})
	for (const name of await caches.keys())
		if (/^lms-offline-v\d+-(data|media|shell)$/.test(name))
			await caches.delete(name)
}
