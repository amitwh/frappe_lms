import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { safeSvgSanitize } from '@/directives/safeSvg'
import { registerDirectives } from '@/directives'
import { sanitizeEditorJs } from '@/utils'
import SvgBlockView from '@/components/SvgBlockView.vue'
import { SvgBlock } from '@/utils/svgBlock'

// The '@/utils' import chain reaches plyr, which reads matchMedia while the
// module loads — the same stub a11y-media.test.ts opens with.
vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
})

vi.stubGlobal('__', (text: string) => text)
enableAutoUnmount(afterEach)

const { toastError, mountBlockMock } = vi.hoisted(() => ({
	toastError: vi.fn(),
	mountBlockMock: vi.fn(() => ({ unmount: vi.fn() })),
}))

// The block shows the refusal through the app's standard notifier.
vi.mock('frappe-ui', async () => {
	const actual = await vi.importActual<typeof import('frappe-ui')>('frappe-ui')
	return {
		...actual,
		toast: { error: toastError, success: vi.fn(), warning: vi.fn() },
	}
})

// The preview mounts a full Vue app into the lesson tree; its store and
// component imports do not belong in these tests.
vi.mock('@/utils/blockMount', () => ({ mountBlock: mountBlockMock }))

// A stub uploader: the real one opens frappe-ui's file picker, which is not
// what these tests exercise. The click hands back what a real upload would.
vi.mock('@/components/UploadPlugin.vue', () => ({
	default: {
		name: 'UploadPluginStub',
		props: {
			onFileUploaded: { type: Function, required: true },
			uploadContext: { type: Object, default: () => ({}) },
		},
		template: `<button data-testid="pick" @click="onFileUploaded({ file_url: '/private/files/d.svg', file_type: 'svg' })">pick</button>`,
	},
}))

const SVG_NS = 'http://www.w3.org/2000/svg'

const mountView = (props: Record<string, unknown>) =>
	mount(SvgBlockView, {
		props,
		// main.js registers the directives on the app; blockMount re-registers
		// them on every block app. Register them here the same way.
		global: {
			plugins: [{ install: registerDirectives }],
			mocks: { __: (text: string) => text },
		},
		stubs: { teleport: true },
	})

describe('safeSvgSanitize', () => {
	it('keeps drawing shapes and drops a script', () => {
		const clean = safeSvgSanitize(
			`<svg xmlns="${SVG_NS}"><script>alert(1)</script><rect width="1"/></svg>`
		)
		expect(clean).toContain('rect')
		expect(clean).not.toContain('script')
	})

	it('strips event handlers and keeps the shape', () => {
		const clean = safeSvgSanitize(
			`<svg xmlns="${SVG_NS}" onload="alert(1)"><circle r="1"/></svg>`
		)
		expect(clean).not.toContain('onload')
		expect(clean).toContain('circle')
	})
})

describe('sanitizeEditorJs and the svgBlock', () => {
	it('runs the markup through the SVG profile and the caption through the default one', () => {
		const data = {
			blocks: [
				{
					type: 'svgBlock',
					data: {
						markup: `<svg xmlns="${SVG_NS}"><script>alert(1)</script><rect width="4"/></svg>`,
						caption: '<b>Fig</b>',
					},
				},
			],
		}
		const clean = sanitizeEditorJs(data)
		const block = clean?.blocks[0].data as {
			markup: string
			caption: string
		}
		expect(block.markup).toContain('rect')
		expect(block.markup).not.toContain('script')
		expect(block.caption).toBe('<b>Fig</b>')
	})
})

describe('SvgBlockView', () => {
	beforeEach(() => {
		mountBlockMock.mockClear()
	})

	it('renders sanitized shapes for a pasted markup', () => {
		const wrapper = mountView({
			markup: `<svg xmlns="${SVG_NS}" onload="alert(1)"><rect width="10" height="10"/></svg>`,
		})
		expect(wrapper.find('rect').exists()).toBe(true)
		expect(wrapper.html()).not.toContain('onload')
	})

	it('fetches a file url and renders it', async () => {
		const fetchMock = vi.fn().mockResolvedValue({
			ok: true,
			status: 200,
			text: async () =>
				`<svg xmlns="${SVG_NS}"><circle r="6"/></svg>`,
		})
		vi.stubGlobal('fetch', fetchMock)
		const wrapper = mountView({ fileUrl: '/private/files/d.svg' })
		await flushPromises()
		expect(wrapper.find('circle').exists()).toBe(true)
	})

	it('falls back to a line when the file url does not resolve', async () => {
		const fetchMock = vi.fn().mockResolvedValue({
			ok: false,
			status: 404,
			text: async () => '',
		})
		vi.stubGlobal('fetch', fetchMock)
		const wrapper = mountView({ fileUrl: '/private/files/missing.svg' })
		await flushPromises()
		expect(wrapper.text()).toContain('This diagram could not be displayed.')
	})

	it('renders nothing when there is nothing to render', () => {
		const wrapper = mountView({})
		expect(wrapper.find('figure').exists()).toBe(false)
	})
})

describe('the svgBlock editor tool', () => {
	beforeEach(() => {
		toastError.mockClear()
		mountBlockMock.mockClear()
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const blockApi = { dispatchChange: vi.fn() }
		const tool = new SvgBlock({ data, readOnly: false, block: blockApi })
		const root = tool.render()
		document.body.append(root)
		return { tool, root, blockApi }
	}

	it('declares the toolbox entry and read-only support', () => {
		expect(SvgBlock.toolbox.title).toBe('Diagram')
		expect(SvgBlock.toolbox.icon).toBeTruthy()
		expect(SvgBlock.isReadOnlySupported).toBe(true)
	})

	it('saves the trimmed fields and omits the empty ones', () => {
		const { tool, root } = makeTool()
		const textarea = root.querySelector('textarea') as HTMLTextAreaElement
		textarea.value = `  <svg xmlns="${SVG_NS}"><rect/></svg>  `
		textarea.dispatchEvent(new Event('input'))
		const caption = root.querySelector(
			'input[type="text"]'
		) as HTMLInputElement
		caption.value = '  Fig 1  '
		caption.dispatchEvent(new Event('input'))
		expect(tool.save()).toEqual({
			markup: `<svg xmlns="${SVG_NS}"><rect/></svg>`,
			caption: 'Fig 1',
		})
	})

	it('refuses a pasted source over 1 MB and saves no oversized markup', () => {
		const { tool, root, blockApi } = makeTool()
		const textarea = root.querySelector('textarea') as HTMLTextAreaElement
		textarea.value = 'x'.repeat(1_000_001)
		textarea.dispatchEvent(new Event('input'))
		expect(toastError).toHaveBeenCalledWith(
			expect.stringContaining('too large')
		)
		const saved = tool.save()
		expect(saved.markup).toBeUndefined()
		expect(blockApi.dispatchChange).not.toHaveBeenCalled()
		// validate refuses an oversized payload outright
		expect(tool.validate({ markup: 'x'.repeat(1_000_001) })).toBe(false)
		expect(tool.validate({})).toBe(true)
	})

	it('keeps a file url an upload hands back', () => {
		const { tool, root } = makeTool()
		const pick = root.querySelector(
			'[data-testid="pick"]'
		) as HTMLButtonElement
		pick.click()
		expect(tool.save().file_url).toBe('/private/files/d.svg')
	})

	it('renders the learner view through the block mount', () => {
		const tool = new SvgBlock({
			data: { markup: `<svg xmlns="${SVG_NS}"><rect/></svg>` },
			readOnly: true,
		})
		tool.render()
		expect(mountBlockMock).toHaveBeenCalled()
		const props = mountBlockMock.mock.calls[0][2] as Record<string, unknown>
		expect(props.markup).toContain('rect')
	})

	it('cleans up the mounted apps on destroy', () => {
		const { tool } = makeTool({ markup: `<svg xmlns="${SVG_NS}"/>` })
		const unmount = mountBlockMock.mock.results[0]?.value as {
			unmount: ReturnType<typeof vi.fn>
		}
		tool.destroy()
		expect(unmount.unmount).toHaveBeenCalled()
	})
})
