<template>
	<Dialog v-model:open="open" :title="__('Add Member')" size="md">
		<div class="flex flex-col gap-4">
			<TabButtons
				v-model="mode"
				:options="modeOptions"
				:aria-label="__('Who is being added')"
			/>
			<FormControl
				v-if="mode === 'existing'"
				v-model="member"
				:label="__('Email')"
				type="email"
				placeholder="ada@example.com"
				required
				autocomplete="off"
			/>
			<template v-else>
				<FormControl
					v-model="fullName"
					:label="__('Full Name')"
					type="text"
					:placeholder="__('Ada Lovelace')"
					required
					autocomplete="off"
				/>
				<FormControl
					v-model="email"
					:label="__('Email')"
					type="email"
					placeholder="ada@example.com"
					required
					autocomplete="off"
				/>
			</template>
			<Select
				v-if="organisations.length > 1"
				v-model="organisation"
				:options="organisations"
				:aria-label="__('Organisation')"
			/>
			<FormControl
				v-model="role"
				type="select"
				:label="__('Role')"
				:options="addableRoleOptions()"
			/>
			<FormControl
				v-model="phone"
				:label="__('Phone number')"
				type="text"
				:placeholder="__('+91 98765 43210')"
				autocomplete="off"
			/>
			<ErrorMessage :message="error" />
		</div>
		<template #actions>
			<Button variant="subtle" :label="__('Cancel')" @click="open = false" />
			<Button
				variant="solid"
				data-testid="org-add-submit"
				:label="__('Add')"
				:loading="saving"
				@click="submit"
			/>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import {
	Button,
	Dialog,
	ErrorMessage,
	FormControl,
	Select,
	TabButtons,
	toast,
} from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { ref, watch } from 'vue'
import {
	addMember,
	addableRoleOptions,
	orgMemberError,
	type OrgRole,
} from '@/components/Settings/Organisation/organisation'
import type { SelectOption } from '@/types/settingsSchema'

/**
 * Settings > Organisation's add dialog: an existing user by email, or a new
 * person whose account, membership and welcome mail the server makes in one
 * step. The organisation comes fixed where the caller administers one, and
 * as a picker where they administer several; a Supervisor never gets here,
 * the section hides the button that opens it.
 */

const props = defineProps<{ organisations: SelectOption[] }>()

const emit = defineEmits<{ added: [] }>()

const open = defineModel<boolean>('open', { default: false })

const mode = ref<'existing' | 'new'>('existing')
const member = ref('')
const fullName = ref('')
const email = ref('')
const phone = ref('')
const role = ref<string>('Learner')
const organisation = ref('')
const error = ref('')
const saving = ref(false)

const modeOptions = [
	{ label: __('Existing user'), value: 'existing' },
	{ label: __('New person'), value: 'new' },
]

// Reopening starts a fresh submission, and the organisation defaults to the
// caller's only one where there is just the one to choose.
watch(open, (isOpen) => {
	if (!isOpen) return
	mode.value = 'existing'
	member.value = ''
	fullName.value = ''
	email.value = ''
	phone.value = ''
	role.value = 'Learner'
	error.value = ''
	organisation.value = props.organisations[0]?.value ?? ''
})

const address = (): string =>
	String(mode.value === 'existing' ? member.value : email.value).trim()

// Named here rather than left to the server, which answers one gap per round
// trip. Everything past the first still has to survive the server saying no.
const validate = (): string => {
	// Only reachable when the rows named no organisation at all — an admin of
	// an org that has no members yet — since a known one defaults on open and
	// the picker only shows when there are several to choose between.
	if (!organisation.value) return __('No organisation to add to.')
	if (!address()) return __('Email is required')
	if (mode.value === 'new' && !fullName.value.trim()) {
		return __('Full Name is required')
	}
	return ''
}

// The server answers in organisation ids; people read names.
const orgName = (value: string): string =>
	props.organisations.find((option) => option.value === value)?.label ?? value

const submit = async () => {
	if (saving.value) return
	const problem = validate()
	if (problem) {
		error.value = problem
		return
	}
	error.value = ''
	saving.value = true
	const isNew = mode.value === 'new'
	const name = isNew ? fullName.value.trim() : ''
	try {
		const result = await addMember({
			organisation: organisation.value,
			role: role.value as OrgRole,
			email: address(),
			...(isNew ? { full_name: name } : {}),
			// The server checks the number, so an unfilled field sends nothing
			// rather than an empty string to clear with.
			...(phone.value.trim() ? { phone: phone.value.trim() } : {}),
		})
		// A new person is named from the form; an existing one arrives as the
		// user the server filed them under.
		toast.success(
			__('{0} added to {1}').format(
				isNew ? name : result.member,
				orgName(result.organisation)
			)
		)
		emit('added')
		open.value = false
	} catch (err) {
		toast.error(
			orgMemberError(err as FrappeResourceError, __('Could not add the member'))
		)
		console.error(err)
	} finally {
		saving.value = false
	}
}
</script>
