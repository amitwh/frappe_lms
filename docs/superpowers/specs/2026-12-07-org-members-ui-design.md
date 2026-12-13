# Design: Organisation Members UI (SPA)

Date: 2026-12-07 · Branch `cilms/customizations` · Approved by Amit (asked for a UI to manage org members manually).

## Intent

Org admins manage their people from the SPA instead of the desk: see the members of the organisation(s) they administer, add an **existing** user, **create** a brand-new person (account + membership + welcome mail in one step), and deactivate/reactivate members. This is the gap hit today: accounts created outside the participant import had no org row and could not be enrolled.

## Scope

**Backend** — new module `lms/lms/organisation_members.py`, whitelisted endpoints:
1. `get_organisation_members()` → rows for the orgs the caller administers (org, member, member_name, email, role, active, from_date, to_date). Also callable by Moderators (all orgs) and Supervisors (read-only view of their orgs).
2. `add_organisation_member(organisation, role, member=None, full_name=None, email=None)` → org **Admin** of that org only. Role: `Learner` or `Supervisor` (a request for `Admin` is refused with a pointer to the desk — Admin rows decide tenancy and stay out of self-service). If `member` given, the User must exist; if `email` given with no `member`, a User is created (the `create_participant` pattern: Website User, random password, throttle bypass) **and** the branded welcome mail goes out (no course context → plain branded message, owner-BCC rule applies). Row inserted via the doctype (controller keeps member_name + the User's tenant link in step).
3. `set_organisation_member_active(organisation, member, active)` → org Admin of that org; toggles the row's `active` flag.

Permission helpers reused: `can_manage_organisation`-equivalent via `administered_organisations()`; Supervisors get read-only. Every endpoint rejects `Guest`.

**Frontend** — new settings section **"Organisation"** in the existing settings shell (`components/Settings/`), visible to org Admins/Supervisors and Moderators:
- Member table for the caller's administered org(s): name, email, role, status, actions.
- "Add Member" dialog: email of an existing user (search/validate) **or** new person (name + email), role select (Learner/Supervisor), org shown from the caller's orgs.
- Activate/Deactivate row action with toast feedback.
- Same frappe-ui patterns as `Members.vue`; hidden for callers with no org role.

**Non-goals:** assigning Admin rows (desk only), multi-org admin UI beyond listing, invitations per course.

## Tests

Python: add existing / create new (mail mocked, throttle bypass), supervisor read-only, cross-org refusal, non-admin refusal, Admin-role rejection, deactivate + reactivate, duplicate-add refusal. Vitest: section visibility per role, add-existing flow, add-new flow, deactivate toggle, empty state.
