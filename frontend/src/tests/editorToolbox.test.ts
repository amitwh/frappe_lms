import { describe, expect, it, vi } from 'vitest'
import { AI_BLOCK_KINDS } from '@/utils/aiLessonBlock'

vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
})

declare global {
	interface Window {
		__: (text: string) => string
	}
}
window.__ = (text: string): string => text

vi.mock('@/stores/settings', () => ({ useSettings: () => ({}) }))
vi.mock('@/stores/user', () => ({ usersStore: () => ({ userResource: {} }) }))

const { getEditorTools } = await import('@/utils')

type ToolEntry = { class?: any; inlineToolbar?: unknown } | any

const toolClass = (tools: Record<string, ToolEntry>, name: string) => {
	const entry = tools[name]
	return entry?.class ?? entry
}

describe('editor toolbox', () => {
	it('orders the insert menu logically, with new blocks in place', () => {
		const tools = getEditorTools() as Record<string, ToolEntry>
		// Upstream's AI lesson blocks sit ahead of these; their order is its own.
		const own = Object.keys(tools).filter(
			(name) => !(AI_BLOCK_KINDS as readonly string[]).includes(name),
		)
		expect(own.slice(0, 22)).toEqual([
			'markdown',
			'header',
			'list',
			'table',
			'divider',
			'quote',
			'callout',
			'toggle',
			'checklist',
			'narration',
			'flashcards',
			'hotspots',
			'image',
			'upload',
			'svgBlock',
			'codeBox',
			'embed',
			'quiz',
			'assignment',
			'program',
			'protected_video',
			'protected_document',
		])
	})

	it('registers the new block tools with non-empty titles and icons', () => {
		const tools = getEditorTools() as Record<string, ToolEntry>
		const expected: Record<string, string> = {
			divider: 'Divider',
			quote: 'Quote',
			toggle: 'Toggle',
			checklist: 'Checklist',
		}
		for (const [name, title] of Object.entries(expected)) {
			const classRef = toolClass(tools, name)
			expect(classRef).toBeDefined()
			expect(classRef.toolbox.title).toBe(title)
			expect(classRef.toolbox.icon).toBeTruthy()
		}
	})

	it('gives the markdown tool a translated Text title and an icon', () => {
		const original = globalThis.__
		globalThis.__ = ((text: string) => `T:${text}`) as typeof __
		try {
			const markdown = getEditorTools().markdown as ToolEntry
			expect(markdown.class.toolbox.title).toBe('T:Text')
			expect(markdown.class.toolbox.icon).toBeTruthy()
		} finally {
			globalThis.__ = original
		}
	})

	it('hides the paragraph tool from the toolbox but keeps it registered', () => {
		const tools = getEditorTools() as Record<string, any>
		expect(tools.paragraph).toBeDefined()
		expect(tools.paragraph.class.toolbox).toBeUndefined()
		expect(tools.paragraph.config).toEqual({ preserveBlank: true })
		expect(tools.paragraph.inlineToolbar).toEqual(tools.markdown.inlineToolbar)
	})

	it('keeps every existing tool and its config intact', () => {
		const uploadContext = { lesson: 'L-1' }
		const tools = getEditorTools(false, uploadContext) as Record<
			string,
			ToolEntry
		>
		for (const name of [
			'header',
			'list',
			'table',
			'upload',
			'svgBlock',
			'callout',
			'image',
			'codeBox',
			'embed',
			'quiz',
			'assignment',
			'program',
			'protected_video',
			'protected_document',
			'stub',
			'paragraph',
			'inlineCode',
			'bold',
			'underline',
			'strikeThrough',
			'superscript',
			'subscript',
			'alignLeft',
			'alignCenter',
			'alignRight',
			'copyBlock',
			'cutBlock',
			'pasteBlock',
		]) {
			expect(tools[name]).toBeDefined()
		}
		expect(tools.upload.config).toBe(uploadContext)
		expect(tools.svgBlock.config).toBe(uploadContext)
		expect(tools.list.config).toEqual({ defaultStyle: 'ordered' })
		expect(tools.codeBox.config).toEqual({ useDefaultTheme: 'dark' })
		expect(tools.embed.inlineToolbar).toBe(false)
	})
})
