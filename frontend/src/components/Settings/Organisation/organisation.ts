import { call } from 'frappe-ui'
import type { FrappeResourceError } from 'frappe-ui'
import dayjs from '@/utils/dayjs'
import { cleanError } from '@/utils'
import type { SelectOption } from '@/types/settingsSchema'
import type { SettingsListBadge } from '@/types'

/**
 * Settings > Organisation, as config: the rows `get_organisation_members`
 * returns, the two writes an org admin may make, and the small helpers the
 * section and its add dialog read. OrganisationMembers.vue draws all of it.
 *
 * Every translated string is produced inside a function: `__` is installed
 * on window after main.js finishes importing the settings tree, so a
 * `__()` call at module scope would throw.
 */

export const ORG_MEMBERS_METHOD =
	'lms.lms.organisation_members.get_organisation_members'

export const ORG_ADD_METHOD =
	'lms.lms.organisation_members.add_organisation_member'

export const ORG_SET_ACTIVE_METHOD =
	'lms.lms.organisation_members.set_organisation_member_active'

export const ORG_SIGN_IN_LINK_METHOD =
	'lms.lms.organisation_members.get_member_sign_in_link'

export const ORG_RESEND_METHOD =
	'lms.lms.organisation_members.resend_member_invitation'

/**
 * The role a membership carries. Admin rows decide tenancy and are made at
 * the desk, so the add dialog never offers one.
 */
export type OrgRole = 'Learner' | 'Supervisor' | 'Admin'

export interface OrgMemberRow {
	organisation: string
	organisation_name: string
	member: string
	member_name: string
	email: string
	role: OrgRole
	active: 0 | 1
	from_date: string | null
	to_date: string | null
	/** When the member last signed in; null is someone who never got in. */
	last_login: string | null
	/** The User behind the membership; falsy means the account is disabled. */
	user_enabled: 0 | 1
}

export interface OrgMembersResult {
	/** True for a Supervisor, who reads the list but may not change it. */
	readonly: boolean
	members: OrgMemberRow[]
}

export interface AddMemberPayload {
	organisation: string
	role: OrgRole
	/** A user id, for a person known to have an account. */
	member?: string
	/** With `email` and no `member`, the server creates the account. */
	full_name?: string
	email?: string
}

export interface AddMemberResult {
	member: string
	role: OrgRole
	created_user: 0 | 1
	organisation: string
}

export const getMembers = (): Promise<OrgMembersResult> => call(ORG_MEMBERS_METHOD)

export const addMember = (
	payload: AddMemberPayload
): Promise<AddMemberResult> => call(ORG_ADD_METHOD, payload)

export const setActive = (
	organisation: string,
	member: string,
	active: 0 | 1
): Promise<{ member: string; active: 0 | 1 }> =>
	call(ORG_SET_ACTIVE_METHOD, { organisation, member, active })

/** A one-click password-setup link to hand to the member directly. */
export const getSignInLink = (
	organisation: string,
	member: string
): Promise<{ link: string }> =>
	call(ORG_SIGN_IN_LINK_METHOD, { organisation, member })

/** Mails the member a fresh password-setup link. */
export const resendInvitation = (
	organisation: string,
	member: string
): Promise<{ sent: number }> =>
	call(ORG_RESEND_METHOD, { organisation, member })

/** True when the server refused the caller for holding no organisation role. */
export const isPermissionError = (error: unknown): boolean =>
	Boolean(error) && (error as FrappeResourceError).exc_type === 'PermissionError'

/** What a refused call should say: the server's words when it has any. */
export const orgMemberError = (
	error: FrappeResourceError,
	fallback: string
): string => {
	const message = error?.messages?.[0] || error?.message
	return message ? cleanError(message) : fallback
}

export interface OrgMemberGroup {
	organisation: string
	organisation_name: string
	rows: OrgMemberRow[]
}

/**
 * Rows gathered under their organisation, the groups named and ordered for
 * the section's headings. Insertion order kept within a group; the groups
 * sort by name so two orgs read the same way on every load.
 */
export const groupMembersByOrganisation = (
	rows: OrgMemberRow[]
): OrgMemberGroup[] => {
	const groups = new Map<string, OrgMemberGroup>()
	for (const row of rows) {
		const group = groups.get(row.organisation) ?? {
			organisation: row.organisation,
			organisation_name: row.organisation_name,
			rows: [],
		}
		group.rows.push(row)
		groups.set(row.organisation, group)
	}
	return [...groups.values()].sort((a, b) =>
		a.organisation_name.localeCompare(b.organisation_name)
	)
}

/** The organisations these rows name, as the add dialog's options. */
export const organisationOptions = (rows: OrgMemberRow[]): SelectOption[] =>
	groupMembersByOrganisation(rows).map((group) => ({
		label: group.organisation_name,
		value: group.organisation,
	}))

/** The roles self-service may grant; Admin is a desk matter. */
export const ADDABLE_ROLES = ['Learner', 'Supervisor'] as const

export const addableRoleOptions = (): SelectOption[] =>
	ADDABLE_ROLES.map((role) => ({ label: __(role), value: role }))

export const roleBadge = (row: OrgMemberRow): SettingsListBadge => ({
	label: __(row.role),
	theme: 'gray',
})

/** The membership state first, then the account note a disabled user carries,
 * then the note about a member who has never got in at all. */
export const statusBadges = (row: OrgMemberRow): SettingsListBadge[] => {
	const badges: SettingsListBadge[] = [
		{
			label: row.active ? __('Active') : __('Inactive'),
			theme: row.active ? 'green' : 'gray',
		},
	]
	if (!row.user_enabled) {
		badges.push({ label: __('Account disabled'), theme: 'red' })
	}
	if (neverSignedIn(row)) {
		badges.push({ label: __('Never signed in'), theme: 'amber' })
	}
	return badges
}

/** A member the server has never seen sign in: the ones an admin chases. */
export const neverSignedIn = (row: OrgMemberRow): boolean => !row.last_login

/** What the Signed in column reads: a word for the never-signed-in, a date for
 * the rest, like the other settings pages format their dates. */
export const signedInLabel = (row: OrgMemberRow): string =>
	neverSignedIn(row) ? __('Never') : dayjs(row.last_login).format('DD MMM YYYY')

export const neverSignedInCount = (rows: OrgMemberRow[]): number =>
	rows.filter(neverSignedIn).length
