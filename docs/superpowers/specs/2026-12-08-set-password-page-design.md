# Setting a password from the first mail

*08-12-2026. Amit: "the first mail to make them register their new password, so it becomes easy."*

## Intent

A learner who has never signed in must get from the first mail to a working password with nothing to work out. Of SJCPL's 31 learners who had not taken the quiz on 08-12, 24 had never signed in; the lockout of 07-12 was a password-setup dead end.

## What a learner met before

Walked through on the rehearsal stack on 08-12-2026, in a real browser.

- Every first mail carried a "Set your password" button to `/update-password?key=…`. That page is the framework's own.
- The page showed no name and no email, so a phone or browser could not offer and save a password for the account.
- Its Confirm button enabled on `keyup` only. Autofill and a phone's suggested password fire `input`, so with both fields filled the button stayed grey with no word why.
- The password rule appeared only after a mistake; an expired link was one line of framework text and nothing to do.
- The mails ended "then sign in at …/lms", yet `update_password` signs the learner in and sends them on; people looked for a form that was not there.

## Approaches considered

1. **Patch the framework's template in the image build.** One `sed` would un-stick the button. It lives outside the app and its tests, and is lost at every framework upgrade. Rejected.
2. **A script on every website page that re-enables the button.** Fixes one symptom and nothing else. Rejected.
3. **The app's own page at the same route.** The website router loads each installed app's `www` pages in install order and lets later ones override earlier ones, so `lms/www/update-password.html` takes over `/update-password` for every mail a site sends: the first mail, a reset, a link copied by hand. Nothing in any link changes. **Chosen.**

Inside the page, posting the form to the page itself was considered, because password managers save most reliably on a real form post. It was rejected: the audit trail in the distribution wrapper wraps `/api/method/frappe.core.doctype.user.user.update_password`, reads the account before the mailed key is consumed and ends the lockout pause when the update succeeds. The page therefore calls that endpoint with the arguments the framework page sends.

## What was built

### The page

`lms/www/update-password.html` and `update_password.py` (the controller is found under the name with an underscore; the route keeps the hyphen).

- It reads only. A GET never touches the reset key.
- Link states: `ready`, `expired` (the framework's own rule: `reset_password_link_expiry_duration` seconds after the key was made), `unknown`, and the framework's old-password flow for a signed-in user with no key.
- `ready` greets the learner by first name, shows the sign-in email read-only with `autocomplete="username"`, and says "Create your password" or "Choose a new password".
- The rule is always visible. The server stays the judge of the password.
- Save is enabled when the fields are filled, the two passwords agree and the rule is met. It listens to `input`, `change`, `keyup` and `paste`, and re-reads the fields four times a second for a browser that fills a field without an event.
- Saved: "Password saved. Signing you in…", then on to where the framework sends the learner.
- Expired: "Send me a new link" calls the framework's `reset_password`, the same call the sign-in page's forgotten-password link makes. Unknown: says so and links to sign in.

### The mails

- The course invitation's link stores `redirect_after_login` for the learner, so they land in their course. The framework reads and clears it when the password is set.
- The invitation, the welcome to a new organisation member, the member invitation, the mail sent after a failed sign-in and the WhatsApp message all say the learner is signed in the moment the password is set, and still say where to sign in next time.
- The invitation says how long the link works.
- The invitation template the app seeds is rewritten in place by the patch `participant_invitation_signed_in_wording`, so sites that already run get the same words.

## Decisions made while building

- **"First setup" is read off the account never having signed in, not off having no password.** The CSV import creates a participant with a random password nobody knows; "has a password" would have told a first-time learner to choose a new one.
- **No server call while the learner types.** The framework's page asks the server for a strength score on each keystroke, and on this build a weak password makes that call fail, which opens a modal while the learner is still typing. The rule is checked on the page.
- **The page holds the framework's modal back for its own calls.** On this build a failed call's message is printed as a modal whether or not the call asked for silence. The page says it in its own banner; its two calls hold the modal from the moment one is sent until shortly after it is answered.
- **Values for the page's script go through `tojson`.** A script block does not undo HTML escaping, so an address with an apostrophe arrived changed when it was placed inside quotes with `| e`.
- **A first name is escaped once.** Accounts the app creates keep the name HTML-escaped; the page unwraps it and escapes it itself.
- **The failure text stays the server's.** "This is a very common password." is more useful than any wording of ours.
- Not built: mailing the password itself; moving the page into the single-page app.

## Verification

- `lms.tests.test_update_password_page`: 12 tests (states, escaping, the resend address, the router choosing the app's page, a GET leaving the key in place).
- The first mails: `test_csv_participant_import` 43, `test_organisation_members_api` 48, `test_sign_in_help` 10, `lms.lms.test_nudges` 23.
- The rendered mails were read on the test site: the course invitation through the seeded template, the welcome and the sign-in help mail.
- `e2e/update-password.spec.ts`: fills both fields with `fill()` only, saves, and reads the learner's session. Passed three times in a row against the rehearsal stack.
- A real browser on the rehearsal stack: a short password keeps Save off; a weak one shows the server's sentence with no modal; a good one lands the learner on the LMS home signed in; an invited learner lands on their course; an expired link resends; an unknown link says so.

## What a rehearsal showed that the tests did not

The modal, the mid-typing failure and the wrong heading were all green in tests. Only a browser showed them.
