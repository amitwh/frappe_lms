import { describe, it, expect, vi, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import {
	FontColor,
	InsertIframe,
	InsertImage,
	InsertTable,
	InsertVideo,
} from 'frappe-ui/editor'
import type { CommandMenuItem, MenuItem } from 'frappe-ui/editor'

vi.stubGlobal('__', (text: string): string => text)
window.matchMedia ??= (() => ({
	matches: false,
	addEventListener: () => {},
	removeEventListener: () => {},
})) as unknown as typeof window.matchMedia
document.elementFromPoint ??= () => null

vi.mock('frappe-ui', async (orig) => ({
	...(await orig<typeof import('frappe-ui')>()),
	useFileUpload: () => ({ upload: vi.fn() }),
}))

// This file deliberately avoids a static import of
// `@/components/richTextEditorToolbar` so the first test can load it with no
// translation helper installed.

const asCommand = (item: MenuItem | undefined): CommandMenuItem => {
	expect(item && !('type' in item)).toBe(true)
	return item as CommandMenuItem
}

describe('richTextToolbar module loading', () => {
	it('imports without a translation helper installed', async () => {
		const saved = (globalThis as { __?: unknown }).__
		vi.stubGlobal('__', undefined)
		try {
			await expect(
				import('@/components/richTextEditorToolbar')
			).resolves.toBeDefined()
		} finally {
			vi.stubGlobal('__', saved)
		}
	})
})

describe('toolbar presets', () => {
	const identity = (text: string): string => text

	const labelsOf = (items: MenuItem[]): string[] =>
		items.map((item) => {
			if ('type' in item) return item.type === 'separator' ? '|' : item.label
			return item.label
		})

	it('builds the full toolbar with the new writing controls in place', async () => {
		vi.stubGlobal('__', identity)
		const { buildFullToolbar } = await import(
			'@/components/richTextEditorToolbar'
		)
		const items = buildFullToolbar()
		const labels = labelsOf(items)
		expect(labels).toContain('Underline')
		expect(labels).toContain('Task list')
		expect(labels).toContain('Clear formatting')
		expect(labels).toEqual([
			'Heading',
			'|',
			'Bold',
			'Italic',
			'Underline',
			'Strike',
			'Link',
			'Font Color',
			'Highlight',
			'|',
			'Bullet List',
			'Ordered List',
			'Task list',
			'|',
			'Align Left',
			'Align Center',
			'Align Right',
			'|',
			'Image / Gallery',
			'Video',
			'Blockquote',
			'Code',
			'Embed',
			'|',
			'Horizontal Rule',
			'Table',
			'|',
			'Clear formatting',
			'Undo',
			'Redo',
		])
	})

	it('builds a compact writing preset for notes', async () => {
		vi.stubGlobal('__', identity)
		const { buildNotesToolbar } = await import(
			'@/components/richTextEditorToolbar'
		)
		const items = buildNotesToolbar()
		const labels = labelsOf(items)
		expect(labels).toEqual([
			'Heading',
			'|',
			'Bold',
			'Italic',
			'Underline',
			'Strike',
			'Font Color',
			'Highlight',
			'|',
			'Bullet List',
			'Ordered List',
			'Task list',
			'|',
			'Blockquote',
			'Link',
			'Code',
			'|',
			'Clear formatting',
			'Undo',
			'Redo',
		])
		for (const excluded of [
			InsertImage,
			InsertVideo,
			InsertIframe,
			InsertTable,
		])
			expect(items).not.toContain(excluded)
	})
})

type MockEditor = {
	chain: ReturnType<typeof vi.fn>
	isActive: ReturnType<typeof vi.fn>
	schema?: { marks?: Record<string, unknown>; nodes?: Record<string, unknown> }
}

function mockEditor(): { editor: MockEditor; calls: string[] } {
	const calls: string[] = []
	const chain: Record<string, (...args: unknown[]) => unknown> = {}
	for (const command of [
		'focus',
		'toggleUnderline',
		'toggleTaskList',
		'unsetAllMarks',
		'clearNodes',
	]) {
		chain[command] = (...args: unknown[]) => {
			calls.push(
				args.length ? `${command}:${JSON.stringify(args)}` : command
			)
			return chain
		}
	}
	chain.run = () => {
		calls.push('run')
		return true
	}
	const editor: MockEditor = {
		chain: vi.fn(() => chain),
		isActive: vi.fn((name: string) => name === 'underline'),
		schema: { marks: { underline: {} }, nodes: { taskList: {} } },
	}
	return { editor, calls }
}

describe('custom toolbar items', () => {
	const identity = (text: string): string => text

	it('builds translated labels when called, not at import time', async () => {
		const translate = vi.fn((text: string) => `[${text}]`)
		vi.stubGlobal('__', translate)
		const {
			createUnderlineItem,
			createTaskListItem,
			createClearFormattingItem,
		} = await import('@/components/richTextEditorToolbar')

		expect(createUnderlineItem().label).toBe('[Underline]')
		expect(createTaskListItem().label).toBe('[Task list]')
		expect(createClearFormattingItem().label).toBe('[Clear formatting]')
		expect(translate).toHaveBeenCalledWith('Underline')
		expect(translate).toHaveBeenCalledWith('Task list')
		expect(translate).toHaveBeenCalledWith('Clear formatting')
	})

	it('underlines through the chain and reports schema availability', async () => {
		vi.stubGlobal('__', identity)
		const { createUnderlineItem } = await import(
			'@/components/richTextEditorToolbar'
		)
		const item = asCommand(createUnderlineItem())
		expect(item.icon).toBe('lucide-underline')

		const { editor, calls } = mockEditor()
		await item.action(editor as never)
		expect(calls).toEqual(['focus', 'toggleUnderline', 'run'])
		expect(item.isActive?.(editor as never)).toBe(true)
		expect(editor.isActive).toHaveBeenCalledWith('underline')

		expect(item.isAvailable?.(editor as never)).toBe(true)
		expect(
			item.isAvailable?.({ schema: { marks: {} } } as never)
		).toBe(false)
		expect(item.isAvailable?.({} as never)).toBe(false)
	})

	it('toggles task lists through the chain and reports schema availability', async () => {
		vi.stubGlobal('__', identity)
		const { createTaskListItem } = await import(
			'@/components/richTextEditorToolbar'
		)
		const item = asCommand(createTaskListItem())
		expect(item.icon).toBe('lucide-list-checks')

		const { editor, calls } = mockEditor()
		await item.action(editor as never)
		expect(calls).toEqual(['focus', 'toggleTaskList', 'run'])
		expect(item.isActive?.(editor as never)).toBe(false)
		expect(editor.isActive).toHaveBeenCalledWith('taskList')

		expect(item.isAvailable?.(editor as never)).toBe(true)
		expect(
			item.isAvailable?.({ schema: { nodes: {} } } as never)
		).toBe(false)
		expect(item.isAvailable?.({} as never)).toBe(false)
	})

	it('clears marks and nodes through the chain', async () => {
		vi.stubGlobal('__', identity)
		const { createClearFormattingItem } = await import(
			'@/components/richTextEditorToolbar'
		)
		const item = asCommand(createClearFormattingItem())
		expect(item.icon).toBe('lucide-eraser')

		const { editor, calls } = mockEditor()
		await item.action(editor as never)
		expect(calls).toEqual(['focus', 'unsetAllMarks', 'clearNodes', 'run'])
	})
})

let wrappers: VueWrapper[] = []

afterEach(() => {
	for (const wrapper of wrappers) wrapper.unmount()
	wrappers = []
})

const mountEditor = async (props: Record<string, unknown>) => {
	const { default: RichTextEditor } = await import(
		'@/components/RichTextEditor.vue'
	)
	const wrapper = mount(RichTextEditor, {
		props,
		attachTo: document.body,
	})
	wrappers.push(wrapper)
	await flushPromises()
	return wrapper
}

const menuLabels = (wrapper: VueWrapper) =>
	wrapper
		.get('[data-slot="fixed-menu"]')
		.findAll('button')
		.map((button) => button.attributes('aria-label'))

describe('RichTextEditor toolbar presets', () => {
	it('renders the notes toolbar preset', async () => {
		vi.stubGlobal('__', (text: string): string => text)
		const wrapper = await mountEditor({
			fixedMenu: true,
			toolbarPreset: 'notes',
			variant: 'ghost',
			minHeight: '200px',
		})
		const labels = menuLabels(wrapper)
		expect(labels).toEqual(
			expect.arrayContaining([
				'Bold',
				'Italic',
				'Underline',
				'Task list',
				'Clear formatting',
				'Font Color',
			])
		)
		for (const hidden of [
			'Image / Gallery',
			'Video',
			'Embed',
			'Table',
		])
			expect(labels).not.toContain(hidden)
	})

	it('renders the full toolbar by default', async () => {
		vi.stubGlobal('__', (text: string): string => text)
		const wrapper = await mountEditor({ fixedMenu: true })
		const labels = menuLabels(wrapper)
		expect(labels).toEqual(
			expect.arrayContaining([
				'Underline',
				'Task list',
				'Clear formatting',
				'Image / Gallery',
				'Video',
				'Embed',
				'Table',
				'Font Color',
			])
		)
	})
})
