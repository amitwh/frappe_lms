import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import { clock, parseTime, usableQuizzes } from '@/utils/videoMarkers'

vi.hoisted(() => {
	;(window as unknown as { __: (text: string) => string }).__ = (text) => text
})

const { player } = vi.hoisted(() => ({
	player: { seek: vi.fn(), play: vi.fn(), pause: vi.fn() },
}))

vi.mock('@/components/ProtectedVideoPlayer.vue', () => ({
	default: defineComponent({
		name: 'PlayerStub',
		emits: ['time', 'resume'],
		setup: (_, { expose }) => {
			expose(player)
			return () => h('video')
		},
	}),
}))
vi.mock('@/components/Quiz.vue', () => ({
	default: defineComponent({
		props: ['quizName', 'inVideo', 'backToVideo'],
		setup: (props) => () =>
			h('button', { onClick: () => props.backToVideo() }, props.quizName),
	}),
}))
vi.mock('frappe-ui', () => ({ Button: {}, FormControl: {} }))

import ProtectedVideoBlock from '@/components/ProtectedVideoBlock.vue'

const mountBlockView = () =>
	mount(ProtectedVideoBlock, {
		props: {
			asset: 'MA-1',
			chapters: [
				{ time: 60, title: 'Placing' },
				{ time: 0, title: 'Mixing' },
			],
			quizzes: [{ time: 30, quiz: 'slump' }],
		},
		global: { mocks: { __: (text: string) => text } },
	})

const at = async (wrapper: ReturnType<typeof mountBlockView>, time: number) => {
	wrapper.findComponent({ name: 'PlayerStub' }).vm.$emit('time', time)
	await nextTick()
}

const quizShown = (wrapper: ReturnType<typeof mountBlockView>) =>
	wrapper.find('[data-testid="timed-quiz"]').exists()

describe('video times', () => {
	it('reads seconds, m:ss and h:mm:ss and refuses the rest', () => {
		expect([parseTime('90'), parseTime('1:30'), parseTime('1:02:03')]).toEqual([
			90, 90, 3723,
		])
		expect([parseTime('1:75'), parseTime('soon'), parseTime(-1)]).toEqual([
			null,
			null,
			null,
		])
		expect([clock(90), clock(3723)]).toEqual(['1:30', '1:02:03'])
	})

	it('reads the old string times of a saved quiz row', () => {
		expect(usableQuizzes([{ time: '45', quiz: 'q' }, { quiz: 'x' }])).toEqual([
			{ time: 45, quiz: 'q' },
		])
	})
})

describe('protected video chapters and quizzes', () => {
	it('lists chapters in playing order, marks the current one and jumps', async () => {
		player.seek.mockClear()
		const wrapper = mountBlockView()
		await at(wrapper, 61)
		const rows = wrapper.findAll('nav button')
		expect(rows.map((row) => row.text())).toEqual([
			'0:00Mixing',
			'1:00Placing',
		])
		expect(rows[1].attributes('aria-current')).toBe('true')
		await rows[0].trigger('click')
		expect(player.seek).toHaveBeenCalledWith(0)
	})

	it('pauses at a quiz, holds the video there and carries on once done', async () => {
		player.pause.mockClear()
		player.play.mockClear()
		const wrapper = mountBlockView()
		await at(wrapper, 10)
		expect(quizShown(wrapper)).toBe(false)

		await at(wrapper, 31)
		expect(quizShown(wrapper)).toBe(true)
		await at(wrapper, 32)
		expect(player.pause).toHaveBeenCalledTimes(2)

		await wrapper.get('[data-testid="timed-quiz"] button').trigger('click')
		expect(player.play).toHaveBeenCalled()
		await at(wrapper, 33)
		expect(quizShown(wrapper)).toBe(false)
	})

	it('does not repeat a quiz well behind the resume point, but repeats one stopped at', async () => {
		for (const [resumedAt, shown] of [
			[90, false],
			[30.4, true],
		] as const) {
			const wrapper = mountBlockView()
			wrapper
				.findComponent({ name: 'PlayerStub' })
				.vm.$emit('resume', resumedAt)
			await at(wrapper, resumedAt)
			expect(quizShown(wrapper)).toBe(shown)
		}
	})
})
