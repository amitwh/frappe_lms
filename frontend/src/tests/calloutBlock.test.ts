import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { registerDirectives } from '@/directives'
import { sanitizeEditorJs } from '@/utils'
import CalloutBlock from '@/components/CalloutBlock.vue'
import { Callout } from '@/utils/calloutBlock'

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

const { mountBlockMock } = vi.hoisted(() => ({
	mountBlockMock: vi.fn(() => ({ unmount: vi.fn() })),
}))

// The learner view mounts a full Vue app into the lesson tree; its store and
// component imports do not belong in these tests.
vi.mock('@/utils/blockMount', () => ({ mountBlock: mountBlockMock }))

// The variant presets the box styles from — pinned here so a tone change is a
// conscious one, the way the feedback banner's greens and reds are.
const VARIANT_STYLING = {
	info: { surface: 'bg-surface-blue-2', icon: 'lucide-info' },
	tip: { surface: 'bg-surface-green-2', icon: 'lucide-lightbulb' },
	warning: { surface: 'bg-surface-amber-2', icon: 'lucide-triangle-alert' },
	danger: { surface: 'bg-surface-red-2', icon: 'lucide-octagon-alert' },
} as const

const mountView = (props: Record<string, unknown>) =>
	mount(CalloutBlock, {
		props,
		// main.js registers the directives on the app; blockMount re-registers
		// them on every block app. Register them here the same way.
		global: {
			plugins: [{ install: registerDirectives }],
			mocks: { __: (text: string) => text },
		},
	})

describe('CalloutBlock', () => {
	it.each(Object.entries(VARIANT_STYLING))(
		'renders the %s preset with its own surface tone and icon',
		(variant, styling) => {
			const wrapper = mountView({ variant, text: 'Check the mix' })
			expect(wrapper.classes()).toContain(styling.surface)
			expect(wrapper.find(`.${styling.icon}`).exists()).toBe(true)
		}
	)

	it('styles the variants differently from one another', () => {
		const surfaces = Object.values(VARIANT_STYLING).map(
			(styling) => styling.surface
		)
		expect(new Set(surfaces).size).toBe(surfaces.length)
	})

	it('renders a missing variant as info', () => {
		const wrapper = mountView({ text: 'Check the mix' })
		const info = VARIANT_STYLING.info
		expect(wrapper.classes()).toContain(info.surface)
		expect(wrapper.find(`.${info.icon}`).exists()).toBe(true)
	})

	it('renders an unknown variant as info', () => {
		const wrapper = mountView({ variant: 'banana', text: 'Check the mix' })
		const info = VARIANT_STYLING.info
		expect(wrapper.classes()).toContain(info.surface)
		expect(wrapper.find(`.${info.icon}`).exists()).toBe(true)
		expect(wrapper.find('.lucide-lightbulb').exists()).toBe(false)
	})

	it('renders pasted html as inert content — no script, no handlers', () => {
		const wrapper = mountView({
			variant: 'info',
			text: `Note <script>alert(1)</script><img src=x onerror=alert(1)> done`,
		})
		expect(wrapper.find('script').exists()).toBe(false)
		expect(wrapper.html()).not.toContain('onerror')
	})

	it('renders inline markdown the way lesson content does', () => {
		const wrapper = mountView({ variant: 'tip', text: 'A **bold** note' })
		expect(wrapper.find('strong').exists()).toBe(true)
		expect(wrapper.text()).toContain('bold')
	})

	it('renders nothing when there is no text', () => {
		const wrapper = mountView({ variant: 'info' })
		expect(wrapper.find('.callout-block').exists()).toBe(false)
	})
})

describe('sanitizeEditorJs and the callout', () => {
	it('keeps the default string pass for text and a valid variant', () => {
		const data = {
			blocks: [
				{
					type: 'callout',
					data: {
						variant: 'tip',
						text: 'Plain <script>alert(1)</script>note <b>bold</b>',
					},
				},
			],
		}
		const clean = sanitizeEditorJs(data)
		const block = clean?.blocks[0].data as { variant: string; text: string }
		expect(block.variant).toBe('tip')
		expect(block.text).not.toContain('script')
		expect(block.text).not.toContain('alert')
		expect(block.text).toContain('<b>bold</b>')
	})

	it('coerces an unknown variant to info', () => {
		const data = {
			blocks: [{ type: 'callout', data: { variant: 'banana', text: 'x' } }],
		}
		const block = sanitizeEditorJs(data)?.blocks[0].data as {
			variant: string
		}
		expect(block.variant).toBe('info')
	})

	it('defaults a missing variant to info', () => {
		const data = { blocks: [{ type: 'callout', data: { text: 'x' } }] }
		const block = sanitizeEditorJs(data)?.blocks[0].data as {
			variant: string
		}
		expect(block.variant).toBe('info')
	})

	it('leaves other block types on their own passes', () => {
		const data = {
			blocks: [
				{ type: 'callout', data: { variant: 'tip', text: 'ok' } },
				{ type: 'code', data: { code: '<script>x</script>' } },
			],
		}
		const clean = sanitizeEditorJs(data)
		expect((clean?.blocks[1].data as { code: string }).code).toBe(
			'<script>x</script>'
		)
	})
})

describe('the callout editor tool', () => {
	beforeEach(() => {
		mountBlockMock.mockClear()
	})

	const makeTool = (data: Record<string, unknown> = {}) => {
		const blockApi = { dispatchChange: vi.fn() }
		const tool = new Callout({ data, readOnly: false, block: blockApi })
		const root = tool.render()
		document.body.append(root)
		return { tool, root, blockApi }
	}

	it('declares the toolbox entry and read-only support', () => {
		expect(Callout.toolbox.title).toBe('Callout')
		expect(Callout.toolbox.icon).toBeTruthy()
		expect(Callout.isReadOnlySupported).toBe(true)
	})

	it('edits the variant from four options', () => {
		const { tool, root, blockApi } = makeTool({ text: 'Check the mix' })
		const select = root.querySelector('select') as HTMLSelectElement
		expect(select.querySelectorAll('option')).toHaveLength(4)
		select.value = 'warning'
		select.dispatchEvent(new Event('change'))
		expect(blockApi.dispatchChange).toHaveBeenCalled()
		expect(tool.save().variant).toBe('warning')
	})

	it('saves the text an edit hands it and refreshes the preview', () => {
		const { tool, root, blockApi } = makeTool()
		const input = root.querySelector(
			'input[type="text"]'
		) as HTMLInputElement
		input.value = '  Check the mix  '
		input.dispatchEvent(new Event('input'))
		expect(blockApi.dispatchChange).toHaveBeenCalled()
		expect(tool.save()).toEqual({
			variant: 'info',
			text: 'Check the mix',
		})
		// The preview re-mounted after the keystroke; the data rides to the
		// view as-is and the view renders a missing variant as info.
		expect(mountBlockMock).toHaveBeenCalledTimes(2)
		const props = mountBlockMock.mock.calls.at(-1)?.[2] as Record<
			string,
			unknown
		>
		expect(props.text).toBe('Check the mix')
	})

	it('saves an empty variant as info', () => {
		const { tool } = makeTool({ variant: '', text: 'x' })
		expect(tool.save()).toEqual({ variant: 'info', text: 'x' })
	})

	it('refuses a callout with no text', () => {
		const { tool } = makeTool()
		expect(tool.validate({ text: '' })).toBe(false)
		expect(tool.validate({})).toBe(false)
		expect(tool.validate({ text: 'x' })).toBe(true)
	})

	it('renders the learner view through the block mount', () => {
		const tool = new Callout({
			data: { variant: 'danger', text: 'Stop the pour' },
			readOnly: true,
		})
		tool.render()
		expect(mountBlockMock).toHaveBeenCalled()
		const props = mountBlockMock.mock.calls[0][2] as Record<string, unknown>
		expect(props).toEqual({ variant: 'danger', text: 'Stop the pour' })
	})

	it('cleans up the mounted preview on destroy', () => {
		const { tool } = makeTool({ text: 'Check the mix' })
		const unmount = mountBlockMock.mock.results[0]?.value as {
			unmount: ReturnType<typeof vi.fn>
		}
		tool.destroy()
		expect(unmount.unmount).toHaveBeenCalled()
	})
})
