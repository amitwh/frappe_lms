# Members and roles

## Members

These calls need the Moderator role, except `search_users_by_role`, which a Course Creator or Batch Evaluator can also call.

| Task | Call |
|---|---|
| Find members | `method call lms.lms.api.get_members -F search=<text> -F role=<role or All>`. It returns 13 at a time. Pass `start` for the next page, or `limit_page_length` for a bigger page. |
| Find people to make instructors | `method call lms.lms.api.search_users_by_role -F txt=<text> -F 'roles:=["Course Creator", "Moderator"]'` |
| Add a member | `method call lms.lms.api.add_member -F email=<e> -F first_name=<n> -F last_name=<n>` |
| Change a profile | `method call lms.lms.api.update_member -F member=<user> -F 'profile:={"bio": "..."}'` |
| Remove a member | `method call lms.lms.api.delete_member -F user=<user>` |

A new member gets the LMS Student role and nothing else. Give other roles with `save_role`. Ask the human before you remove a member, because it deletes their user.

## Roles

Learning has six roles. A Moderator or Batch Evaluator can read a user's roles with `method call lms.lms.utils.get_roles -F name=<user>`. Change one with `method call lms.lms.api.save_role -F user=<user> -F role=<role> -F value:=1` (or `value:=0` to remove it).

| Role | What it allows |
|---|---|
| Moderator | Everything in Learning: all courses, batches, members and roles. |
| Course Creator | Make courses and programs. Edit only the courses where they are an instructor. Edit a batch only where they are tagged. Cannot make a batch. |
| Batch Evaluator | Make and edit batches, add students, record evaluations and issue certificates. Making someone a Batch Evaluator also makes their evaluator record. Removing the role deletes the record and its slots. |
| LMS Student | Every new user has it. Read published content and enroll themselves. |
| LMS Organisation Admin | Run one client organisation: enrol and de-enrol its people, read their progress and results, schedule and run its batches, issue its certificates. Nothing outside that organisation. |
| LMS Organisation Supervisor | The same organisation, read-only. |

An instructor on a course can edit that course whatever their role is.

## Organisations

ConcreteInfo runs courses for client organisations. An organisation is a record of the
client; a membership row says who works for it and in what capacity.

| Task | Where |
|---|---|
| Add a client organisation | Desk → LMS Organisation. Give it the client's name and contact address. |
| Give someone the organisation's Admin or Supervisor role | Desk → LMS Organisation Member: the organisation, the person, the role. |
| See who an organisation serves | Desk → LMS Organisation Member, filtered by the organisation. |
| Put a course or a batch in an organisation | The `organisation` field on the course or the batch. A Moderator or Course Creator may name any organisation; an organisation Admin may name only their own, and cannot move a document between organisations. |

The organisation of a membership is kept in step automatically: the `lms_organisation`
field on the user names the organisation of their Admin row, or of their most recent
membership, and is cleared when the membership ends. It is the tenant the audit trail
chains on, so a client's actions sit on their own chain and nobody else's.

