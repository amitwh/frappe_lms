<template>
	<div v-if="user && offlineSupported()" class="space-y-1">
		<Button
			variant="subtle"
			size="md"
			class="w-full"
			:loading="saving"
			@click="save"
		>
			<template #prefix>
				<span class="lucide-download size-4" />
			</template>
			{{ label }}
		</Button>
		<p v-if="savedAt" class="text-p-xs text-ink-gray-6">
			{{
				__(
					'Saved on this device. Protected videos, and timed or limited quizzes, need a connection.'
				)
			}}
			<button type="button" class="underline" @click="remove">
				{{ __('Remove saved courses') }}
			</button>
		</p>
	</div>
</template>

<script setup lang="ts">
import { computed, inject, ref } from 'vue'
import { Button, toast } from 'frappe-ui'
import { offlineSupported } from '@/offline/worker'
import { forgetCourses, saveCourse, savedCourses } from '@/offline/savedCourses'

const props = defineProps<{ course: string }>()

const user = inject<{ data?: { name?: string } | null }>('$user', {
	data: null,
}).data?.name
const saving = ref(false)
const percent = ref(0)
const savedAt = ref(user ? savedCourses(user)[props.course] : undefined)

const label = computed(() => {
	if (saving.value) return __('Saving {0}%').format(percent.value)
	return savedAt.value ? __('Update saved copy') : __('Save for offline')
})

const save = async () => {
	saving.value = true
	percent.value = 0
	try {
		const { failed } = await saveCourse(props.course, user!, (done, total) => {
			percent.value = Math.floor((done / total) * 100)
		})
		savedAt.value = savedCourses(user!)[props.course]
		if (failed)
			toast.warning(
				__('Saved, but {0} files could not be fetched.').format(failed)
			)
		else toast.success(__('Course saved for offline use'))
	} catch (error) {
		toast.error((error as Error).message)
	} finally {
		saving.value = false
	}
}

const remove = async () => {
	await forgetCourses(user!)
	savedAt.value = undefined
}
</script>
