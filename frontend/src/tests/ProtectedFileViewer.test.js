import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// pdf.js is mocked at the worker boundary, exactly like PdfBlock.test.ts: the
// library cannot run under vitest+jsdom (no DOMMatrix, no real Worker), and the
// viewer only ever touches getDocument / PDFWorker / page.render. Pages also
// carry a getTextContent spy so a test can prove no text layer is ever built.
const pdfState = vi.hoisted(() => ({
	getDocumentCalls: [],
	getTextContent: vi.fn(),
	renderCalls: [],
	docDestroy: vi.fn(),
	taskDestroy: vi.fn(),
	renderCancel: vi.fn(),
	pdfWorkers: 0,
	pdfWorkerDestroy: vi.fn(),
}))

const makePage = () => ({
	getViewport: ({ scale = 1 } = {}) => ({
		width: 600 * scale,
		height: 800 * scale,
	}),
	getTextContent: pdfState.getTextContent,
	render: ({ canvasContext, viewport }) => {
		pdfState.renderCalls.push({
			hasContext: !!canvasContext || canvasContext === null,
			width: viewport.width,
		})
		return { promise: Promise.resolve(), cancel: pdfState.renderCancel }
	},
})

const makePdf = () => ({
	numPages: 2,
	destroy: pdfState.docDestroy,
	getPage: vi.fn(async () => makePage()),
})

vi.mock('pdfjs-dist/legacy/build/pdf.mjs', () => ({
	getDocument: vi.fn((params) => {
		pdfState.getDocumentCalls.push(params)
		return {
			promise: Promise.resolve(makePdf()),
			destroy: pdfState.taskDestroy,
		}
	}),
	// The viewer wraps the shared port in its own PDFWorker so no loading task
	// can destroy a port other viewers still listen on.
	PDFWorker: class {
		destroy = pdfState.pdfWorkerDestroy
		constructor() {
			pdfState.pdfWorkers++
		}
	},
	GlobalWorkerOptions: { workerPort: null },
}))

// Worker creation is mocked at its module boundary (Vite's `?worker` transform
// cannot run pdf.js's worker under jsdom).
const terminate = vi.fn()
const createPdfWorker = vi.hoisted(() => vi.fn())
vi.mock('@/utils/pdfWorker', () => ({ createPdfWorker }))

import ProtectedFileViewer from '@/components/ProtectedFileViewer.vue'

// @/utils (imported by the tool-registration test below) pulls in plyr,
// which touches matchMedia at import time; jsdom does not implement it.
window.matchMedia ??= () => ({
	matches: false,
	media: '',
	onchange: null,
	addListener: () => {},
	removeListener: () => {},
	addEventListener: () => {},
	removeEventListener: () => {},
	dispatchEvent: () => false,
})

const userResource = {
	data: { full_name: 'Asha Kamath', email: 'asha@example.com' },
}

// Mirrors setup.ts's global __ (with the {0} format contract) for template
// expressions, the way translation.js provides it app-wide in production.
const translate = (message) =>
	!/{\d+}/.test(message)
		? message
		: {
				format: (...args) =>
					message.replace(/{(\d+)}/g, (match, index) =>
						args[Number(index)] === undefined
							? match
							: String(args[Number(index)])
					),
		  }

// One queued outcome per fetch call; entries without `ok` succeed with `type`.
const fetchMock = vi.hoisted(() => ({ queue: [], calls: [] }))

let blobCount = 0

const mountViewer = (props = {}) =>
	mount(ProtectedFileViewer, {
		props: { asset: 'DA-2026-00001', ...props },
		global: {
			provide: { $user: userResource },
			mocks: { __: translate },
		},
	})

beforeEach(() => {
	// setup.ts stubs the global `__` once; afterEach's unstubAllGlobals wipes
	// it, so re-stub it here — script-context calls (errorTextFor) need the
	// global, not the template mock.
	vi.stubGlobal('__', translate)
	fetchMock.queue = []
	fetchMock.calls = []
	pdfState.getDocumentCalls = []
	pdfState.renderCalls = []
	pdfState.getTextContent.mockClear()
	pdfState.docDestroy.mockClear()
	pdfState.taskDestroy.mockClear()
	pdfState.renderCancel.mockClear()
	pdfState.pdfWorkerDestroy.mockClear()
	pdfState.pdfWorkers = 0
	terminate.mockClear()
	createPdfWorker.mockReset()
	createPdfWorker.mockImplementation(() => ({ terminate }))
	// jsdom has no canvas 2d context and no object-URL factory; the viewer only
	// needs the context slot to exist and opaque unique blob URLs.
	vi.stubGlobal(
		'fetch',
		vi.fn(async (url) => {
			fetchMock.calls.push(String(url))
			const next = fetchMock.queue.shift() ?? {
				ok: true,
				type: 'application/pdf',
			}
			if (!next.ok) return { ok: false, status: next.status }
			return {
				ok: true,
				status: 200,
				blob: () => new Blob(['%PDF-1.7'], { type: next.type }),
			}
		})
	)
	// jsdom's rAF fires on a timer that outlives flushPromises(); running the
	// callback synchronously lets the load finish inside the test instead of
	// leaving pdf.js work pending across teardown.
	vi.stubGlobal('requestAnimationFrame', (cb) => {
		cb(0)
		return 0
	})
	vi.stubGlobal('cancelAnimationFrame', () => {})
	blobCount = 0
	URL.createObjectURL = vi.fn(() => `blob:mock-${++blobCount}`)
	URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
	vi.useRealTimers()
	vi.unstubAllGlobals()
	document.body.innerHTML = ''
})

describe('ProtectedFileViewer', () => {
	it('test_pdf_renders_every_page_to_canvas_without_text_layer', async () => {
		const wrapper = mountViewer({ kind: 'pdf' })
		await flushPromises()
		await flushPromises()

		// The bytes went through the whitelisted endpoint, as a blob fetch on
		// the session cookie, with no download flag anywhere in the URL.
		expect(fetchMock.calls).toHaveLength(1)
		expect(fetchMock.calls[0]).toContain(
			'lms.lms.api_documents.get_protected_document'
		)
		expect(fetchMock.calls[0]).toContain('asset=DA-2026-00001')
		expect(fetchMock.calls[0]).not.toContain('download')

		// One canvas per page, each drawn by page.render.
		const canvases = wrapper.findAll('canvas')
		expect(canvases).toHaveLength(2)
		expect(pdfState.renderCalls).toHaveLength(2)
		// jsdom's 2d context is null; the render call must still have received
		// the page's viewport (jsdom: clientWidth 0, so scale stays 1 -> 600px).
		expect(pdfState.renderCalls[0].width).toBe(600)

		// No text layer: pdf.js's text extraction is never asked for, and no
		// selectable text nodes ride along with the canvas pages.
		expect(pdfState.getTextContent).not.toHaveBeenCalled()
		expect(wrapper.findAll('.textLayer, .text-layer, span, p').length).toBe(
			0
		)

		// The shared worker is passed explicitly to the loading task so this
		// viewer's destroy() cannot strand a sibling viewer's port.
		expect(pdfState.getDocumentCalls[0].data instanceof Uint8Array).toBe(
			true
		)
		expect(pdfState.getDocumentCalls[0].worker).toBeTruthy()
		wrapper.unmount()
	})

	it('test_watermark_renders_identity_aria_hidden_diagonal', async () => {
		vi.useFakeTimers()
		const wrapper = mountViewer({ kind: 'pdf' })
		await flushPromises()
		await flushPromises()

		const watermark = wrapper.get('[data-wm]')
		expect(watermark.attributes('aria-hidden')).toBe('true')
		expect(watermark.classes()).toContain('pointer-events-none')
		expect(watermark.text()).toContain('Asha Kamath')
		expect(watermark.text()).toContain('asha@example.com')
		// Visible but faint, matching the protected video player's overlay.
		expect(Number(watermark.element.style.opacity)).toBeLessThanOrEqual(
			0.081
		)
		expect(Number(watermark.element.style.opacity)).toBeGreaterThan(0.05)
		// Diagonal, so a crop of the page cannot excise it cleanly.
		expect(watermark.element.style.transform).toContain('rotate(')

		// The mark drifts among the anchored positions on a timer and never
		// repeats the anchor it currently occupies.
		for (let tick = 0; tick < 4; tick++) {
			const before = watermark.attributes('data-wm-pos')
			await vi.advanceTimersByTimeAsync(30_000)
			const after = watermark.attributes('data-wm-pos')
			expect(Number(after)).toBeGreaterThanOrEqual(0)
			expect(Number(after)).toBeLessThanOrEqual(4)
			expect(after).not.toBe(before)
		}
		wrapper.unmount()
	})

	it('test_no_download_or_print_affordances', async () => {
		const wrapper = mountViewer({ kind: 'pdf' })
		await flushPromises()
		await flushPromises()

		// Ready state carries no controls at all: no buttons, no links, no
		// download attributes, nothing that opens or saves the original.
		expect(wrapper.findAll('button').length).toBe(0)
		expect(wrapper.findAll('a').length).toBe(0)
		expect(wrapper.find('[download]').exists()).toBe(false)

		// Right-click (save-image-as / save-page-as) is suppressed on the whole
		// viewer, canvases included.
		const event = new Event('contextmenu', { cancelable: true })
		wrapper.get('[data-protected-document]').element.dispatchEvent(event)
		expect(event.defaultPrevented).toBe(true)
		wrapper.unmount()
	})

	it('test_image_renders_img_with_watermark_and_no_drag', async () => {
		fetchMock.queue = [{ ok: true, type: 'image/png' }]
		const wrapper = mountViewer({ kind: 'image' })
		await flushPromises()
		await flushPromises()

		const image = wrapper.get('img')
		expect(image.attributes('src')).toBe('blob:mock-1')
		expect(image.attributes('draggable')).toBe('false')
		expect(wrapper.get('[data-wm]').text()).toContain('Asha Kamath')
		expect(wrapper.findAll('canvas').length).toBe(0)
		expect(pdfState.getDocumentCalls).toHaveLength(0)

		wrapper.unmount()
		expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-1')
	})

	it('test_html_renders_iframe_with_the_fetched_blob', async () => {
		// An html asset serves text/html: the fetched blob flows into an
		// object URL and the iframe renders it — the banner inside those
		// bytes is the server's injected identity, this overlay stays on
		// top, and pdf.js is never touched.
		fetchMock.queue = [{ ok: true, type: 'text/html' }]
		const wrapper = mountViewer({ kind: 'html' })
		await flushPromises()
		await flushPromises()

		const iframe = wrapper.get('iframe')
		expect(iframe.attributes('src')).toBe('blob:mock-1')
		expect(iframe.attributes('title')).toBe('Protected document')
		// The bytes went through the entitlement-gated endpoint, no download
		// flag anywhere in the URL.
		expect(fetchMock.calls).toHaveLength(1)
		expect(fetchMock.calls[0]).toContain(
			'lms.lms.api_documents.get_protected_document'
		)
		expect(fetchMock.calls[0]).not.toContain('download')
		// The identity watermark rides over the iframe too.
		expect(wrapper.get('[data-wm]').text()).toContain('asha@example.com')
		// No pdf.js path, no image path.
		expect(pdfState.getDocumentCalls).toHaveLength(0)
		expect(wrapper.findAll('canvas, img').length).toBe(0)
		// No download/print affordances on this branch either.
		expect(wrapper.findAll('button, a').length).toBe(0)
		expect(wrapper.find('[download]').exists()).toBe(false)

		wrapper.unmount()
		expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-1')
	})

	it('test_office_not_ready_shows_converting_explanation_and_recovers', async () => {
		// An office asset still converting serves nothing (the entitlement gate
		// fails closed until Ready), so the first fetch is refused.
		fetchMock.queue = [
			{ ok: false, status: 403 },
			{ ok: true, type: 'application/pdf' },
		]
		const wrapper = mountViewer({ kind: 'office' })
		await flushPromises()
		await flushPromises()

		const box = wrapper.get('[data-protected-document]')
		expect(box.text()).toContain('still being prepared')
		// The converting state explains itself and offers a retry, not an error.
		expect(wrapper.get('[role="status"]').exists()).toBe(true)

		wrapper.get('[role="status"] button').trigger('click')
		await flushPromises()
		await flushPromises()

		expect(fetchMock.calls).toHaveLength(2)
		// Once the conversion is Ready the same endpoint serves the stamped PDF
		// derivative and the canvas viewer takes over.
		expect(wrapper.findAll('canvas')).toHaveLength(2)
		wrapper.unmount()
	})

	it('test_auth_failure_shows_error_and_retry', async () => {
		fetchMock.queue = [
			{ ok: false, status: 403 },
			{ ok: true, type: 'application/pdf' },
		]
		const wrapper = mountViewer({ kind: 'pdf' })
		await flushPromises()
		await flushPromises()

		const alert = wrapper.get('[role="alert"]')
		expect(alert.text()).toContain('do not have permission')

		wrapper.get('[role="alert"] button').trigger('click')
		await flushPromises()
		await flushPromises()

		expect(fetchMock.calls).toHaveLength(2)
		expect(wrapper.findAll('canvas')).toHaveLength(2)
		wrapper.unmount()
	})

	it('test_unmount_destroys_document_and_releases_worker', async () => {
		const wrapper = mountViewer({ kind: 'pdf' })
		await flushPromises()
		await flushPromises()

		expect(pdfState.docDestroy).not.toHaveBeenCalled()
		wrapper.unmount()
		// Document destroyed, then the module's PDFWorker and the raw port (the
		// last holder released it).
		expect(pdfState.docDestroy).toHaveBeenCalledTimes(1)
		expect(pdfState.pdfWorkerDestroy).toHaveBeenCalledTimes(1)
		expect(terminate).toHaveBeenCalledTimes(1)
	})

	it('test_lessoncontent_renders_protected_document_macro', async () => {
		// doMock (not the hoisted vi.mock) so the viewer's own tests above keep
		// the real component; the stub only replaces it for this render.
		vi.doMock('@/components/ProtectedFileViewer.vue', () => ({
			default: {
				props: ['asset', 'kind'],
				template:
					'<div data-testid="protected-document">{{ asset }}</div>',
			},
		}))
		const { default: LessonContent } = await import(
			'@/components/LessonContent.vue'
		)
		const wrapper = mount(LessonContent, {
			props: {
				content: '{{ ProtectedDocument("DA-2026-00042") }}',
			},
			global: {
				stubs: { Quiz: true },
			},
		})
		const viewer = wrapper.get('[data-testid="protected-document"]')
		expect(viewer.text()).toBe('DA-2026-00042')
		wrapper.unmount()
		vi.doUnmock('@/components/ProtectedFileViewer.vue')
	})

	it('test_editor_registers_protected_document_tool', async () => {
		const { getEditorTools } = await import('@/utils')
		const tools = getEditorTools()
		const Tool = tools.protected_document
		expect(Tool).toBeTruthy()

		// The toolbox entry is what makes the block insertable in the
		// instructor editor; read-only editors only resolve the class.
		const toolbox = Tool.toolbox
		expect(toolbox.title).toBe('Protected document')
		expect(toolbox.icon).not.toBe('')

		// Read-only render without an asset says so instead of fetching.
		const block = new Tool({ data: {}, readOnly: true })
		const node = block.render()
		expect(node.textContent).toContain('not set up yet')
		expect(fetchMock.calls).toHaveLength(0)
	})
})
