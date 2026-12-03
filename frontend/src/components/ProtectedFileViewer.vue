<template>
	<div
		v-if="asset"
		data-protected-document
		class="relative select-none overflow-hidden rounded-7 bg-surface-gray-2"
		@contextmenu.prevent
	>
		<!-- The scroll region is a child of the watermarked container, not the
		     container itself, so the identity mark stays over whichever page is
		     in view instead of scrolling away with page one. -->
		<div v-if="status === 'ready' && imageSrc" class="p-3">
			<img
				:src="imageSrc"
				:alt="__('Protected document')"
				draggable="false"
				class="mx-auto block h-auto max-w-full"
			/>
		</div>
		<!-- An html asset renders in a sandbox-less blob iframe: the bytes it
		     loads are the member's banner-injected copy (same entitlement-gated
		     fetch), and the injected banner carries the identity inside the
		     document itself. No download/print controls exist here either. -->
		<div v-else-if="status === 'ready' && htmlSrc" class="p-3">
			<iframe
				:src="htmlSrc"
				:title="__('Protected document')"
				class="doc-html-frame mx-auto block h-[80vh] w-full max-w-full border-0"
			></iframe>
		</div>
		<div
			v-else-if="status === 'ready'"
			ref="scrollEl"
			class="doc-scroll"
			@scroll.passive="scheduleUpdate"
		>
			<div
				v-for="(meta, i) in pageMeta"
				:key="i"
				:ref="(el) => setPageEl(el, i)"
				class="doc-page"
				:style="{
					width: Math.floor(meta.width * scale) + 'px',
					height: Math.floor(meta.height * scale) + 'px',
				}"
			>
				<canvas :ref="(el) => setCanvasEl(el, i)"></canvas>
			</div>
		</div>
		<div
			v-else-if="status === 'loading'"
			role="status"
			class="p-10 text-center text-p-sm text-ink-gray-6"
		>
			{{ __('Loading document…') }}
		</div>
		<div
			v-else-if="status === 'converting'"
			role="status"
			class="flex flex-col items-center gap-3 p-10 text-center"
		>
			<span class="lucide-clock size-5 text-ink-gray-6" aria-hidden="true" />
			<span class="max-w-sm text-p-sm text-ink-gray-8">
				{{
					__(
						'This document is still being prepared. It opens here as soon as its PDF version is ready, usually within a few minutes.'
					)
				}}
			</span>
			<Button :label="__('Check again')" @click="retry" />
		</div>
		<div
			v-else
			role="alert"
			class="flex flex-col items-center gap-3 p-10 text-center"
		>
			<span
				class="lucide-circle-alert size-5 text-ink-gray-6"
				aria-hidden="true"
			/>
			<span class="max-w-sm text-p-sm text-ink-gray-8">{{ errorText }}</span>
			<Button :label="__('Try again')" @click="retry" />
		</div>

		<!-- Forensic watermark: the learner's own identity, faint, untouchable
		     and drifting diagonally, so a screenshot or screen recording of the
		     viewer always carries it. Same overlay contract as the protected
		     video player's. -->
		<div
			v-if="watermarkText"
			data-wm
			:data-wm-pos="watermarkPos"
			aria-hidden="true"
			class="pointer-events-none absolute z-10 select-none whitespace-nowrap text-sm font-medium text-ink-gray-9"
			:style="[
				WATERMARK_POSITIONS[watermarkPos],
				{ opacity: WATERMARK_OPACITY },
			]"
		>
			{{ watermarkText }}
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Button } from 'frappe-ui'
import { createPdfWorker } from '@/utils/pdfWorker'

type ViewerStatus = 'loading' | 'ready' | 'error' | 'converting'

const props = defineProps<{
	/** Document Asset name (DA-YYYY-NNNNN) to open through the entitlement gate. */
	asset: string
	/**
	 * The asset's kind as authored on the block. The served bytes decide how it
	 * renders (images inline, html in an iframe, everything else on the pdf.js
	 * canvas); `office` is the one kind whose not-yet-Ready failure is
	 * expected, so it gets the conversion-pending explanation instead of an
	 * error.
	 */
	kind?: 'pdf' | 'image' | 'office' | 'html'
}>()

const status = ref<ViewerStatus>('loading')
const errorText = ref('')
const imageSrc = ref('')
const htmlSrc = ref('')
const pageMeta = ref<{ width: number; height: number }[]>([])
const scale = ref(1)
const scrollEl = ref<HTMLElement | null>(null)

// --- protected fetch ---------------------------------------------------

const DOCUMENT_ENDPOINT =
	'/api/method/lms.lms.api_documents.get_protected_document'

// Not frappe-ui's `call`: that posts and parses JSON, while this endpoint is a
// GET returning the member's watermarked bytes, on the same session cookie.
// The thrown error carries the HTTP status so the caller can tell a refused
// entitlement (401/403) from any other failure.
const fetchProtectedDocument = async (asset: string): Promise<Blob> => {
	const url = new URL(DOCUMENT_ENDPOINT, window.location.origin)
	url.searchParams.set('asset', asset)
	const response = await fetch(url)
	if (!response.ok) {
		const error: Error & { status?: number } = new Error(
			`get_protected_document failed with ${response.status}`
		)
		error.status = response.status
		throw error
	}
	return response.blob()
}

const isAuthFailure = (error: unknown): boolean =>
	!!error &&
	typeof error === 'object' &&
	((error as { status?: unknown }).status === 401 ||
		(error as { status?: unknown }).status === 403)

// An error with a numeric status is the endpoint refusing the request, as
// opposed to a pdf.js render failure thrown later in the same load.
const isEndpointFailure = (error: unknown): boolean =>
	!!error &&
	typeof error === 'object' &&
	typeof (error as { status?: unknown }).status === 'number'

const errorTextFor = (error: unknown): string => {
	if (isAuthFailure(error)) {
		return __(
			'You do not have permission to open this document. Reload the page and try again.'
		)
	}
	return __('This document could not be loaded. Try again in a moment.')
}

/* --- Watermark ------------------------------------------------------- */

const WATERMARK_OPACITY = 0.08
const WATERMARK_INTERVAL_MS = 30_000
// The player's five anchored spots, each tilted: a diagonal mark cannot be
// cropped out of a page screenshot the way a horizontal one can.
const WATERMARK_POSITIONS = [
	{ top: '6%', insetInlineStart: '4%', transform: 'rotate(-25deg)' },
	{ top: '6%', insetInlineEnd: '4%', transform: 'rotate(-25deg)' },
	{
		top: '50%',
		left: '50%',
		transform: 'translate(-50%, -50%) rotate(-25deg)',
	},
	{ bottom: '14%', insetInlineStart: '4%', transform: 'rotate(-25deg)' },
	{ bottom: '14%', insetInlineEnd: '4%', transform: 'rotate(-25deg)' },
] as const

// A seeded generator (mulberry32) drives the drift so the sequence is stable
// within a session but seeded per page load — a viewer cannot predict where
// the mark sits next, and never sees it linger on one anchor.
const seed = (Date.now() ^ Math.floor(Math.random() * 0xffffffff)) >>> 0
const nextRandom = (() => {
	let state = seed
	return () => {
		state = (state + 0x6d2b79f5) | 0
		let mixed = Math.imul(state ^ (state >>> 15), 1 | state)
		mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed
		return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296
	}
})()

const watermarkPos = ref(0)
const nextWatermarkPos = (): number => {
	const next = Math.floor(nextRandom() * WATERMARK_POSITIONS.length)
	// Never dwell: if the roll lands on the current anchor, step forward.
	return next === watermarkPos.value
		? (next + 1) % WATERMARK_POSITIONS.length
		: next
}
let watermarkTimer: ReturnType<typeof setInterval> | null = null

// main.js provides $user app-wide and mountBlock provides it inside EditorJS
// blocks; both hold the resource with full_name/email. Anonymous viewers get
// an honest "Guest" mark (and the entitlement gate serves them nothing).
const userResource = inject<{
	data: { full_name?: string; email?: string } | null
} | null>('$user', null)
const watermarkText = computed(() => {
	const data = userResource?.data
	if (data?.full_name || data?.email) {
		return [data.full_name, data.email].filter(Boolean).join(' · ')
	}
	return __('Guest')
})

/* --- pdf.js rendering -------------------------------------------------- */

// iOS Safari blanks a canvas past its area/memory limit: pdf.js's own failure
// mode on large or high-DPI pages. Cap the backing store to pdf.js's default.
const MAX_CANVAS_PIXELS = 16_777_216
const MIN_SCALE = 0.25
const MAX_SCALE = 3

// Heavy pdf.js objects are kept out of Vue reactivity on purpose.
let pdfjsLib: any = null
let pdfDoc: any = null
let task: any = null // in-flight PDFDocumentLoadingTask
let pageEls: (HTMLElement | null)[] = []
let canvasEls: (HTMLCanvasElement | null)[] = []
let renderTasks: any[] = [] // active RenderTask per page index
let rendered: boolean[] = [] // bool per page index
let rafId: number | null = null
let objectUrl: string | null = null
// Set at unmount: an in-flight load must abort instead of mounting a fresh
// document into the dead component.
let disposed = false
let busy = false
// Per-instance claim on the module's shared worker; taken synchronously in
// setup so an unmount racing the dynamic import still balances it.
let heldWorker = false

const setPageEl = (el: Element | null, i: number): void => {
	pageEls[i] = el instanceof HTMLElement ? el : null
}
const setCanvasEl = (el: Element | null, i: number): void => {
	canvasEls[i] = el instanceof HTMLCanvasElement ? el : null
}

const showImage = (blob: Blob): void => {
	if (objectUrl) URL.revokeObjectURL(objectUrl)
	objectUrl = URL.createObjectURL(blob)
	imageSrc.value = objectUrl
	status.value = 'ready'
}

const showHtml = (blob: Blob): void => {
	// Same object-URL lifecycle as the image branch: one URL at a time,
	// revoked on replace/reset/unmount so nothing outlives the viewer.
	if (objectUrl) URL.revokeObjectURL(objectUrl)
	objectUrl = URL.createObjectURL(blob)
	htmlSrc.value = objectUrl
	status.value = 'ready'
}

const showPdf = async (blob: Blob): Promise<void> => {
	if (!pdfjsLib) {
		// Dynamic import: pages without protected documents never pay for the
		// pdf.js library.
		pdfjsLib = await import('pdfjs-dist/legacy/build/pdf.mjs')
	}
	if (disposed) return
	// Wrap the raw port in our own PDFWorker and pass it explicitly (the same
	// ownership rule as PdfBlock): via GlobalWorkerOptions.workerPort pdf.js
	// hands each loading task the shared worker, so one viewer's destroy()
	// would strand every sibling still listening on that port.
	if (sharedWorker && !sharedPdfWorker) {
		sharedPdfWorker = new pdfjsLib.PDFWorker({ port: sharedWorker })
	}

	const base = import.meta.env.BASE_URL || '/'
	const loadingTask = pdfjsLib.getDocument({
		data: new Uint8Array(await blob.arrayBuffer()),
		worker: sharedPdfWorker || undefined,
		cMapUrl: `${base}pdfjs/cmaps/`,
		cMapPacked: true,
		standardFontDataUrl: `${base}pdfjs/standard_fonts/`,
	})
	task = loadingTask
	pdfDoc = await loadingTask.promise
	task = null
	if (disposed) return

	// Fetch each page's intrinsic size (metadata only, no render) so the
	// scroll placeholders have correct heights up front.
	const meta: { width: number; height: number }[] = []
	for (let n = 1; n <= pdfDoc.numPages; n++) {
		const page = await pdfDoc.getPage(n)
		const vp = page.getViewport({ scale: 1 })
		meta.push({ width: vp.width, height: vp.height })
	}
	if (disposed) return
	pageMeta.value = meta
	renderTasks = new Array(meta.length).fill(null)
	rendered = new Array(meta.length).fill(false)
	status.value = 'ready'

	await nextFrame()
	if (disposed) return
	fitWidth()
}

const load = async (): Promise<void> => {
	if (busy || !props.asset) return
	busy = true
	status.value = 'loading'
	try {
		const blob = await fetchProtectedDocument(props.asset)
		// Unmounted while the fetch was in flight: nothing left to show.
		if (disposed) return
		// The endpoint serves an honest, sniffed content type: images render
		// inline (the overlay is their only watermark), an html asset serves
		// its banner-injected text/html into an iframe, and pdf and office
		// kinds serve PDF bytes (office already stamped, the canvas renders
		// them).
		if (blob.type.startsWith('image/')) showImage(blob)
		else if (blob.type.startsWith('text/html')) showHtml(blob)
		else await showPdf(blob)
	} catch (error) {
		if (disposed) return
		// An office asset serves nothing until its conversion lands (the
		// entitlement gate fails closed on non-Ready rows), so a refused fetch
		// for that kind reads as conversion-pending, not an error.
		if (props.kind === 'office' && isEndpointFailure(error)) {
			status.value = 'converting'
		} else {
			errorText.value = errorTextFor(error)
			status.value = 'error'
		}
	} finally {
		busy = false
	}
}

const retry = (): void => {
	errorText.value = ''
	status.value = 'loading'
	void load()
}

const resetContent = (): void => {
	for (let i = 0; i < renderTasks.length; i++) {
		try {
			renderTasks[i]?.cancel()
		} catch {
			/* already settled */
		}
	}
	renderTasks = []
	rendered = []
	// A settled document for the outgoing asset must not leak: destroy it the
	// same way unmount does. (A load still in flight is left to settle, the
	// same trade-off the protected video player's asset watch makes.)
	try {
		pdfDoc?.destroy()
		task?.destroy()
	} catch {
		/* noop */
	}
	pdfDoc = null
	task = null
	if (objectUrl) URL.revokeObjectURL(objectUrl)
	objectUrl = null
	imageSrc.value = ''
	htmlSrc.value = ''
	pageMeta.value = []
	pageEls = []
	canvasEls = []
}

watch(
	() => props.asset,
	(asset) => {
		if (!asset) return
		errorText.value = ''
		resetContent()
		void load()
	}
)

const renderPage = async (i: number): Promise<void> => {
	if (rendered[i] || renderTasks[i]) return
	const canvas = canvasEls[i]
	if (!canvas || !pdfDoc) return
	rendered[i] = true // claim the slot before awaiting to avoid double-render races
	try {
		const page = await pdfDoc.getPage(i + 1)
		const viewport = page.getViewport({ scale: scale.value })

		let outputScale = window.devicePixelRatio || 1
		let bw = Math.floor(viewport.width * outputScale)
		let bh = Math.floor(viewport.height * outputScale)
		if (bw * bh > MAX_CANVAS_PIXELS) {
			outputScale *= Math.sqrt(MAX_CANVAS_PIXELS / (bw * bh))
			bw = Math.floor(viewport.width * outputScale)
			bh = Math.floor(viewport.height * outputScale)
		}
		canvas.width = bw
		canvas.height = bh
		canvas.style.width = Math.floor(viewport.width) + 'px'
		canvas.style.height = Math.floor(viewport.height) + 'px'

		// Canvas only: no text layer is ever built, so the viewer exposes
		// nothing selectable or copyable — only painted pixels.
		const renderTask = page.render({
			canvasContext: canvas.getContext('2d'),
			viewport,
			transform:
				outputScale !== 1 ? [outputScale, 0, 0, outputScale, 0, 0] : null,
		})
		renderTasks[i] = renderTask
		await renderTask.promise
		renderTasks[i] = null
	} catch (error) {
		renderTasks[i] = null
		rendered[i] = false
		// RenderingCancelledException on teardown is expected.
		if (error?.name !== 'RenderingCancelledException') {
			// eslint-disable-next-line no-console
			console.error('ProtectedFileViewer: failed to render page', i + 1, error)
		}
	}
}

const clearPage = (i: number): void => {
	const active = renderTasks[i]
	if (active) {
		active.cancel()
		renderTasks[i] = null
	}
	rendered[i] = false
	const canvas = canvasEls[i]
	if (canvas) {
		canvas.width = 0
		canvas.height = 0
	}
}

// Render pages within a screenful of the scroll viewport, clear the rest, so
// memory stays bounded on long documents. No zoom, page or download controls
// exist; scrolling is the only navigation the viewer offers.
const updateVisible = (): void => {
	const el = scrollEl.value
	if (!el || status.value !== 'ready' || imageSrc.value || htmlSrc.value) return
	const cRect = el.getBoundingClientRect()
	const margin = cRect.height || el.clientHeight
	for (let i = 0; i < pageEls.length; i++) {
		const page = pageEls[i]
		if (!page) continue
		const r = page.getBoundingClientRect()
		const near =
			r.bottom >= cRect.top - margin && r.top <= cRect.bottom + margin
		if (near) void renderPage(i)
		else clearPage(i)
	}
}

const scheduleUpdate = (): void => {
	if (rafId != null) return
	rafId = requestAnimationFrame(() => {
		rafId = null
		updateVisible()
	})
}

const nextFrame = (): Promise<void> =>
	new Promise((resolve) => requestAnimationFrame(() => resolve()))

const fitWidth = (): void => {
	const el = scrollEl.value
	if (!el || !pageMeta.value.length) return
	const widest = Math.max(...pageMeta.value.map((m) => m.width))
	// leave room for scrollbar / padding
	const avail = el.clientWidth - 24
	if (widest > 0 && avail > 0) {
		scale.value = Math.min(MAX_SCALE, Math.max(MIN_SCALE, avail / widest))
	}
	scheduleUpdate()
}

/* --- Lifecycle -------------------------------------------------------- */

// --- shared, ref-counted worker (multi-instance safe; terminated on last
// unmount). The ref is taken synchronously in setup, before load()'s first
// await, so an unmount racing the dynamic import still balances it.
function acquireWorker(): void {
	if (heldWorker) return
	heldWorker = true
	sharedWorkerRefs++
	if (!sharedWorker) {
		try {
			sharedWorker = createPdfWorker() as { terminate(): void }
		} catch (error) {
			// No worker (blocked / unsupported) -> pdf.js falls back to its
			// main-thread fake worker. Slower, but the viewer still works.
			sharedWorker = null
			// eslint-disable-next-line no-console
			console.warn('ProtectedFileViewer: pdf.js worker unavailable', error)
		}
	}
}

function releaseWorker(): void {
	if (!heldWorker) return
	heldWorker = false
	sharedWorkerRefs = Math.max(0, sharedWorkerRefs - 1)
	// Not guarded on the per-instance `pdfjsLib`: an instance that unmounts
	// before its dynamic import resolves would otherwise strand a terminated
	// worker in module scope.
	if (sharedWorkerRefs === 0) {
		sharedPdfWorker?.destroy()
		sharedPdfWorker = null
		sharedWorker?.terminate()
		sharedWorker = null
	}
}

acquireWorker()

onMounted(() => {
	watermarkTimer = setInterval(() => {
		watermarkPos.value = nextWatermarkPos()
	}, WATERMARK_INTERVAL_MS)
	void load()
})

onBeforeUnmount(() => {
	disposed = true
	if (watermarkTimer) clearInterval(watermarkTimer)
	if (rafId != null) cancelAnimationFrame(rafId)
	for (let i = 0; i < renderTasks.length; i++) {
		try {
			renderTasks[i]?.cancel()
		} catch {
			/* already settled */
		}
	}
	renderTasks = []
	try {
		pdfDoc?.destroy()
		// A load that never resolved leaves pdfDoc null, so cancel the task too.
		task?.destroy()
	} catch {
		/* noop */
	}
	pdfDoc = null
	task = null
	if (objectUrl) URL.revokeObjectURL(objectUrl)
	objectUrl = null
	releaseWorker()
})

defineExpose({ status, retry })
</script>

<script lang="ts">
// Module-scoped so every ProtectedFileViewer instance shares one pdf.js
// worker; ref-counted so the last unmount terminates it. (PdfBlock keeps its
// own module scope, so the two viewers never share a port.)
let sharedWorker: { terminate(): void } | null = null
let sharedWorkerRefs = 0
// The pdf.js-side wrapper for `sharedWorker`. Owned here, never by a loading
// task, so one document's destroy() can't tear it out from under another's.
let sharedPdfWorker: { destroy(): void } | null = null
</script>

<style scoped>
.doc-scroll {
	max-height: 80vh;
	overflow-y: auto;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 12px;
	padding: 12px;
	/* Keep the browser's native pinch-zoom and panning on touch devices. */
	touch-action: pan-x pan-y pinch-zoom;
	-webkit-overflow-scrolling: touch;
}
.doc-page {
	/* The page substrate is paper, white in either theme; the canvas pdf.js
	   draws covers it entirely once the page has rendered. */
	background: #fff; /* token-exempt: paper */
	box-shadow: var(--elevation-sm);
	flex: 0 0 auto;
}
.doc-page canvas {
	display: block;
}
.doc-html-frame {
	/* The html page's substrate is paper, white in either theme, exactly as
	   the pdf page substrate below; the injected banner is transparent. */
	background: #fff; /* token-exempt: paper */
}
</style>
