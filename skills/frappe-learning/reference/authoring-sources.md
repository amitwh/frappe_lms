# Authoring lessons and quizzes from source text

Two methods turn source text into Learning documents. `upsert_lesson_from_source` takes Markdown or HTML and writes a lesson's content; `create_quiz_from_paper` takes a Markdown question paper and makes an `LMS Quiz` with its `LMS Question` rows. Both are POST-only, and both gate on the same rights as the document calls in `reference/courses.md`.

Use them instead of hand-writing the Editor.js JSON of a lesson. The converter builds a valid Editor.js document, so a lesson cannot end up with content its page cannot show. Save-time cleaning and assessment checks still run: nothing here bypasses a rule the app enforces.

## Write a lesson from Markdown or HTML

`method call lms.lms.api_authoring.upsert_lesson_from_source`:

| Argument | Value |
|---|---|
| `chapter` | the `Course Chapter` name |
| `title` | the lesson title |
| `source_format` | `markdown` or `html` |
| `source` | the raw source text |
| `lesson` | optional: an existing `Course Lesson` name that sits in `chapter` |

Without `lesson`, a new lesson is appended to the chapter and its name returned; you must be allowed to modify the chapter's course. With `lesson`, the lesson must already sit in that chapter, and its whole `content` is replaced: quiz, assignment and program blocks the lesson had before are gone, so add them again after. A `title` passed with `lesson` is ignored — the lesson keeps the title it has. The method returns the lesson name either way.

Write the source to a file, so shell quoting stays out of the way:

```sh
frappectl -s <p> method call lms.lms.api_authoring.upsert_lesson_from_source \
  -F chapter="<chapter name>" -F title="Mix design basics" \
  -F source_format=markdown -F "source:=$(cat lesson.md)"
```

The `:=` form passes the value raw: a plain `=` would read a value that starts with `<` or `@` as a filename, and HTML source starts with `<`.

`lesson.md`:

````markdown
# Mix design basics

The water-cement ratio drives strength. A **lower ratio** means higher strength.

## Steps

1. Choose the grade
2. Fix the water-cement ratio
3. Pick the aggregates

- Trial batches
  - Verify at 7 days
- Site adjustments

![A slump test](/files/slump-test.jpg)

```python
ratio = 0.45
```
````

For HTML, pass the same call with `source_format=html` and the file holding the HTML:

```html
<h2>Curing</h2>
<p>Keep concrete <b>moist</b> so it keeps gaining strength.</p>
<ul><li>Ponding</li><li>Wet cover</li></ul>
<table><tr><th>Days</th><th>Strength</th></tr><tr><td>7</td><td>about 70%</td></tr></table>
```

### What each format maps to

| Markdown | Block |
|---|---|
| `#` to `######` heading | `header`, level clamped to 2 to 4 |
| blank-line-separated text | `paragraph` |
| `-` or `*` items | `list`, `unordered`; a 2-space indent nests one level |
| `1.` items | `list`, `ordered`, nested the same way |
| ```` ```lang ```` fenced block | `codeBox` with `code` and `language` |
| `![alt](url)` alone on a line | `image` with `url` and `caption` |
| pipe table: header row + `\| --- \|` delimiter row | `table` with `withHeadings: true`; cells take the inline formatting below; alignment colons are dropped; a `\|` in a cell is a literal pipe; at most 10 columns |
| inline `**b**`, `*i*`, `` `c` ``, `[t](u)` | `<b>`, `<i>`, `<code>`, `<a href="u">t</a>` |

Nesting works inside one list: an indented item of the same kind joins the item above it, and a different kind starts a new list block.

Code in a fenced block and the text of table cells are stored entity-escaped — `&` as `&amp;`, `<` as `&lt;`, `>` as `&gt;` — exactly as the editor stores them; the converters output that stored form, so the save-time cleaner leaves authored code such as `if (a<b)` intact.

| HTML | Block |
|---|---|
| `h1` to `h6` | `header`, level clamped to 2 to 4 |
| `p` | `paragraph`, inner inline HTML kept |
| `ul` or `ol` with `li` | `list`, one nesting level |
| `pre` | `codeBox`, language empty |
| `img` | `image`, from `src` and `alt` |
| `table` with `tr`, `td`, `th` | `table`, `withHeadings` true when a `th` or `thead` appears; `colspan`/`rowspan` are flattened by repeating the cell's text; every row is padded to the table's width; at most 10 columns |
| `blockquote` | `paragraph` of its text |
| `svg` | `svgBlock`, its `markup` kept verbatim from the element and sanitized at lesson save; inside list items and table cells it is dropped |

Markdown text is escaped before the inline formatting runs, and the HTML converter strips script, style and head elements, form controls, `iframe`, `object`, `embed`, `video` and `audio` elements, and `on*` attributes. An `svg` element is not stripped: it becomes one `svgBlock` whose `markup` is the element's own source, preserved raw here and sanitized later, at lesson save. Anything else that wraps content, such as `div`, is dropped and its children become blocks.

## Make a quiz from a question paper

`method call lms.lms.api_authoring.create_quiz_from_paper`:

| Argument | Value |
|---|---|
| `paper` | the Markdown question paper, the grammar below |
| `course` | optional course name. With it, you must be allowed to modify that course; without it, you must be a Moderator |
| `max_attempts` | attempts a learner gets, default 1 |
| `shuffle` | shuffle the question order, default off |

The paper sets the quiz title, its `passing_percentage` and the questions. Each question becomes an `LMS Question`, with its `marks` on the quiz's question row. The method returns the quiz name. Add a `quiz` block that names it to a lesson, as in `reference/courses.md`.

A question takes at most 10 options, and a `User Input` question at most 10 accepted answers. A malformed paper is refused before anything is saved, with the offending `Q<n>` named when the fault is in a question:

- a `type` that is not `choices`, `input` or `open`
- a `choices` question where no option is marked `- [x]`
- an `input` question with options, or with no `ans:` line
- an `open` question with options
- a paper with no `# Quiz: <title>` line, which the quiz needs for its title

### The paper grammar

| Line | Meaning |
|---|---|
| `# Quiz: <title>` | the quiz title. Required, and read only before the first question |
| `passing: <n>` | the passing percentage, also only before the first question. Leave it out and the quiz is created with a passing percentage of 0 |
| `## Q3. <text> (marks: 2, type: input)` | starts a question. `marks` defaults to 1; `type` is `choices`, `input` or `open`, default `choices` |
| `## <text>` | also starts a question, numbered by its position |
| `- [x] text` | a correct option; `- [ ] text` a wrong one. More than one `[x]` makes the question multiple-correct |
| `ans: text` | an accepted answer; repeat the line for several |
| `> Explanation: ...` | the explanation, any type; repeat lines join into one |
| any other line under a question | joins the question text |

Question text is stored as HTML. The `> Explanation:` text becomes the explanation of each correct option for `choices` questions, and the explanation slot for `input` and `open` ones.

### One quiz cannot mix open and objective questions

An `LMS Quiz` refuses to mix `Open Ended` questions with any other type: the save stops with "If you want open ended questions then make sure each question in the quiz is of open ended type." A paper with both is not one quiz. Split it at the source: an objective paper for the `choices` and `input` questions, an open paper for the `open` ones, one call each, then give each quiz its own `quiz` block in the lesson.

`paper-objective.md`:

```markdown
# Quiz: Concrete basics

passing: 60

## Q1. How tall is the slump cone? (marks: 1)

- [ ] 200 mm
- [x] 300 mm
- [ ] 450 mm

> Explanation: The cone is 300 mm tall.

## Q2. Which tests measure fresh concrete? (marks: 2, type: choices)

- [x] Slump test
- [ ] Cube test
- [x] Flow table test

## Q3. Name the code for ready-mixed concrete. (marks: 1, type: input)

ans: IS 4926
```

`paper-open.md`:

```markdown
# Quiz: Concrete basics, discussion

passing: 60

## Q1. Describe a case where a slump test misled the site team. (marks: 5, type: open)

## Q2. Propose a mix adjustment for a hot-weather pour, with reasons. (marks: 5, type: open)
```

```sh
frappectl -s <p> method call lms.lms.api_authoring.create_quiz_from_paper \
  -F course=<c> -F "paper:=$(cat paper-objective.md)"
frappectl -s <p> method call lms.lms.api_authoring.create_quiz_from_paper \
  -F course=<c> -F "paper:=$(cat paper-open.md)"
```

Then add a `quiz` block for each quiz, as in `reference/courses.md`.

## Traps

- **Deletes cannot be undone.** There is no trash and no prompt. Ask the human first, and name what will go: `delete_chapter` removes its lessons, their progress and their discussions.
- **Publishing can notify everyone.** When the site's notification setting is Email or In-app, every enabled user gets a message. Ask before you publish.
- **Some calls are rate-limited.** `get_courses` and `get_batch_details` allow 500 calls an hour. Look up the chapter and lesson names once, and ask for bigger pages instead of looping over one page at a time.
- **A paper with open questions is two papers.** The quiz save refuses the mixed quiz; split the paper as above.
- **Bot-authored content belongs to the bot.** Lessons and questions the content bot authors belong to the bot. Course Creators can edit only their own lessons (if_owner), so bot content is editable by Moderators alone — author under the instructor's identity when instructors must edit afterwards.
