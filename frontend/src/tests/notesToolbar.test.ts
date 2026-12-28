import { describe, it, expect, vi, afterEach } from 'vitest'
import { config, mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

const translate = (text: string): string => text
vi.stubGlobal('__', translate)
config.global.mocks = { ...config.global.mocks, __: translate }

vi.mock('@/utils/', () => ({ blockQuotesClick: vi.fn() }))

vi.mock('@/components/RichTextEditor.vue', () => ({
	default: {
		name: 'RichTextEditor',
		props: {
			content: [String, Object],
			editable: Boolean,
			fixedMenu: Boolean,
			toolbarPreset: String,
			variant: String,
			minHeight: String,
			maxHeight: String,
			placeholder: String,
			editorClass: String,
			ariaLabelledby: String,
			uploadArgs: Object,
		},
		emits: ['change', 'blur'],
		template: '<div data-testid="rich-text-editor-stub" />',
	},
}))

const { default: Notes } = await import('@/components/Notes/Notes.vue')

let wrapper: VueWrapper | null = null

afterEach(() => {
	wrapper?.unmount()
	wrapper = null
})

describe('Notes editor toolbar', () => {
	it('shows the fixed notes toolbar on the ghost editor', async () => {
		wrapper = mount(Notes, {
			props: {
				lesson: 'lesson-1',
				notes: { data: [] },
			},
			global: {
				provide: { $user: { data: { name: 'student@example.com' } } },
			},
		})
		await flushPromises()

		const editor = wrapper.findComponent({ name: 'RichTextEditor' })
		expect(editor.exists()).toBe(true)
		expect(editor.props('fixedMenu')).toBe(true)
		expect(editor.props('toolbarPreset')).toBe('notes')
		expect(editor.props('variant')).toBe('ghost')
		expect(editor.props('minHeight')).toBe('200px')
		expect(editor.props('editorClass')).toBe('prose prose-base max-w-none')
		expect(editor.props('uploadArgs')).toEqual({ private: true })
	})

	it('keeps the heading as the editor accessible name', async () => {
		wrapper = mount(Notes, {
			props: {
				lesson: 'lesson-1',
				notes: { data: [] },
			},
			global: {
				provide: { $user: { data: { name: 'student@example.com' } } },
			},
		})
		await flushPromises()

		const heading = wrapper.get('div')
		expect(heading.text()).toBe('My Notes')
		const editor = wrapper.findComponent({ name: 'RichTextEditor' })
		expect(editor.props('ariaLabelledby')).toBe(heading.attributes('id'))
	})
})
