// @vitest-environment node
// The worker runs on the browser's own Request and Response, which jsdom only half
// replaces; Node has them whole.
/**
 * The offline worker's rules, run against the worker file itself with the
 * browser's cache and network stood in for.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { lessonFiles, lessonQuizzes } from '@/offline/savedCourses'
import {
	flushQuizzes,
	offlineEligible,
	queueQuiz,
	queuedQuizzes,
} from '@/offline/quizQueue'
import {
	queueCompletion,
	queued,
	flushCompletions,
} from '@/offline/progressQueue'

const { call } = vi.hoisted(() => ({ call: vi.fn() }))
vi.mock('frappe-ui', () => ({ call }))

const SOURCE = readFileSync(
	join(__dirname, '../../../lms/offline/sw.js'),
	'utf8',
)
const ORIGIN = 'https://lms.test'

class MemoryCache {
	entries = new Map<string, Response>()
	key = (request: Request | string) =>
		typeof request === 'string' ? request : request.url
	async match(request: Request | string) {
		return this.entries.get(this.key(request))?.clone()
	}
	async put(request: Request | string, response: Response) {
		this.entries.set(this.key(request), response)
	}
	async delete(request: Request | string) {
		return this.entries.delete(this.key(request))
	}
}

function startWorker() {
	const stores = new Map<string, MemoryCache>()
	const caches = {
		open: async (name: string) => {
			if (!stores.has(name)) stores.set(name, new MemoryCache())
			return stores.get(name)!
		},
		keys: async () => [...stores.keys()],
		delete: async (name: string) => stores.delete(name),
	}
	const listeners: Record<string, (event: any) => void> = {}
	const self = {
		location: { origin: ORIGIN },
		addEventListener: (type: string, run: (event: any) => void) =>
			(listeners[type] = run),
		skipWaiting: () => {},
		clients: { claim: async () => {} },
	}
	const network = vi.fn()
	new Function('self', 'caches', 'fetch', 'LMS_PATH', SOURCE)(
		self,
		caches,
		network,
		'/lms',
	)

	/** The worker's answer, or null when it leaves the request alone. */
	const ask = (path: string, init?: RequestInit, mode?: string) => {
		const request = new Request(ORIGIN + path, init)
		if (mode) Object.defineProperty(request, 'mode', { value: mode })
		let answer: Promise<Response> | null = null
		listeners.fetch({
			request,
			respondWith: (value: Promise<Response>) => (answer = value),
		})
		return answer as Promise<Response> | null
	}
	const say = async (data: unknown) => {
		let done: Promise<unknown> = Promise.resolve()
		listeners.message({ data, waitUntil: (p: Promise<unknown>) => (done = p) })
		await done
	}
	return { ask, say, network, stores }
}

const LESSON = '/api/method/lms.lms.utils.get_lesson'
const post = (body: object) => ({ method: 'POST', body: JSON.stringify(body) })
const ok = (body: string) => new Response(body, { status: 200 })
const offline = () => Promise.reject(new TypeError('offline'))

let worker: ReturnType<typeof startWorker>
beforeEach(() => {
	worker = startWorker()
})

describe('lesson reads', () => {
	it('prefers the network and falls back to the last answer without it', async () => {
		worker.network.mockResolvedValueOnce(ok('first'))
		await worker.ask(LESSON, post({ course: 'c', chapter: 1, lesson: 2 }))
		worker.network.mockResolvedValueOnce(ok('second'))
		const live = await worker.ask(
			LESSON,
			post({ course: 'c', chapter: 1, lesson: 2 }),
		)
		expect(await live!.text()).toBe('second')

		worker.network.mockImplementation(offline)
		// The same question written another way finds the same copy.
		const saved = await worker.ask(
			LESSON,
			post({ lesson: '2', chapter: '1', course: 'c', student_view: null }),
		)
		expect(await saved!.text()).toBe('second')
		await expect(
			worker.ask(LESSON, post({ course: 'c', chapter: 1, lesson: 3 })),
		).rejects.toThrow('offline')
	})

	it('drops the copy once the server refuses', async () => {
		const body = post({ course: 'c' })
		worker.network.mockResolvedValueOnce(ok('mine'))
		await worker.ask(LESSON, body)
		worker.network.mockResolvedValueOnce(new Response('', { status: 403 }))
		await worker.ask(LESSON, body)
		worker.network.mockImplementation(offline)
		await expect(worker.ask(LESSON, body)).rejects.toThrow()
	})

	it('leaves writes and unlisted calls alone', () => {
		for (const path of [
			'/api/method/lms.lms.doctype.course_lesson.course_lesson.save_progress',
			'/api/method/lms.lms.api_media.get_media_playlist',
			'/api/method/frappe.client.get_list',
		])
			expect(worker.ask(path, post({}))).toBeNull()
	})

	it('reads a namespaced framework call as the same method', async () => {
		worker.network.mockResolvedValueOnce(ok('words'))
		await worker.ask('/api/method/ci.translate.get_boot_translations?lang=en')
		worker.network.mockImplementation(offline)
		const saved = await worker.ask(
			'/api/method/ci.translate.get_boot_translations?lang=en',
		)
		expect(await saved!.text()).toBe('words')
	})
})

describe('whose copies they are', () => {
	const saveOne = async () => {
		worker.network.mockResolvedValueOnce(ok('mine'))
		await worker.ask(LESSON, post({ course: 'c' }))
	}
	const stillSaved = async () => {
		worker.network.mockImplementation(offline)
		return worker.ask(LESSON, post({ course: 'c' }))!.then(
			() => true,
			() => false,
		)
	}

	it('clears them when the user changes, not when the same one returns', async () => {
		await worker.say({ type: 'owner', user: 'a@x.com' })
		await saveOne()
		await worker.say({ type: 'owner', user: 'a@x.com' })
		expect(await stillSaved()).toBe(true)
		await worker.say({ type: 'owner', user: 'b@x.com' })
		expect(await stillSaved()).toBe(false)
	})

	it.each(['/api/method/logout', '/api/method/login', '/?cmd=web_logout'])(
		'clears them on %s',
		async (path) => {
			await saveOne()
			worker.network.mockResolvedValueOnce(ok(''))
			await worker.ask(path)
			expect(await stillSaved()).toBe(false)
		},
	)
})

const RESOURCE =
	'/api/method/lms.lms.doctype.course_lesson.course_lesson.serve_resource?file_url=/private/files/a.m4a'

describe('lesson files', () => {
	it('stores a file only when the course is saved, and serves the asked part', async () => {
		worker.network.mockResolvedValueOnce(ok('0123456789'))
		await worker.ask(RESOURCE)
		worker.network.mockImplementation(offline)
		await expect(worker.ask(RESOURCE)).rejects.toThrow()

		worker.network.mockResolvedValueOnce(ok('0123456789'))
		await worker.ask(RESOURCE, { headers: { 'x-lms-save-offline': '1' } })
		worker.network.mockImplementation(offline)
		const part = await worker.ask(RESOURCE, { headers: { range: 'bytes=2-4' } })
		expect(part!.status).toBe(206)
		expect(part!.headers.get('Content-Range')).toBe('bytes 2-4/10')
		expect(await part!.text()).toBe('234')
	})

	it('never touches protected video or documents', () => {
		for (const method of [
			'get_media_segment',
			'get_media_key',
			'get_document_page',
		])
			expect(
				worker.ask(`/api/method/lms.lms.api_media.${method}?asset=1`),
			).toBeNull()
	})

	it('finds the files a lesson names', () => {
		const content = `{"a":"${RESOURCE}","b":"/files/x.png","c":"https://cdn/files/y.png","d":"MA-1"}`
		expect(lessonFiles(content)).toEqual([RESOURCE, '/files/x.png'])
	})
})

describe('opening the app', () => {
	it('gives the last app page when a page cannot be fetched', async () => {
		worker.network.mockResolvedValueOnce(ok('<app>'))
		await worker.ask('/lms/courses', undefined, 'navigate')
		worker.network.mockImplementation(offline)
		const page = await worker.ask(
			'/lms/courses/c/learn/1-1',
			undefined,
			'navigate',
		)
		expect(await page!.text()).toBe('<app>')
		expect(worker.ask('/app/user', undefined, 'navigate')).toBeNull()
	})
})

describe('lessons finished offline', () => {
	it('keeps them while offline, sends each once, and drops refusals', async () => {
		localStorage.clear()
		queueCompletion('u', { lesson: 'l1', course: 'c' })
		queueCompletion('u', { lesson: 'l1', course: 'c' })
		queueCompletion('u', { lesson: 'l2', course: 'c' })
		expect(queued('u')).toHaveLength(2)

		call.mockRejectedValue(new TypeError('Failed to fetch'))
		expect(await flushCompletions('u')).toBe(0)
		expect(queued('u')).toHaveLength(2)

		vi.spyOn(console, 'error').mockImplementation(() => {})
		call.mockReset()
		call.mockResolvedValueOnce(10)
		call.mockRejectedValueOnce(
			Object.assign(new Error('locked'), { exc_type: 'PermissionError' }),
		)
		expect(await flushCompletions('u')).toBe(1)
		expect(queued('u')).toEqual([])
	})
})

describe('quizzes answered offline', () => {
	it('takes only quizzes that need nothing from the server', () => {
		expect(offlineEligible({ duration: '0', show_answers: 0 })).toBe(true)
		for (const flag of [
			'duration',
			'enable_proctoring',
			'enable_scheduling',
			'show_answers',
			'max_attempts',
		])
			expect(offlineEligible({ [flag]: 1 }), flag).toBe(false)
		expect(offlineEligible(null)).toBe(false)
	})

	it('keeps each attempt with its own id and sends it once', async () => {
		localStorage.clear()
		queueQuiz('u', 'q', '[1]')
		queueQuiz('u', 'q', '[2]')
		const [first, second] = queuedQuizzes('u')
		expect(first.client_ref).not.toBe(second.client_ref)

		call.mockReset()
		call.mockRejectedValue(new TypeError('Failed to fetch'))
		expect(await flushQuizzes('u')).toBe(0)
		expect(queuedQuizzes('u')).toHaveLength(2)

		call.mockReset()
		call.mockResolvedValue({})
		expect(await flushQuizzes('u')).toBe(2)
		expect(call.mock.calls[0][1]).toEqual(first)
		expect(queuedQuizzes('u')).toEqual([])
	})

	it('keeps an attempt the server may yet accept, and reports one it will not', async () => {
		localStorage.clear()
		queueQuiz('u', 'signed-out', '[]')
		queueQuiz('u', 'gone', '[]')
		call.mockReset()
		call.mockRejectedValueOnce({ exc_type: 'PermissionError' })
		call.mockRejectedValueOnce({ exc_type: 'DoesNotExistError' })
		const log = vi.spyOn(console, 'error').mockImplementation(() => {})
		const refused = vi.fn()
		expect(await flushQuizzes('u', refused)).toBe(0)
		expect(refused.mock.calls).toEqual([['gone']])
		expect(queuedQuizzes('u').map((item) => item.quiz)).toEqual(['signed-out'])
		log.mockRestore()
	})

	it('finds the quizzes a lesson places', () => {
		const content = JSON.stringify({
			blocks: [
				{ type: 'quiz', data: { quiz: 'a' } },
				{ type: 'protected_video', data: { quizzes: [{ quiz: 'b' }] } },
				{ type: 'markdown', data: {} },
			],
		})
		expect(lessonQuizzes(content)).toEqual(['a', 'b'])
		expect(lessonQuizzes('not json')).toEqual([])
	})
})
