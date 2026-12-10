import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import DocumentImportDialog from '@/components/DocumentImportDialog.vue'
import LessonForm from '@/pages/LessonForm.vue'
import { sanitizeEditorJs } from '@/utils'
import { parseStoredEditorJs } from '@/utils/lessonForm'

// The '@/utils' import chain reaches plyr, which reads matchMedia while the
// module loads — the same stub a11y-media.test.ts and svgBlock.test.ts open with.
vi.hoisted(() => {
	window.matchMedia ??= (() => ({
		matches: false,
		addEventListener: () => {},
		removeEventListener: () => {},
	})) as unknown as typeof window.matchMedia
})

const {
	callMock,
	toastMock,
	createDialogMock,
	createResourceMock,
	createdResources,
	editorRender,
	editorSave,
	closeMock,
} = vi.hoisted(() => {
	const createdResources: Record<string, unknown>[] = []
	return {
		callMock: vi.fn(),
		toastMock: { error: vi.fn(), success: vi.fn(), warning: vi.fn() },
		createDialogMock: vi.fn(),
		createResourceMock: vi.fn((options: { url: string }) => {
			const resource = {
				url: options.url,
				params: options.params,
				options,
				data: null,
				loading: false,
				submit: vi.fn().mockResolvedValue({}),
				reload: vi.fn(),
				promise: Promise.resolve(null),
			}
			createdResources.push(resource)
			return resource
		}),
		createdResources,
		editorRender: vi.fn().mockResolvedValue(undefined),
		editorSave: vi.fn(),
		closeMock: vi.fn(),
	}
})

// Fully stubbed, NewMemberModal.test.ts style: the stubs mirror the real
// components' contract (v-model:open Dialog with footer actions, v-model
// inputs, a FileUploader that hands back an uploaded file) without pulling
// frappe-ui's whole barrel into every mount.
vi.mock('frappe-ui', () => ({
	Dialog: {
		name: 'DialogStub',
		props: ['open', 'title', 'message', 'actions'],
		setup() {
			return { closeMock }
		},
		template: `
			<div v-if="open" data-testid="dialog">
				<div data-testid="dialog-title">{{ title }}</div>
				<div v-if="message" data-testid="dialog-message">{{ message }}</div>
				<slot />
				<button
					v-for="a in actions"
					:key="a.label"
					:data-testid="'action-' + a.label"
					:disabled="Boolean(a.disabled)"
					@click="a.onClick({ close: closeMock })"
				>{{ a.label }}</button>
			</div>
		`,
	},
	Button: {
		name: 'ButtonStub',
		props: ['label', 'disabled', 'variant', 'loading'],
		emits: ['click'],
		template: `<button :disabled="disabled" @click="$emit('click')"><slot name="prefix" /><slot>{{ label }}</slot></button>`,
	},
	FormControl: {
		props: ['modelValue', 'label', 'type', 'description', 'variant'],
		template: '<input />',
	},
	Tooltip: { template: '<span><slot /></span>' },
	Badge: { template: '<span><slot /></span>' },
	Switch: { template: '<button />' },
	ErrorMessage: {
		props: ['message'],
		template: '<div data-testid="upload-error">{{ message }}</div>',
	},
	Textarea: {
		name: 'TextareaStub',
		props: ['modelValue', 'label', 'placeholder', 'rows', 'disabled'],
		emits: ['update:modelValue'],
		template: `<textarea data-testid="html-source" :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
	},
	// Options-API provide/inject: no imports may be referenced from a vi.mock
	// factory, so the Radio stub reaches its group through injected options.
	RadioGroup: {
		name: 'RadioGroupStub',
		props: ['modelValue', 'label'],
		emits: ['update:modelValue'],
		provide() {
			return {
				modeGroupUpdate: (value: string) =>
					this.$emit('update:modelValue', value),
			}
		},
		template: `<div data-testid="mode-group"><slot /></div>`,
	},
	Radio: {
		name: 'RadioStub',
		props: ['value', 'label'],
		inject: { modeGroupUpdate: { default: null } },
		methods: {
			choose() {
				this.modeGroupUpdate?.(this.value)
			},
		},
		template: `<button type="button" :data-testid="'mode-' + value" @click="choose">{{ label }}</button>`,
	},
	FileUploader: {
		name: 'FileUploaderStub',
		props: ['fileTypes', 'private', 'validateFile'],
		emits: ['success'],
		// A real upload lands on the server and hands the File doc back; the
		// click here hands back what the dialog consumes from it.
		template: `<button type="button" data-testid="pick-docx" @click="$emit('success', { file_url: '/private/files/spec.docx', file_name: 'spec.docx' })">choose docx</button>`,
	},
	call: callMock,
	createResource: createResourceMock,
	toast: toastMock,
}))

vi.mock('@/components/BlockEditor.vue', () => ({
	default: {
		name: 'BlockEditorStub',
		template: '<div class="block-editor-stub" />',
		methods: {
			isReady: () => Promise.resolve(),
			render: editorRender,
			save: editorSave,
			focus: () => {},
		},
	},
}))

vi.mock('@/utils/dialogs', () => ({
	createDialog: createDialogMock,
	isDialogOpen: () => false,
}))

vi.mock('@/composables/useKeyboardShortcuts', () => ({
	useKeyboardShortcuts: () => ({ stop: () => {} }),
	saveShortcut: (action: unknown) => ({ keys: 's', action }),
}))

vi.mock('@/utils/blockMount', () => ({
	mountBlock: vi.fn(() => ({ unmount: vi.fn() })),
	mountPreview: vi.fn(() => ({ unmount: vi.fn() })),
	ASSESSMENT_BLOCK_SELECTOR: '[data-assessment]',
}))

vi.mock('@framework/ui/telemetry/index', () => ({
	useTelemetry: () => ({ capture: vi.fn() }),
}))

vi.mock('@framework/ui/components/Onboarding/index', () => ({
	useOnboarding: () => ({ updateOnboardingStep: vi.fn() }),
}))

enableAutoUnmount(afterEach)

// What the server's document_to_blocks returns: the EditorJS envelope string.
const IMPORTED_CONTENT = JSON.stringify({
	time: 1733800000000,
	version: '2.8.0',
	blocks: [{ type: 'paragraph', data: { text: 'Imported paragraph' } }],
})

const IMPORT_BUTTON = '[data-testid="action-Import"]'

const mountDialog = async (props: Record<string, unknown> = {}) => {
	const wrapper = mount(DocumentImportDialog, {
		props: { chapter: 'chapter-1', ...props },
		// `__` is a bare global in scripts but resolves off the instance in
		// templates, so a mock is needed here on top of the stubGlobal.
		global: { mocks: { __: (s: string) => s } },
	})
	// The dialog opens itself one tick after mount.
	await flushPromises()
	return wrapper
}

const pasteAndImport = async (wrapper: ReturnType<typeof mount>) => {
	await wrapper
		.find('[data-testid="html-source"]')
		.setValue('<p>Hello lesson</p>')
	await wrapper.find(IMPORT_BUTTON).trigger('click')
	await flushPromises()
}

describe('DocumentImportDialog', () => {
	beforeEach(() => {
		callMock.mockReset()
		callMock.mockResolvedValue({ content: IMPORTED_CONTENT })
		toastMock.error.mockClear()
		closeMock.mockClear()
	})

	it('swaps the textarea and the uploader views when the mode changes', async () => {
		const wrapper = await mountDialog()
		expect(wrapper.find('[data-testid="html-source"]').exists()).toBe(true)
		expect(wrapper.find('[data-testid="pick-docx"]').exists()).toBe(false)

		await wrapper.find('[data-testid="mode-docx"]').trigger('click')
		expect(wrapper.find('[data-testid="html-source"]').exists()).toBe(false)
		expect(wrapper.find('[data-testid="pick-docx"]').exists()).toBe(true)

		await wrapper.find('[data-testid="mode-html"]').trigger('click')
		expect(wrapper.find('[data-testid="html-source"]').exists()).toBe(true)
		expect(wrapper.find('[data-testid="pick-docx"]').exists()).toBe(false)
	})

	it('posts the pasted html and emits imported with the returned content', async () => {
		const wrapper = await mountDialog()
		await pasteAndImport(wrapper)

		expect(callMock).toHaveBeenCalledTimes(1)
		expect(callMock).toHaveBeenCalledWith(
			'lms.lms.api_authoring.document_to_blocks',
			{
				chapter: 'chapter-1',
				source_format: 'html',
				source: '<p>Hello lesson</p>',
			}
		)
		expect(wrapper.emitted('imported')).toEqual([[IMPORTED_CONTENT]])
		expect(wrapper.emitted('close')).toBeTruthy()
	})

	it('posts the uploaded docx url and emits imported', async () => {
		const wrapper = await mountDialog()
		await wrapper.find('[data-testid="mode-docx"]').trigger('click')
		// The stubbed uploader "uploads" and hands back the File doc.
		await wrapper.find('[data-testid="pick-docx"]').trigger('click')
		await wrapper.find(IMPORT_BUTTON).trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledTimes(1)
		expect(callMock).toHaveBeenCalledWith(
			'lms.lms.api_authoring.document_to_blocks',
			{
				chapter: 'chapter-1',
				source_format: 'docx',
				file_url: '/private/files/spec.docx',
			}
		)
		expect(wrapper.emitted('imported')).toEqual([[IMPORTED_CONTENT]])
	})

	it('passes the lesson through when one is being edited', async () => {
		const wrapper = await mountDialog({ lesson: 'lesson-1' })
		await pasteAndImport(wrapper)

		expect(callMock).toHaveBeenCalledWith(
			'lms.lms.api_authoring.document_to_blocks',
			{
				chapter: 'chapter-1',
				source_format: 'html',
				source: '<p>Hello lesson</p>',
				lesson: 'lesson-1',
			}
		)
	})

	it('makes zero save, set_value or insert calls across the full flow', async () => {
		const wrapper = await mountDialog()
		// The paste flow...
		await pasteAndImport(wrapper)
		// ...and the docx flow in a fresh dialog.
		const wrapper2 = await mountDialog()
		await wrapper2.find('[data-testid="mode-docx"]').trigger('click')
		await wrapper2.find('[data-testid="pick-docx"]').trigger('click')
		await wrapper2.find(IMPORT_BUTTON).trigger('click')
		await flushPromises()

		expect(callMock.mock.calls.length).toBeGreaterThanOrEqual(2)
		for (const [url] of callMock.mock.calls) {
			expect(url).toBe('lms.lms.api_authoring.document_to_blocks')
			expect(String(url)).not.toContain('frappe.client.')
		}
		expect(
			callMock.mock.calls.some(([url]) => String(url).includes('insert'))
		).toBe(false)
		expect(
			callMock.mock.calls.some(([url]) => String(url).includes('set_value'))
		).toBe(false)
	})

	it('surfaces a server error as a toast and stays open', async () => {
		callMock.mockRejectedValueOnce({ messages: ['Invalid chapter.'] })
		const wrapper = await mountDialog()
		await pasteAndImport(wrapper)

		expect(toastMock.error).toHaveBeenCalledWith('Invalid chapter.')
		expect(wrapper.emitted('imported')).toBeFalsy()
		expect(wrapper.emitted('close')).toBeFalsy()
	})

	it('keeps Import disabled until the mode input is filled', async () => {
		const wrapper = await mountDialog()
		expect(wrapper.find(IMPORT_BUTTON).attributes('disabled')).toBeDefined()

		await wrapper
			.find('[data-testid="html-source"]')
			.setValue('<p>Hello lesson</p>')
		expect(wrapper.find(IMPORT_BUTTON).attributes('disabled')).toBeUndefined()

		// The docx mode has its own gate: no file chosen yet.
		await wrapper.find('[data-testid="mode-docx"]').trigger('click')
		expect(wrapper.find(IMPORT_BUTTON).attributes('disabled')).toBeDefined()

		await wrapper.find('[data-testid="pick-docx"]').trigger('click')
		expect(wrapper.find(IMPORT_BUTTON).attributes('disabled')).toBeUndefined()
	})
})

describe('LessonForm import wiring', () => {
	const EXISTING_CONTENT = JSON.stringify({
		time: 1733700000000,
		version: '2.8.0',
		blocks: [{ type: 'markdown', data: { code: '## Existing heading' } }],
	})

	const mountForm = async () => {
		const wrapper = mount(LessonForm, {
			props: {
				courseName: 'course-1',
				chapterNumber: '1',
				lessonNumber: '1',
			},
			global: {
				provide: { $user: { data: { is_moderator: true } } },
				mocks: { __: (s: string) => s },
				stubs: { BottomSheet: true, SwitchRow: true },
			},
		})
		await flushPromises()
		return wrapper
	}

	const loadLesson = async (
		wrapper: Awaited<ReturnType<typeof mountForm>>,
		lesson: Record<string, unknown>
	) => {
		const data = { chapter: { name: 'chapter-1' }, lesson }
		// createdResources only holds this mount's resources, so the options
		// ride on the resource (mock.calls would leak the previous test's).
		const resource = createdResources.find(
			(r) => r.url === 'lms.lms.utils.get_lesson_creation_details'
		)
		expect(resource).toBeTruthy()
		// The real resource assigns .data before onSuccess runs.
		resource.data = data
		resource.options.onSuccess(data)
		await flushPromises()
		await nextTick()
	}

	const openImportDialog = async (
		wrapper: Awaited<ReturnType<typeof mountForm>>
	) => {
		const button = wrapper
			.findAll('button')
			.find((b) => b.text().includes('Import from document'))
		expect(button).toBeTruthy()
		await button.trigger('click')
		await flushPromises()
		const dialog = wrapper.findComponent(DocumentImportDialog)
		expect(dialog.exists()).toBe(true)
		return dialog
	}

	const importViaDialog = async (
		wrapper: Awaited<ReturnType<typeof mountForm>>
	) => {
		const dialog = await openImportDialog(wrapper)
		dialog.vm.$emit('imported', IMPORTED_CONTENT)
		await flushPromises()
		await nextTick()
	}

	const expectNoClientWrites = () => {
		for (const url of ['frappe.client.set_value', 'frappe.client.insert']) {
			const resource = createdResources.find((r) => r.url === url)
			expect(resource).toBeTruthy()
			expect(resource.submit).not.toHaveBeenCalled()
		}
	}

	beforeEach(() => {
		editorRender.mockClear()
		editorSave.mockReset()
		editorSave.mockResolvedValue({
			blocks: [{ type: 'paragraph', data: { text: '' } }],
		})
		createDialogMock.mockClear()
		closeMock.mockClear()
		callMock.mockReset()
		callMock.mockResolvedValue({ content: IMPORTED_CONTENT })
		createdResources.length = 0
	})

	it('renders imported blocks through the shared path and marks the form dirty', async () => {
		const wrapper = await mountForm()
		// An empty lesson: no stored content, nothing on screen.
		await loadLesson(wrapper, {
			name: 'lesson-1',
			title: 'Draft lesson',
			content: '',
			body: '',
		})
		expect(wrapper.vm.isDirty).toBe(false)

		await importViaDialog(wrapper)

		const expected = sanitizeEditorJs(parseStoredEditorJs(IMPORTED_CONTENT))
		expect(editorRender).toHaveBeenLastCalledWith(expected)
		expect(wrapper.vm.isDirty).toBe(true)
		// The import path is dry: the autosave is the only writer.
		expectNoClientWrites()
	})

	it('asks before replacing an editor that already holds content', async () => {
		const wrapper = await mountForm()
		await loadLesson(wrapper, {
			name: 'lesson-1',
			title: 'Existing lesson',
			content: EXISTING_CONTENT,
			body: '',
		})

		await importViaDialog(wrapper)

		// Nothing rendered yet: the confirm stands between.
		expect(createDialogMock).toHaveBeenCalledTimes(1)
		const confirm = createDialogMock.mock.calls[0][0]
		expect(confirm.message).toBe('This replaces the current lesson content.')
		const expected = sanitizeEditorJs(parseStoredEditorJs(IMPORTED_CONTENT))
		expect(editorRender).not.toHaveBeenCalledWith(expected)

		const cancel = confirm.actions.find((a) => a.label === 'Cancel')
		cancel.onClick({ close: closeMock })
		expect(closeMock).toHaveBeenCalled()
		expect(editorRender).not.toHaveBeenCalledWith(expected)
		expect(wrapper.vm.isDirty).toBe(false)

		const replace = confirm.actions.find((a) => a.label === 'Replace')
		replace.onClick({ close: closeMock })
		await flushPromises()
		expect(editorRender).toHaveBeenLastCalledWith(expected)
		expect(wrapper.vm.isDirty).toBe(true)
		expectNoClientWrites()
	})

	it('applies directly when the editor is empty, without a confirm', async () => {
		const wrapper = await mountForm()
		await loadLesson(wrapper, {
			name: 'lesson-1',
			title: 'Fresh lesson',
			content: '',
			body: '',
		})

		await importViaDialog(wrapper)

		expect(createDialogMock).not.toHaveBeenCalled()
		const expected = sanitizeEditorJs(parseStoredEditorJs(IMPORTED_CONTENT))
		expect(editorRender).toHaveBeenLastCalledWith(expected)
	})
})
