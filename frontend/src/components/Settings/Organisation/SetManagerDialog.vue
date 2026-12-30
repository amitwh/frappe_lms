<template>
	<Dialog
		v-model:open="open"
		:title="__('Manager of {0}').format(memberName)"
		size="sm"
	>
		<div class="flex flex-col gap-3">
			<FormControl
				v-model="manager"
				type="select"
				:label="__('Line manager')"
				:options="options"
			/>
			<p class="text-p-sm text-ink-gray-6">
				{{
					__(
						'The manager sees this person’s progress, certificates and training record.'
					)
				}}
			</p>
		</div>
		<template #actions>
			<Button variant="subtle" :label="__('Cancel')" @click="open = false" />
			<Button
				variant="solid"
				:label="__('Save')"
				:loading="saving"
				@click="submit"
			/>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button, call, Dialog, FormControl, toast } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { orgMemberError } from '@/components/Settings/Organisation/organisation'

const props = defineProps<{
	organisation: string
	member: string
	memberName: string
	current: string | null
	/** Active members of the same organisation. */
	people: { member: string; member_name: string }[]
}>()

const emit = defineEmits<{ saved: [] }>()
const open = defineModel<boolean>('open', { default: false })
const manager = ref('')
const saving = ref(false)

const options = computed(() => [
	{ label: __('No manager'), value: '' },
	...props.people
		.filter((person) => person.member !== props.member)
		.map((person) => ({
			label: person.member_name || person.member,
			value: person.member,
		})),
])

watch(open, (isOpen) => {
	if (isOpen) manager.value = props.current ?? ''
})

const submit = async () => {
	saving.value = true
	try {
		await call('lms.lms.team.set_member_manager', {
			organisation: props.organisation,
			member: props.member,
			manager: manager.value,
		})
		toast.success(__('Saved'))
		emit('saved')
		open.value = false
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not save the manager')
			)
		)
		console.error(error)
	} finally {
		saving.value = false
	}
}
</script>
