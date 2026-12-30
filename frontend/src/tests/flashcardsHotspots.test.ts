import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import FlashcardsBlock from '@/components/FlashcardsBlock.vue'
import HotspotsBlock from '@/components/HotspotsBlock.vue'
import { Flashcards } from '@/utils/flashcardsBlock'
import { Hotspots } from '@/utils/hotspotsBlock'
import { usableCards } from '@/utils/flashcardsData'
import { normalizeSpots } from '@/utils/hotspotsData'
import { getEditorTools, sanitizeEditorJs } from '@/utils'

vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
	;(window as unknown as { __: (text: string) => unknown }).__ = (text) =>
		Object.assign(new String(text), {
			format: (...args: unknown[]) =>
				text.replace(/\{(\d+)\}/g, (_, i) => String(args[Number(i)])),
		})
})

// The uploader's app loads translations from the server; there is none here.
vi.mock('../translation', () => ({
	default: {
		install: (app: {
			config: { globalProperties: Record<string, unknown> }
		}) => {
			app.config.globalProperties.__ = (window as unknown as { __: unknown }).__
		},
	},
}))
vi.mock('@/stores/settings', () => ({ useSettings: () => ({}) }))
vi.mock('@/stores/user', () => ({ usersStore: () => ({ userResource: {} }) }))

const translate = (window as unknown as { __: unknown }).__
const global = { mocks: { __: translate } }

const CARDS = [
	{ front: 'Curing?', back: 'Keeping it <strong>wet</strong>' },
	{ front: 'For how long?', back: 'Seven days' },
]

const button = (wrapper: ReturnType<typeof mount>, text: string) =>
	wrapper
		.findAll('button')
		.find(
			(b) => b.text().includes(text) || b.attributes('aria-label') === text,
		)!

describe('flashcards', () => {
	it('flips to the answer and back to a question on the next card', async () => {
		const wrapper = mount(FlashcardsBlock, { props: { cards: CARDS }, global })
		const face = () => wrapper.get('[data-testid="flashcard-face"]')
		expect(face().text()).toBe('Curing?')

		await button(wrapper, 'Show answer').trigger('click')
		expect(face().html()).toContain('<strong>wet</strong>')

		await button(wrapper, 'Next card').trigger('click')
		expect(face().text()).toBe('For how long?')
		expect(wrapper.text()).toContain('2 / 2')
	})

	it('shows only cards with both faces written', () => {
		expect(usableCards([{ front: 'a', back: ' ' }, null, CARDS[0]])).toEqual([
			CARDS[0],
		])
	})

	it('keeps a half-written card on save and refuses an empty deck', () => {
		const tool = new Flashcards({
			data: { cards: [{ front: 'a', back: '' }] },
			readOnly: false,
		})
		tool.render()
		expect(tool.save().cards).toHaveLength(1)
		expect(tool.validate(tool.save())).toBe(false)
		expect(tool.validate({ cards: CARDS })).toBe(true)
	})

	it('saves what is typed into a new card', () => {
		const tool = new Flashcards({ data: {}, readOnly: false })
		const root = tool.render()
		const [front, back] = root.querySelectorAll<HTMLElement>('[role="textbox"]')
		front.textContent = 'Q'
		front.dispatchEvent(new Event('input'))
		back.textContent = 'A'
		back.dispatchEvent(new Event('input'))
		expect(tool.save()).toEqual({ cards: [{ front: 'Q', back: 'A' }] })
	})
})

const SPOTS = [
	{ x: 20, y: 30, label: 'Honeycomb', text: 'Poor compaction' },
	{ x: 70, y: 60, label: 'Crack' },
]

describe('image hotspots', () => {
	it('opens a point and counts what has been explored', async () => {
		const wrapper = mount(HotspotsBlock, {
			props: { fileUrl: '/files/beam.jpg', spots: SPOTS },
			global,
		})
		expect(wrapper.text()).toContain('0 of 2 explored')
		const marker = wrapper.get('[aria-label="Point 1: Honeycomb"]')
		expect(marker.attributes('style')).toContain('left: 20%')

		await marker.trigger('click')
		await marker.trigger('click')

		expect(wrapper.text()).toContain('Poor compaction')
		expect(wrapper.text()).toContain('1 of 2 explored')
	})

	it('keeps positions inside the image', () => {
		expect(normalizeSpots([{ x: 140, y: -3, label: 'a' }, 'junk'])).toEqual([
			{ x: 100, y: 0, label: 'a' },
		])
	})

	it('adds, edits and removes points in the editor', () => {
		const tool = new Hotspots({
			data: { file_url: '/private/files/beam.jpg' },
			readOnly: false,
		})
		const root = tool.render()
		document.body.append(root)
		const click = (label: string) =>
			Array.from(root.querySelectorAll('button'))
				.find((b) => b.textContent === label)!
				.click()

		click('Add point')
		const title = root.querySelector<HTMLInputElement>(
			'[data-testid="hotspot-form"] input',
		)!
		title.value = 'Crack'
		title.dispatchEvent(new Event('input'))
		expect(tool.save()).toEqual({
			file_url: '/private/files/beam.jpg',
			spots: [{ x: 50, y: 50, label: 'Crack' }],
		})
		// A private file is previewed through the access-checked endpoint.
		expect(root.querySelector('img[alt=""]')?.getAttribute('src')).toContain(
			'serve_resource?file_url=',
		)

		click('Remove point')
		expect(tool.save().spots).toEqual([])
		tool.destroy()
	})
})

describe('the lesson editor', () => {
	it('offers both blocks', () => {
		const tools = getEditorTools() as Record<string, any>
		expect(tools.flashcards).toBe(Flashcards)
		expect(tools.hotspots.class).toBe(Hotspots)
	})

	it('cleans hostile text and positions on save', () => {
		const data = sanitizeEditorJs({
			blocks: [
				{
					type: 'hotspots',
					data: {
						spots: [{ x: '9e9', y: 1, label: '<img src=x onerror=a()>' }],
					},
				},
			],
		})
		const [spot] = data.blocks[0].data.spots
		expect(spot.x).toBe(100)
		expect(spot.label).not.toContain('onerror')
	})
})
