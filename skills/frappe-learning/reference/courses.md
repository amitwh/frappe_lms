# Courses, lessons, assessments and programs

## Course structure

```
LMS Course
└── Course Chapter                      (course → LMS Course)
    └── Course Lesson                   (chapter → Course Chapter, course → LMS Course)
        └── content blocks              a quiz, assignment or program block names one of these:
            ├── LMS Quiz                └── LMS Question rows
            ├── LMS Assignment
            └── LMS Programming Exercise
```

Each level links to the one above it, and the parent keeps the order in a table:

| Document | Links to | Order kept in |
|---|---|---|
| `Course Chapter` | `course` | the course's `chapters` table (`Chapter Reference` rows with `chapter`) |
| `Course Lesson` | `chapter` and `course` | the chapter's `lessons` table (`Lesson Reference` rows with `lesson`) |

Use `upsert_chapter`, `create_lesson`, `update_chapter_index` and `update_lesson_index` to change this structure. They keep the order tables and the links in step.

An assessment is its own document, and a lesson names it in a block of its `content`. `LMS Quiz` also has optional `lesson` and `course` fields, and `LMS Assignment` an optional `course` field.

The learner's records link back to the structure:

| Record | Links |
|---|---|
| `LMS Enrollment` | `member`, `course`, and `current_lesson`, `payment`, `certificate`, `enrollment_from_batch` when they apply |
| `LMS Course Progress` | `member`, `course`, `chapter`, `lesson` |
| `LMS Quiz Submission` | `member`, `quiz`, `course`. Each answer is a row in `result`. |
| `LMS Assignment Submission` | `member`, `assignment`, `lesson`, `course`, `evaluator` |
| `LMS Programming Exercise Submission` | `member`, `exercise`. Each test case result is a row in `test_cases`. |

## Lesson content

A lesson keeps its content in the `content` field of `Course Lesson`, as an Editor.js JSON string:

```json
{"time": 1770118649591, "version": "2.29.0", "blocks": [
  {"type": "header", "data": {"text": "Getting started", "level": 2}},
  {"type": "paragraph", "data": {"text": "Watch the video, then take the quiz."}},
  {"type": "embed", "data": {"service": "youtube", "source": "https://www.youtube.com/watch?v=QhA4h6qD4wY", "embed": "QhA4h6qD4wY", "caption": ""}},
  {"type": "quiz", "data": {"quiz": "<LMS Quiz name>"}}
]}
```

Write the JSON to a file and send it with `doc update "Course Lesson" "<lesson>" --input <file>`, where the file holds `{"content": "<the JSON above, as a string>"}`. The value is a string, not an object.

| Block | `data` |
|---|---|
| `paragraph` | `text` (inline HTML: `<b>`, `<i>`, `<a href>`, `<code>`) |
| `header` | `text`, `level` (2 to 4) |
| `list` | `style` (`ordered` or `unordered`), `items` `[{"content": "...", "items": []}]` |
| `table` | `withHeadings` (first row is a header), `content` (a list of rows, each a list of cells) |
| `image` | `url`, `caption` |
| `upload` | `file_url`, `file_type` (a file you uploaded with `frappectl file upload`) |
| `embed` | `service`, `source`, `embed` (YouTube, Vimeo and others) |
| `markdown` | `text` |
| `codeBox` | `code`, `language` |
| `quiz` | `quiz`: an `LMS Quiz` name |
| `assignment` | `assignment`: an `LMS Assignment` name |
| `program` | `exercise`: an `LMS Programming Exercise` name |
| `protected_video` | `asset`: an `LMS Media Asset` name. See "Protected videos" below. |
| `protected_document` | `asset`: an `LMS Document Asset` name. See "Protected documents" below. |

A `codeBox`'s `code`, and the text of `table` cells, is stored entity-escaped — `&` as `&amp;`, `<` as `&lt;`, `>` as `&gt;` — exactly as the editor writes it; write such text in that form, because the save-time cleaning truncates a raw `<` as the start of a tag.

When a lesson is saved, Learning does these things:

- It cleans the HTML in each block. Script tags and event attributes are removed.
- It saves text that is not valid JSON with no error, and the lesson page then cannot show it. Read the lesson back after you write it.
- It checks each `quiz`, `assignment` and `program` block. A block that names a quiz that does not exist stops the save.

`instructor_content` uses the same format. Only instructors see it.

An older lesson can have Markdown in `body` and no `content`. Learning shows `body` only when `content` is empty.

## Protected videos

A protected video is a watermarked, AES-encrypted HLS stream: the file never downloads to the learner, playback needs the viewer's own short-lived token, and the player stamps the viewer's identity on the screen. Use it for course video you must not leak, in place of the `embed` or `upload` blocks.

### The `LMS Media Asset` document

Every protected video is an `LMS Media Asset`, autonamed `MA-<year>-<number>` (e.g. `MA-2026-00123`). Its `status` walks a pipeline:

| Status | Meaning |
|---|---|
| `Uploading` | chunks are still arriving |
| `Uploaded` | fully received, waiting for the transcode job |
| `Processing` | the ffmpeg ladder is running |
| `Ready` | playable — the only status that serves |
| `Failed` | the transcode failed; `error` says why, and `retry_transcode` can re-run it |

Uploads go through the chunked API below only. The doctype's `media_file` field is not the pipeline path — a file attached there is never transcoded or served.

### Upload and transcode

A Moderator or any course instructor may upload. The original lands under `private/media`, unreachable by URL, and the transcode turns it into the encrypted ladder. Three calls:

```sh
# 1. Start: declare the file. total_size is the exact byte count; the
#    assembled upload must match it. Returns the asset name.
frappectl -s <p> method call lms.lms.api_media.init_media_upload \
  -F file_name=walkthrough.mp4 -F total_size:=104857600 -F content_type=video/mp4

# 2. Send the file in parts of at most 6 MiB, numbered from 0 without gaps.
#    := keeps the numbers raw; file=@<path> posts the part's bytes.
split -b 6291456 --numeric-suffixes=1 walkthrough.mp4 part_
for part in part_*; do
  seq=$((10#${part##*_} - 1))
  frappectl -s <p> method call lms.lms.api_media.put_media_chunk \
    -F asset=MA-2026-00123 -F seq:=$seq -F file=@$part
done

# 3. Finish: assemble, verify and enqueue the transcode.
frappectl -s <p> method call lms.lms.api_media.complete_media_upload -F asset=MA-2026-00123
```

`content_type` must be one of `video/mp4`, `video/quicktime` (`.mov`) or `video/x-matroska` (`.mkv`), and the file's leading bytes must agree with it. An interrupted upload resumes: each `put_media_chunk` answers with the part numbers already on disk, so re-send only the missing ones. `complete_media_upload` is idempotent — repeating it re-assembles nothing.

The transcode runs on a background queue. Poll `doc get "LMS Media Asset" MA-2026-00123` until `status` is `Ready` before adding the block to a lesson. A `Failed` asset can be re-run by its owner or a Moderator:

```sh
frappectl -s <p> method call lms.lms.api_media.retry_transcode -F asset=MA-2026-00123
```

Deleting the asset document removes its files and its playback key with it — ask first, as with every delete.

### Put the video in a lesson

The Editor.js block, the stored form in a lesson's `content`:

```json
{"type": "protected_video", "data": {"asset": "MA-2026-00123"}}
```

`poster` (an image URL) is optional. A legacy markdown `body` lesson can render the same player with the macro `{{ ProtectedVideo("MA-2026-00123") }}` on its own line.

### Who can play

The playback gate mints a token only for: the asset's owner, a Moderator, an instructor of a course whose lesson `content` or `body` references the asset, an enrolled learner of a *published* referencing course whose enrollment window (`access_until`) is still open — and anyone at all when the asset's `is_preview_asset` is set.

The preview flag lives on the asset, not the lesson: setting a lesson's `include_in_preview` does **not** make its protected video guest-playable. To ship a teaser anyone can watch, set `is_preview_asset` on the `LMS Media Asset` itself.

## Protected documents

A protected document is a PDF, image (PNG, JPEG, GIF, WebP), standalone HTML page (.html) or office file (DOCX, PPTX, XLSX) whose original never reaches the learner: every view and every download serves a **stamped** copy carrying the viewer's name and email, so a leaked file names its leaker. Use it in place of the `upload` block for material you must not leak.

### The `LMS Document Asset` document

Every protected document is an `LMS Document Asset`, autonamed `DA-<year>-<number>` (e.g. `DA-2026-00042`). Its `status` is `Ready` at once for pdf, image and html kinds; an office kind starts `Converting` while a background job makes its PDF derivative, then becomes `Ready`. `allow_download` on the asset is the instructor's switch for whether learners may download at all — without it there is no download path, only the inline stamped view.

### Upload

A Moderator or any course instructor may upload. Upload the file with `frappectl file upload` (a plain frappe `File`), then wrap that file's URL into an asset:

```sh
url=$(frappectl -s <p> file upload manual.pdf)   # prints the file_url
frappectl -s <p> method call lms.lms.api_documents.create_document_asset \
  -F file_url="$url" -F allow_download:=0
```

Only the file's owner or a Moderator may wrap it. The kind is decided by the file's content, never its name; a password-protected PDF is refused here, at upload. The file is moved out of the uploads tree into `private/documents`, so the URL the upload handed out stops working the moment the wrap lands.

An office kind is not viewable until its conversion finishes: poll `doc get "LMS Document Asset" DA-2026-00042` until `status` is `Ready` before adding the block to a lesson.

### Put the document in a lesson

The Editor.js block, the stored form in a lesson's `content`:

```json
{"type": "protected_document", "data": {"asset": "DA-2026-00042", "kind": "pdf"}}
```

The editor always saves `kind` (`pdf`, `image`, `office` or `html`; the viewer treats it as optional and falls back to `pdf`).

A legacy markdown `body` lesson can render the same viewer with the macro `{{ ProtectedDocument("DA-2026-00042") }}` on its own line.

An html asset embeds exactly like a PDF — same block, same macro — and renders inline in the lesson as a page: what each learner loads is their own copy with a fixed-position **banner injected into the HTML itself** (`name | email`, low-contrast, `aria-hidden`, plus a `<!-- ci-stamp: ... -->` comment), so a saved or screenshotted copy of the rendered page still names its viewer. The banner-injected copy is what a flagged download serves too; the uploaded original is never what goes out, for any kind.

### Who can view

The gate serves only: the asset's owner (the uploading user), a Moderator, an instructor of a course whose lesson `content` or `body` references the asset, and an enrolled learner of a *published* referencing course whose enrollment window (`access_until`) is still open. Every serve is stamped per member and cached under the asset's `stamped` dir; a flagged download additionally appends an `LMS Download Log` row and serves the same stamped bytes as an attachment. Deleting the asset document removes its files with it, but an asset with download logs refuses to delete — the audit trail goes first.

## Which assessment to use

Pick the assessment by how the answer is checked:

- **Quiz**: the answers can be marked right or wrong on their own: choices, or short typed answers that match a list. Learning scores it at once, and a learner can try again up to the quiz's `max_attempts`. Add an `Open Ended` question only when a few answers need a person to read them.
- **Assignment**: the work needs a person to read it, such as an essay, a report, a design or a link to a project. An evaluator grades each submission with a status and comments.
- **Programming exercise**: the learner writes code, and the test cases check it.

## Quizzes

A quiz is an `LMS Quiz` with `title`, `passing_percentage` and a `questions` table. Each row links an `LMS Question` and gives its `marks`.

1. Make each question: `doc create "LMS Question"` with `question` (HTML) and `type` (`Choices`, `User Input` or `Open Ended`).
   - For `Choices`, set `option_1` to `option_10` and mark the right ones with `is_correct_1` to `is_correct_10`. Set `multiple` to 1 when more than one option is correct.
   - For `User Input`, set the accepted answers in `possibility_1` to `possibility_10`.
2. Make the quiz with `questions` `[{"question": "<LMS Question name>", "marks": 1}]`.
3. Add a `quiz` block that names the quiz to the lesson.

Learning works out `total_marks` when the quiz is saved. A course with a published quiz that has no questions shows a warning when you publish the course.

## Assignments and programming exercises

- `LMS Assignment` needs `title`, `question` (HTML) and `type`, which sets what the learner hands in:

  | `type` | The learner submits |
  |---|---|
  | `Text` | a written answer in the editor |
  | `URL` | a link, which must start with `http` or `https` |
  | `PDF` | a `.pdf` file |
  | `Document` | a Word file: `.doc`, `.docx` or `.xml` |
  | `Image` | an image file |

  Set `grade_assignment` when an evaluator should mark each submission `Pass` or `Fail`. Set `show_answer` and `answer` to show a model answer after the learner submits. Set `enable_scheduling` with `schedule_start` and `schedule_end` to accept submissions only in that window. A learner can submit once per assignment.
- `LMS Programming Exercise` needs `title`, `problem_statement` and `language`: `Python`, `JavaScript`, `Rust` or `Go`. Add its checks in the `test_cases` table, one row per case, with `input`, `expected_output` (required) and `hidden` to keep the case out of the learner's view.

Add either one to a lesson with an `assignment` or `program` block. You can only add an assessment that you are allowed to manage.

## Programs

A program is an `LMS Program`. Its name is its title. Set `program_courses` `[{"course": "<c>"}]`, `published`, and `enforce_course_order` to make learners take the courses in order.

To add a learner to a program, add a row to `program_members`. This does not enroll them in the program's courses. Enroll them in each course too.
