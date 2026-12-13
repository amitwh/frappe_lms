<template>
	<section v-if="doc" class="space-y-4" data-testid="course-sessions">
		<div class="flex items-center justify-between gap-3">
			<div>
				<div class="text-base-semibold text-ink-gray-9">
					{{ __('Sessions') }}
				</div>
				<p class="mt-1 text-p-sm text-ink-gray-6">
					{{
						__(
							'Learners are reminded by email, and on WhatsApp where the channel is on, the evening before and the morning of each session. Times are IST.'
						)
					}}
				</p>
			</div>
			<Button variant="subtle" @click="addSession">
				<template #prefix>
					<span class="lucide-plus size-4" aria-hidden="true" />
				</template>
				{{ __('Add session') }}
			</Button>
		</div>

		<div
			v-if="!rows.length"
			class="rounded-4 border border-dashed border-outline-gray-2 px-4 py-6 text-center text-p-sm text-ink-gray-6"
		>
			{{ __('No sessions yet.') }}
		</div>

		<div v-else class="space-y-3">
			<div
				v-for="(row, index) in rows"
				:key="index"
				class="grid grid-cols-1 gap-3 rounded-4 border border-outline-gray-2 p-3 md:grid-cols-6"
				data-testid="course-session-row"
			>
				<FormControl
					v-model="row.session_date"
					type="date"
					:label="__('Date')"
					variant="outline"
					@input="markDirty()"
				/>
				<FormControl
					v-model="row.start_time"
					type="time"
					:label="__('Start')"
					variant="outline"
					@input="markDirty()"
				/>
				<FormControl
					v-model="row.end_time"
					type="time"
					:label="__('End')"
					variant="outline"
					@input="markDirty()"
				/>
				<FormControl
					v-model="row.title"
					:label="__('Title')"
					variant="outline"
					:required="true"
					@input="markDirty()"
				/>
				<FormControl
					v-model="row.code"
					:label="__('Code')"
					variant="outline"
					@input="markDirty()"
				/>
				<div class="flex items-end gap-2">
					<FormControl
						v-model="row.mode"
						type="select"
						:label="__('Mode')"
						:options="modeOptions"
						variant="outline"
						@update:modelValue="markDirty()"
					/>
					<Button
						v-if="row.session_id"
						variant="ghost"
						:aria-label="__('Attendance')"
						:tooltip="__('Attendance')"
						@click="openAttendance(row)"
					>
						<template #icon>
							<span class="lucide-clipboard-list size-4" aria-hidden="true" />
						</template>
					</Button>
					<Button
						variant="ghost"
						:aria-label="__('Remove session')"
						@click="removeSession(index)"
					>
						<template #icon>
							<span class="lucide-trash-2 size-4" aria-hidden="true" />
						</template>
					</Button>
				</div>
				<FormControl
					v-model="row.venue"
					:label="__('Venue or meeting link')"
					variant="outline"
					@input="markDirty()"
				/>
				<Link
					v-model="row.lesson"
					doctype="Course Lesson"
					:label="__('Lesson')"
					:placeholder="__('Optional')"
					:filters="{ course: doc.name }"
					variant="outline"
					@update:modelValue="markDirty()"
				/>
			</div>
		</div>

		<SessionAttendanceDialog
			v-if="doc"
			v-model:open="attendanceOpen"
			:course="doc.name"
			:session="attendanceSession"
		/>

		<div class="grid grid-cols-1 gap-3 md:grid-cols-2">
			<FormControl
				v-model="doc.session_reminder_evening"
				type="time"
				:label="__('Evening reminder (for the next day)')"
				variant="outline"
				@input="markDirty()"
			/>
			<FormControl
				v-model="doc.session_reminder_morning"
				type="time"
				:label="__('Morning reminder (for that day)')"
				variant="outline"
				@input="markDirty()"
			/>
		</div>
	</section>
</template>

<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { Button, FormControl } from 'frappe-ui'
import Link from '@/components/Controls/Link.vue'
import SessionAttendanceDialog from '@/components/Courses/SessionAttendanceDialog.vue'
import type { CourseFormContext } from '@/types'

const { resource, markDirty } = inject<CourseFormContext>('courseForm')!
const dayjs = inject<() => { format: (pattern: string) => string }>('$dayjs')!

const doc = computed(() => resource.doc as any)
const rows = computed<any[]>(() => doc.value?.sessions ?? [])

const modeOptions = [
	{ label: __('Online'), value: 'Online' },
	{ label: __('Offline'), value: 'Offline' },
]

const addSession = () => {
	if (!doc.value) return
	if (!Array.isArray(doc.value.sessions)) doc.value.sessions = []
	doc.value.sessions.push({
		doctype: 'LMS Course Session',
		session_date: dayjs().format('YYYY-MM-DD'),
		start_time: '',
		end_time: '',
		title: __('New session'),
		code: '',
		mode: 'Online',
		venue: '',
		lesson: '',
	})
	markDirty()
}

const attendanceOpen = ref(false)
const attendanceSession = ref<{
	session_id: string
	title: string
	date?: string
} | null>(null)

const openAttendance = (row: any) => {
	attendanceSession.value = {
		session_id: row.session_id,
		title: row.title,
		date: row.session_date,
	}
	attendanceOpen.value = true
}

const removeSession = (index: number) => {
	rows.value.splice(index, 1)
	markDirty()
}
</script>
