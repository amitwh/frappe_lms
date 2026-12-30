import {
	AlignCenter,
	AlignLeft,
	AlignRight,
	Blockquote,
	Bold,
	BulletList,
	FontColor,
	FontHighlight,
	HeadingGroup,
	HorizontalRule,
	InlineCode,
	InsertIframe,
	InsertImage,
	InsertLink,
	InsertTable,
	InsertVideo,
	Italic,
	OrderedList,
	Redo,
	Separator,
	Strike,
	Undo,
	type MenuItem,
} from 'frappe-ui/editor'

export type RichTextToolbarPreset = 'full' | 'notes'

// Custom items call `__()` when built, never at module scope: the translation
// helper is only installed on window after main.js imports finish.
export function createUnderlineItem(): MenuItem {
	return {
		label: __('Underline'),
		icon: 'lucide-underline',
		action: (editor) => editor.chain().focus().toggleUnderline().run(),
		isActive: (editor) => Boolean(editor?.isActive?.('underline')),
		isAvailable: (editor) => Boolean(editor?.schema?.marks?.underline),
	}
}

export function createTaskListItem(): MenuItem {
	return {
		label: __('Task list'),
		icon: 'lucide-list-checks',
		action: (editor) => editor.chain().focus().toggleTaskList().run(),
		isActive: (editor) => Boolean(editor?.isActive?.('taskList')),
		isAvailable: (editor) => Boolean(editor?.schema?.nodes?.taskList),
	}
}

export function createClearFormattingItem(): MenuItem {
	return {
		label: __('Clear formatting'),
		icon: 'lucide-eraser',
		action: (editor) =>
			editor.chain().focus().unsetAllMarks().clearNodes().run(),
	}
}

export function buildFullToolbar(): MenuItem[] {
	return [
		HeadingGroup,
		Separator,
		Bold,
		Italic,
		createUnderlineItem(),
		Strike,
		InsertLink,
		FontColor,
		FontHighlight,
		Separator,
		BulletList,
		OrderedList,
		createTaskListItem(),
		Separator,
		AlignLeft,
		AlignCenter,
		AlignRight,
		Separator,
		InsertImage,
		InsertVideo,
		Blockquote,
		InlineCode,
		InsertIframe,
		Separator,
		HorizontalRule,
		InsertTable,
		Separator,
		createClearFormattingItem(),
		Undo,
		Redo,
	]
}

export function buildNotesToolbar(): MenuItem[] {
	return [
		HeadingGroup,
		Separator,
		Bold,
		Italic,
		createUnderlineItem(),
		Strike,
		FontColor,
		FontHighlight,
		Separator,
		BulletList,
		OrderedList,
		createTaskListItem(),
		Separator,
		Blockquote,
		InsertLink,
		InlineCode,
		Separator,
		createClearFormattingItem(),
		Undo,
		Redo,
	]
}
