<template>
	<SettingsLayout
		:title="__(label)"
		:description="__('The members of each organisation, and their roles.')"
	>
		<template #header-actions>
			<Button
				v-if="!refused"
				variant="subtle"
				data-testid="org-never-toggle"
				:aria-pressed="neverOnly"
				:label="__('Never signed in: {0}').format(neverCount)"
				@click="neverOnly = !neverOnly"
			/>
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
			<div
				v-if="neverOnly && !groups.length"
				data-testid="org-all-signed-in"
				class="text-p-base text-ink-gray-6"
			>
				{{ __('Everyone has signed in.') }}
			</div>
			<template v-else>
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
					<SettingsTable
						:columns="columns"
						:rows="group.rows"
						row-key="member"
					/>
				</section>
			</template>
		</div>

		<AddMemberDialog
			v-model:open="showDialog"
			:organisations="orgOptions"
			@added="load"
		/>

		<SetManagerDialog
			v-model:open="managerDialog"
			:organisation="managerRow?.organisation ?? ''"
			:member="managerRow?.member ?? ''"
			:member-name="managerRow?.member_name ?? ''"
			:current="managerRow?.manager ?? null"
			:people="colleagues"
			@saved="load"
		/>

		<SetPhoneDialog
			v-model:open="phoneDialog"
			:organisation="phoneRow?.organisation ?? ''"
			:member="phoneRow?.member ?? ''"
			:member-name="phoneRow?.member_name ?? ''"
			:phone="phoneRow?.mobile_no ?? null"
			@saved="load"
		/>

		<!-- WhatsApp is opened by the person at the browser: the backend hands
		over a wa.me URL with the fresh sign-in link typed in, nothing is sent
		from here. Issuing the link retires any earlier one, so the
		confirmation says so before the call goes out. -->
		<Dialog
			v-model:open="whatsappDialog"
			:title="__('Send link on WhatsApp')"
			size="sm"
		>
			<p class="text-p-base text-ink-gray-6">
				{{
					__(
						'This issues a fresh sign-in link and opens WhatsApp with the message typed in. A link sent earlier stops working.'
					)
				}}
			</p>
			<template #actions>
				<Button
					variant="subtle"
					:label="__('Cancel')"
					@click="whatsappDialog = false"
				/>
				<Button
					variant="solid"
					data-testid="org-whatsapp-open"
					:label="__('Open WhatsApp')"
					:loading="whatsappOpening"
					@click="openWhatsapp()"
				/>
			</template>
		</Dialog>

		<!-- Where the browser refuses the automatic copy, the link is shown
		instead of lost: the admin copies it by hand. -->
		<Dialog
			v-model:open="linkDialog"
			:title="__('Sign-in link for {0}').format(linkFallback.name)"
			size="sm"
		>
			<div class="flex flex-col gap-3">
				<p class="text-p-base text-ink-gray-6">
					{{
						__(
							'Your browser did not let the page copy automatically. Copy the link below and send it to {0}.'
						).format(linkFallback.name)
					}}
				</p>
				<input
					ref="linkInput"
					readonly
					class="w-full rounded border border-outline-gray-2 bg-surface-gray-2 px-3 py-2 text-p-sm text-ink-gray-8"
					:value="linkFallback.link"
					@click="selectLinkText"
				/>
			</div>
			<template #actions>
				<Button
					variant="subtle"
					:label="__('Close')"
					@click="linkDialog = false"
				/>
			</template>
		</Dialog>
	</SettingsLayout>
</template>

<script setup lang="ts">
import { Button, Dialog, LoadingIndicator, toast } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import SettingsLayout from '@/components/Layouts/settings/desktop/SettingsLayout.vue'
import SettingsTable from '@/components/Layouts/settings/desktop/SettingsTable.vue'
import AddMemberDialog from '@/components/Settings/Organisation/AddMemberDialog.vue'
import SetPhoneDialog from '@/components/Settings/Organisation/SetPhoneDialog.vue'
import SetManagerDialog from '@/components/Settings/Organisation/SetManagerDialog.vue'
import {
	getMemberWhatsappLink,
	getMembers,
	getSignInLink,
	groupMembersByOrganisation,
	isPermissionError,
	lastNudgeLine,
	neverSignedIn,
	neverSignedInCount,
	organisationOptions,
	orgMemberError,
	phoneLine,
	resendInvitation,
	roleBadge,
	setActive,
	setWhatsappOptOut,
	signedInLabel,
	statusBadges,
	whatsappPaused,
	whatsappReady,
} from '@/components/Settings/Organisation/organisation'
import type { OrgMemberRow } from '@/components/Settings/Organisation/organisation'
import type { SettingsListColumn } from '@/types'
import { openExternal } from '@/utils/openExternal'
import { createDialog } from '@/utils/dialogs'
import { call } from 'frappe-ui'

// Settings > Organisation: the members of every organisation the caller
// administers, one table per organisation, with the two writes the desk
// otherwise owns — adding a person, and pausing a membership — plus the
// hand-offs for a member who never signed in: a sign-in link to copy, a
// fresh invitation by mail, and that link over WhatsApp, which needs the
// member's phone number on their account first. A Supervisor reads the same
// list without the writes; a caller with no org role gets the refusal.
// Three files per page (config, section, dialog), like Members.

defineProps<{ label: string }>()

const loading = ref(false)
const refused = ref(false)
const readOnly = ref(false)
// Site staff alone may erase a learner's personal data; the server enforces
// it, and this only keeps the action off an org Admin's menu.
const isModerator = ref(false)
const rows = ref<OrgMemberRow[]>([])
// The member a toggle is in flight for, so its switch cannot be flipped
// again before the server has answered the first flip.
const toggling = ref<string | null>(null)
const showDialog = ref(false)

// The filter the header toggle drives: only the members who never signed in.
const neverOnly = ref(false)
const neverCount = computed(() => neverSignedInCount(rows.value))
const groups = computed(() =>
	groupMembersByOrganisation(
		neverOnly.value
			? rows.value.filter((row) => neverSignedIn(row))
			: rows.value
	)
)

// What the add dialog can file a member under: the orgs these rows name,
// which is the caller's administered orgs (a Moderator's: all of them).
const orgOptions = computed(() => organisationOptions(rows.value))

const managerDialog = ref(false)
const managerRow = ref<any>(null)
const openSetManager = (row: any) => {
	managerRow.value = row
	managerDialog.value = true
}
// The people who could manage the chosen member: the same organisation's.
const colleagues = computed(() =>
	rows.value.filter(
		(person: any) =>
			person.active && person.organisation === managerRow.value?.organisation
	)
)

const load = async () => {
	loading.value = true
	try {
		const result = await getMembers()
		refused.value = false
		readOnly.value = Boolean(result.readonly)
		isModerator.value = Boolean(result.is_moderator)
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

// The members with an action in flight, so a second click on the same row's
// action waits until the server has answered the first. Two members can be
// served at once; one member cannot.
const pending = new Set<string>()

// Where the automatic copy is refused, the dialog shows the link so it can be
// copied by hand.
const linkDialog = ref(false)
const linkFallback = ref<{ name: string; link: string }>({ name: '', link: '' })
const linkInput = ref<HTMLInputElement | null>(null)

// Opened with the link pre-selected, so one Ctrl-C or Cmd-C copies it.
watch(linkDialog, (open) => {
	if (!open) return
	nextTick(() => linkInput.value?.select())
})

// Clicking inside the field collapses the selection; one click puts it back.
const selectLinkText = () => linkInput.value?.select()

const showLinkInDialog = (name: string, link: string) => {
	linkFallback.value = { name, link }
	linkDialog.value = true
}

const copySignInLink = async (row: OrgMemberRow) => {
	if (pending.has(row.member)) return
	pending.add(row.member)
	try {
		const { link } = await getSignInLink(row.organisation, row.member)
		try {
			await navigator.clipboard.writeText(link)
			toast.success(
				__(
					'Sign-in link copied. Send it to {0} by WhatsApp or SMS. It works until it is used.'
				).format(row.member_name)
			)
		} catch {
			// The clipboard needs a secure context and a granted permission, so
			// this is the expected way for it to say no; showing the link is the
			// fallback, not a swallowed error.
			showLinkInDialog(row.member_name, link)
		}
	} catch (error) {
		toast.error(
			orgMemberError(error as FrappeResourceError, __('Could not do that'))
		)
	} finally {
		pending.delete(row.member)
	}
}

const exportLearner = async (row: OrgMemberRow) => {
	if (pending.has(row.member)) return
	pending.add(row.member)
	try {
		const data = await call('lms.lms.privacy.export_learner_data', {
			member: row.member,
		})
		const blob = new Blob([JSON.stringify(data, null, 2)], {
			type: 'application/json',
		})
		const url = URL.createObjectURL(blob)
		const anchor = document.createElement('a')
		anchor.href = url
		anchor.download = `learner-data-${row.member}.json`
		anchor.click()
		URL.revokeObjectURL(url)
		toast.success(__('Exported the data held for {0}').format(row.member_name))
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not export the data')
			)
		)
	} finally {
		pending.delete(row.member)
	}
}

const confirmErase = (row: OrgMemberRow) => {
	createDialog({
		title: __('Erase personal data for {0}?').format(row.member_name),
		message: __(
			'The account is disabled, the notes, files and submissions they wrote are deleted, and the training record is kept under "Erased learner". This cannot be undone.'
		),
		actions: [
			{
				label: __('Erase'),
				theme: 'red',
				variant: 'solid',
				onClick({ close }) {
					eraseLearner(row, close)
				},
			},
		],
	})
}

const eraseLearner = async (row: OrgMemberRow, close: () => void) => {
	if (pending.has(row.member)) return
	pending.add(row.member)
	try {
		await call('lms.lms.privacy.erase_learner_data', {
			member: row.member,
			confirm: 'ERASE',
		})
		close()
		toast.success(__('Personal data erased for {0}').format(row.member_name))
		await load()
	} catch (error) {
		close()
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not erase the data')
			)
		)
	} finally {
		pending.delete(row.member)
	}
}

const sendSignInLinkOverWhatsApp = async (row: OrgMemberRow) => {
	if (pending.has(row.member)) return
	pending.add(row.member)
	try {
		await call('lms.lms.whatsapp.send_sign_in_link', {
			organisation: row.organisation,
			member: row.member,
		})
		toast.success(
			__('Sign-in link sent to {0} on WhatsApp').format(row.member_name)
		)
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not send the link')
			)
		)
	} finally {
		pending.delete(row.member)
	}
}

const toggleWhatsappOptOut = async (row: OrgMemberRow) => {
	if (pending.has(row.member)) return
	pending.add(row.member)
	const optOut = !whatsappPaused(row)
	try {
		await setWhatsappOptOut(row.organisation, row.member, optOut)
		toast.success(
			optOut
				? __('WhatsApp messages paused for {0}').format(row.member_name)
				: __('WhatsApp messages resumed for {0}').format(row.member_name)
		)
		await load()
	} catch (error) {
		toast.error(
			orgMemberError(
				error as FrappeResourceError,
				__('Could not update the member')
			)
		)
	} finally {
		pending.delete(row.member)
	}
}

const resendInvite = async (row: OrgMemberRow) => {
	if (pending.has(row.member)) return
	pending.add(row.member)
	try {
		await resendInvitation(row.organisation, row.member)
		toast.success(__('Invitation sent to {0}').format(row.email))
	} catch (error) {
		toast.error(
			orgMemberError(error as FrappeResourceError, __('Could not do that'))
		)
	} finally {
		pending.delete(row.member)
	}
}

// The member the phone dialog is open for, and the one a WhatsApp hand-off
// is confirmed for. A member without a number is sent to the phone dialog
// instead: the endpoint refuses anyone it cannot reach on WhatsApp.
const phoneRow = ref<OrgMemberRow | null>(null)
const phoneDialog = ref(false)
const whatsappRow = ref<OrgMemberRow | null>(null)
const whatsappDialog = ref(false)
const whatsappOpening = ref(false)

const openSetPhone = (row: OrgMemberRow) => {
	phoneRow.value = row
	phoneDialog.value = true
}

const askWhatsapp = (row: OrgMemberRow) => {
	if (!whatsappReady(row)) {
		openSetPhone(row)
		return
	}
	whatsappRow.value = row
	whatsappDialog.value = true
}

const openWhatsapp = async () => {
	const row = whatsappRow.value
	if (!row || whatsappOpening.value) return
	whatsappOpening.value = true
	try {
		const { url } = await getMemberWhatsappLink(row.organisation, row.member)
		// The helper is the one place window.open is allowed: it clears the
		// scheme allowlist and severs window.opener on the way.
		openExternal(url)
		whatsappDialog.value = false
	} catch (error) {
		toast.error(
			orgMemberError(error as FrappeResourceError, __('Could not do that'))
		)
		console.error(error)
	} finally {
		whatsappOpening.value = false
	}
}

// The write columns exist only where writes exist: a Supervisor's list keeps
// the read columns, so there is no toggle or menu to reach for and fail.
const columns = computed<SettingsListColumn[]>(() => {
	const base: SettingsListColumn[] = [
		{
			key: 'member',
			label: __('Member'),
			type: 'stacked',
			primary: (row) => row.member_name,
			secondary: (row) => row.email,
			// The number a sign-in link can go over WhatsApp with, or the note
			// that this member cannot be reached that way yet.
			tertiary: phoneLine,
			// Every row is already loaded, so the browser sorts them; there is
			// no paged list resource here for a server to order through.
			sortValue: (row) => row.member_name,
		},
		{
			key: 'role',
			label: __('Role'),
			type: 'badge',
			badges: (row) => [roleBadge(row)],
			sortValue: (row) => row.role,
		},
		{
			key: 'signed_in',
			label: __('Signed in'),
			type: 'text',
			value: (row) => signedInLabel(row),
			// The date of the last nudge, beside the sign-in state, so an admin
			// can tell a chased member from a chased-and-nudged one.
			note: lastNudgeLine,
			// The raw timestamp, newest first; a member who never signed in has
			// none, so the empty value sorts after the dated ones.
			sortValue: (row) => row.last_login ?? null,
			sortDefault: 'desc',
		},
		{
			key: 'status',
			label: __('Status'),
			type: 'badge',
			badges: statusBadges,
			// The membership's own state, which the badge is drawn from.
			sortValue: (row) => row.active,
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
		base.push({
			key: 'actions',
			type: 'actions',
			ariaLabel: (row) => __('Actions for {0}').format(row.member_name),
			options: (row) => [
				{
					label: __('Copy sign-in link'),
					icon: 'lucide-copy',
					onClick: () => copySignInLink(row),
				},
				{
					label: __('Resend invite'),
					icon: 'lucide-send',
					onClick: () => resendInvite(row),
				},
				{
					label: __('Set manager'),
					icon: 'lucide-users',
					onClick: () => openSetManager(row),
				},
				{
					label: __('Set phone'),
					icon: 'lucide-phone',
					onClick: () => openSetPhone(row),
				},
				{
					label: whatsappReady(row)
						? __('Send link on WhatsApp')
						: __('Add a phone number for WhatsApp'),
					icon: 'lucide-message-circle',
					onClick: () => askWhatsapp(row),
				},
				{
					label: whatsappPaused(row)
						? __('Resume WhatsApp messages')
						: __('Pause WhatsApp messages'),
					icon: whatsappPaused(row)
						? 'lucide-message-circle'
						: 'lucide-message-circle-off',
					onClick: () => toggleWhatsappOptOut(row),
				},
				...(whatsappReady(row) && !whatsappPaused(row)
					? [
							{
								label: __('Send sign-in link by the app'),
								icon: 'lucide-send',
								onClick: () => sendSignInLinkOverWhatsApp(row),
							},
					  ]
					: []),
				...(isModerator.value
					? [
							{
								label: __('Export learner data'),
								icon: 'lucide-download',
								onClick: () => exportLearner(row),
							},
							{
								label: __('Erase personal data'),
								icon: 'lucide-trash-2',
								onClick: () => confirmErase(row),
							},
					  ]
					: []),
			],
		})
	}
	return base
})
</script>
