<template>
	<SettingsLayout
		:title="__(label)"
		:description="__('The members of each organisation, and their roles.')"
	>
		<template #header-actions>
			<Button
				v-if="!refused && !readOnly"
				variant="solid"
				data-testid="org-add"
				:label="__('Add Member')"
				@click="showDialog = true"
			/>
		</template>

		<div
			v-if="refused"
			data-testid="org-refusal"
			class="text-p-base text-ink-gray-6"
		>
			{{ __('You do not have an organisation role.') }}
		</div>
		<div
			v-else-if="loading"
			class="flex flex-1 items-center justify-center py-20"
		>
			<LoadingIndicator class="size-5 text-ink-gray-5" />
		</div>
		<div v-else data-testid="org-members-section">
			<section
				v-for="group in groups"
				:key="group.organisation"
				class="mb-8 last:mb-0"
			>
				<div
					class="mb-2 text-lg-semibold text-ink-gray-8"
					data-testid="org-group-header"
				>
					{{ group.organisation_name }}
				</div>
				<SettingsTable :columns="columns" :rows="group.rows" row-key="member" />
			</section>
		</div>

		<AddMemberDialog
			v-model:open="showDialog"
			:organisations="orgOptions"
			@added="load"
		/>
	</SettingsLayout>
</template>

<script setup lang="ts">
import { Button, LoadingIndicator, toast } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { computed, onMounted, ref } from 'vue'
import SettingsLayout from '@/components/Layouts/settings/desktop/SettingsLayout.vue'
import SettingsTable from '@/components/Layouts/settings/desktop/SettingsTable.vue'
import AddMemberDialog from '@/components/Settings/Organisation/AddMemberDialog.vue'
import {
	getMembers,
	groupMembersByOrganisation,
	isPermissionError,
	organisationOptions,
	orgMemberError,
	roleBadge,
	setActive,
	statusBadges,
} from '@/components/Settings/Organisation/organisation'
import type { OrgMemberRow } from '@/components/Settings/Organisation/organisation'
import type { SettingsListColumn } from '@/types'

// Settings > Organisation: the members of every organisation the caller
// administers, one table per organisation, with the two writes the desk
// otherwise owns — adding a person, and pausing a membership. A Supervisor
// reads the same list without the writes; a caller with no org role gets the
// refusal. Three files per page (config, section, dialog), like Members.

defineProps<{ label: string }>()

const loading = ref(false)
const refused = ref(false)
const readOnly = ref(false)
const rows = ref<OrgMemberRow[]>([])
// The member a toggle is in flight for, so its switch cannot be flipped
// again before the server has answered the first flip.
const toggling = ref<string | null>(null)
const showDialog = ref(false)

const groups = computed(() => groupMembersByOrganisation(rows.value))

// What the add dialog can file a member under: the orgs these rows name,
// which is the caller's administered orgs (a Moderator's: all of them).
const orgOptions = computed(() => organisationOptions(rows.value))

const load = async () => {
	loading.value = true
	try {
		const result = await getMembers()
		refused.value = false
		readOnly.value = Boolean(result.readonly)
		rows.value = result.members ?? []
	} catch (error) {
		if (isPermissionError(error)) {
			refused.value = true
			rows.value = []
		} else {
			toast.error(
				orgMemberError(
					error as FrappeResourceError,
					__('Could not load the members')
				)
			)
			console.error(error)
		}
	} finally {
		loading.value = false
	}
}

onMounted(load)

const toggleActive = async (row: OrgMemberRow, value: boolean) => {
	if (toggling.value) return
	toggling.value = row.member
	try {
		await setActive(row.organisation, row.member, value ? 1 : 0)
		toast.success(
			(value ? __('{0} activated') : __('{0} deactivated')).format(
				row.member_name
			)
		)
		// The list is the truth of the row, so it is re-read rather than
		// patched: a membership may carry a to_date the server just set.
		await load()
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not update the member')
			)
		)
	} finally {
		toggling.value = null
	}
}

// The write column exists only where writes exist: a Supervisor's list keeps
// the three read columns, so there is no toggle to reach for and fail.
const columns = computed<SettingsListColumn[]>(() => {
	const base: SettingsListColumn[] = [
		{
			key: 'member',
			label: __('Member'),
			type: 'stacked',
			primary: (row) => row.member_name,
			secondary: (row) => row.email,
		},
		{
			key: 'role',
			label: __('Role'),
			type: 'badge',
			badges: (row) => [roleBadge(row)],
		},
		{
			key: 'status',
			label: __('Status'),
			type: 'badge',
			badges: statusBadges,
		},
	]
	if (!readOnly.value) {
		base.push({
			key: 'active',
			label: __('Active'),
			type: 'switch',
			checked: (row) => Boolean(row.active),
			ariaLabel: (row) => __('Membership of {0}').format(row.member_name),
			disabled: (row) => toggling.value === row.member,
			onChange: (row, value) => toggleActive(row, value),
		})
	}
	return base
})
</script>
