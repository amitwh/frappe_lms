# LMS completeness programme

Date: 30-12-2026 · Branch `cilms/customizations` · Asked by Amit: "go ahead with all
including what's missing", keep Coolify's forced cleanup, and show a version number so a
stale build can be told from a new one.

Each stage: tests that fail without the change, full frontend suite, targeted bench
tests, browser check where there is UI, one commit, push.

## Stages (in order)

| # | Stage | Status |
|---|---|---|
| 0 | Version and build stamp, "new version available" notice | done |
| 1 | Secrets out of the image (argument injection off on both Coolifys); old-image removal and rotation at deploy time | setting done |
| 2 | Pin base images by digest; build once, deploy twice | on wrapper branch ci/build-once; needs read:packages token on both servers |
| 3 | Certificate renewal reminders | done |
| 4 | Course prerequisites | done |
| 5 | Learner training record (printable) | done |
| 6 | Line manager ("my team") view | done |
| 7 | Course feedback surveys | done |
| 8 | Course versions (which version did each person complete) | done |
| 9 | Practical skill sign-off with photo evidence | done |
| 10 | Waitlists for full batches | done |
| 11 | Push notifications | done (not yet tried on a real device) |
| 12 | Offline quizzes | done (also fixed a stage 8 fault that broke course pages for learners) |
| 13 | SCORM 2004 and xAPI | SCORM 2004 done. xAPI NOT built: needs a write endpoint for package code and real content to test it |
| 14 | Plagiarism check for assignments | done: compares within one assignment, on our server; attached file contents are not read |
| 15 | LTI | NOT built: it issues signed identity tokens to outside tools, and there is no tool to test it against |

## Fixed decisions

- Forced Docker cleanup stays enabled.
- Shared MariaDB root and Redis passwords are not rotated by this programme: other apps
  use them.
- hs firewall is not changed without Amit's say-so; until then hs cannot deploy.
- Deploy to ubs2 only after a fresh backup of both sites; the password fix needs a rebuild.
