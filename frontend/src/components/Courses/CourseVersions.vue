<template>
	<div class="flex flex-col gap-3">
		<p class="text-p-sm text-ink-gray-6">
			{{
				__(
					'Each completion records the version in force. Publish one after changing what the course teaches.'
				)
			}}
		</p>
		<p v-if="versions" class="text-p-base text-ink-gray-8">
			{{ __('Current version: {0}').format(versions.current) }}
		</p>
		<div class="flex flex-wrap items-end gap-2">
			<FormControl
				v-model="note"
				class="min-w-48 flex-1"
				:label="__('What changed')"
			/>
			<Button
				variant="solid"
				:loading="saving"
				:disabled="!note.trim()"
				@click="publish"
			>
				{{ __('Publish new version') }}
			</Button>
		</div>
		<ul v-if="versions?.history.length" class="divide-y text-p-sm">
			<li
				v-for="item in versions.history"
				:key="item.name"
				class="flex flex-wrap items-center justify-between gap-2 py-2"
				data-testid="course-version"
			>
				<span>
					{{ __('Version {0}').format(item.version) }} ·
					{{ formatDate(item.released_on) }}
					<span v-if="item.note"> · {{ item.note }}</span>
				</span>
				<Button variant="ghost" @click="download(item.version)">
					{{ __('Download lessons') }}
				</Button>
			</li>
		</ul>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Button, call, FormControl, toast } from 'frappe-ui'
import { formatDate } from '@/utils/recordFormat'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps<{ course: string }>()

type Version = {
	name: string
	version: number
	released_on: string
	note?: string
}

const versions = ref<{ current: number; history: Version[] } | null>(null)
const note = ref('')
const saving = ref(false)

const load = async () => {
	try {
		versions.value = await call('lms.lms.course_versions.get_versions', {
			course: props.course,
		})
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	}
}

const publish = async () => {
	saving.value = true
	try {
		await call('lms.lms.course_versions.publish_version', {
			course: props.course,
			note: note.value,
		})
		note.value = ''
		await load()
		toast.success(__('New version published'))
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	} finally {
		saving.value = false
	}
}

const download = async (version: number) => {
	try {
		const lessons = await call('lms.lms.course_versions.get_version_lessons', {
			course: props.course,
			version,
		})
		const link = document.createElement('a')
		link.href = URL.createObjectURL(
			new Blob([JSON.stringify(lessons, null, 2)], {
				type: 'application/json',
			})
		)
		link.download = `${props.course}-version-${version}.json`
		link.click()
		URL.revokeObjectURL(link.href)
	} catch (error) {
		toast.error(resourceErrorMessage(error))
	}
}

onMounted(load)
</script>
