<template>
	<Dialog
		v-model:open="open"
		:title="__('Phone number for {0}').format(memberName)"
		size="sm"
	>
		<div class="flex flex-col gap-4">
			<FormControl
				v-model="phone"
				:label="__('Phone number')"
				type="text"
				:placeholder="__('+91 98765 43210')"
				autocomplete="off"
			/>
			<p class="text-p-sm text-ink-gray-6">
				{{
					__(
						'6 to 15 digits; spaces, dashes and brackets are dropped. Left empty, the number is removed.'
					)
				}}
			</p>
		</div>
		<template #actions>
			<Button variant="subtle" :label="__('Cancel')" @click="open = false" />
			<Button
				variant="solid"
				data-testid="org-phone-save"
				:label="__('Save')"
				:loading="saving"
				@click="submit"
			/>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { Button, Dialog, FormControl, toast } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { ref, watch } from 'vue'
import {
	orgMemberError,
	setMemberPhone,
} from '@/components/Settings/Organisation/organisation'

/**
 * Settings > Organisation's phone dialog: the number a member's sign-in link
 * goes over WhatsApp with. One field; saving an empty one clears the number
 * the account carries. The server owns the rule, so a number it refuses comes
 * back as its own message and the dialog stays open to be corrected.
 */

const props = defineProps<{
	organisation: string
	member: string
	memberName: string
	/** The number the member carries now, shown to be edited. */
	phone: string | null
}>()

const emit = defineEmits<{ saved: [] }>()

const open = defineModel<boolean>('open', { default: false })

const phone = ref('')
const saving = ref(false)

// Reopening starts from the number the row carries, so editing continues
// from what is on the account rather than the last edit.
watch(open, (isOpen) => {
	if (!isOpen) return
	phone.value = props.phone ?? ''
	saving.value = false
})

const submit = async () => {
	if (saving.value) return
	saving.value = true
	try {
		const result = await setMemberPhone(
			props.organisation,
			props.member,
			phone.value.trim()
		)
		toast.success(
			result.mobile_no ? __('Phone number saved') : __('Phone number removed')
		)
		emit('saved')
		open.value = false
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not save the phone number')
			)
		)
		console.error(error)
	} finally {
		saving.value = false
	}
}
</script>
