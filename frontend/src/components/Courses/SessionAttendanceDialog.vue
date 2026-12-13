<template>
	<Dialog
		v-model:open="open"
		:title="__('Attendance: {0}').format(session?.title || '')"
		size="2xl"
	>
		<template #default>
			<div class="flex min-h-0 flex-col gap-3">
				<p class="text-p-sm text-ink-gray-6">
					{{ sessionDate }} ·
					{{ __('Mark the learners who attended this session.') }}
				</p>
				<div
					v-if="loading"
					class="flex items-center justify-center py-12 text-ink-gray-6"
				>
					<LoadingIndicator class="size-5" />
				</div>
				<div v-else class="max-h-[50vh] overflow-y-auto">
					<div
						v-for="row in rows"
						:key="row.member"
						class="flex items-center justify-between gap-4 border-b border-outline-gray-1 py-2 last:border-0"
						data-testid="attendance-row"
					>
						<span class="min-w-0 flex-1 truncate text-p-sm text-ink-gray-8">
							{{ row.member_name }}
						</span>
						<FormControl
							v-model="row.status"
							type="select"
							:options="statusOptions"
							class="w-40"
						/>
					</div>
				</div>
			</div>
		</template>
		<template #actions="{ close }">
			<div class="flex justify-end pb-5">
				<Button
					variant="solid"
					:loading="saving"
					:disabled="loading || !rows.length"
					data-testid="attendance-save"
					@click="save(close)"
				>
					{{ __('Save attendance') }}
				</Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
	Button,
	call,
	Dialog,
	FormControl,
	LoadingIndicator,
	toast,
} from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'

const props = defineProps<{
	course: string
	session: { session_id: string; title: string; date?: string } | null
}>()
const open = defineModel<boolean>('open', { default: false })

const loading = ref(false)
const saving = ref(false)
const rows = ref<{ member: string; member_name: string; status: string }[]>([])
const statuses = ref<string[]>(['Present', 'Absent', 'Late', 'Excused'])

const statusOptions = computed(() => [
	{ label: __('Not marked'), value: '' },
	...statuses.value.map((status) => ({ label: __(status), value: status })),
])

// A date from the server can arrive as YYYY-MM-DD; show it the way the rest of
// the app does.
const sessionDate = computed(() => {
	const value = props.session?.date
	if (!value) return ''
	const [year, month, day] = String(value).split('-')
	return `${day}/${month}/${year}`
})

watch(open, (isOpen) => {
	if (!isOpen || !props.session) return
	load()
})

const load = async () => {
	loading.value = true
	rows.value = []
	try {
		const data = await call(
			'lms.lms.session_attendance.get_session_attendance',
			{
				course: props.course,
				session_id: props.session?.session_id,
			}
		)
		rows.value = data.rows ?? []
		statuses.value = data.statuses ?? statuses.value
	} catch (error) {
		toast.error(
			(error as FrappeResourceError).message ||
				__('Could not load the attendance')
		)
	} finally {
		loading.value = false
	}
}

const save = async (close: () => void) => {
	if (saving.value || !props.session) return
	const marked = rows.value.filter((row) => row.status)
	saving.value = true
	try {
		const result = await call(
			'lms.lms.session_attendance.mark_session_attendance',
			{
				course: props.course,
				session_id: props.session.session_id,
				rows: marked.map((row) => ({
					member: row.member,
					status: row.status,
				})),
			}
		)
		toast.success(__('Attendance saved for {0} learners').format(result.saved))
		close()
		open.value = false
	} catch (error) {
		toast.error(
			(error as FrappeResourceError).message ||
				__('Could not save the attendance')
		)
	} finally {
		saving.value = false
	}
}
</script>
