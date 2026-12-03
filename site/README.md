# Public site

The site is built from the records, not written by hand:

- one page per finding (`community/findings/<number // 1000>/F<number>.json`) and per contribution (`community/contributions/C*.json`), so it holds thousands of them;
- one page per dataset a finding names (`datasets/<code>.html`), per BAFU release (`releases/<id>.html`) and per report to BAFU (`feedback/<batch>.html`);
- the overview, what changed (`changes.html`, `feed.xml`), housekeeping for maintainers, the sitemap;
- the prose pages named in `site/config.json`, written in Markdown, with generated blocks where a marker asks for one.

A finding record holds dated evidence and no status. The status is computed from the evidence when the site is built. GitHub adds what only the tracker knows: comment counts, last activity, and issues filed as findings that have no record yet (shown by number only). Without network access the site builds from the records alone; `--offline` forces that, `--issues FILE` reads a snapshot, and `--require-issues` fails the build when GitHub cannot be read, which the deploy uses so a failed read keeps the last published site.

The repository root also holds the patch tool's package, `bafu-community-fixes`, which needs Python 3.14 (`.python-version`). The site tooling runs on Python 3.12 outside that project, so pass `--no-project --python 3.12` to `uv run`, as the workflows do.

```sh
uv run --no-project --python 3.12 --with markdown==3.7 python scripts/build_site.py --offline --out _site
uv run --no-project --python 3.12 python scripts/check_site.py _site
python3 -m http.server 8765 --bind 127.0.0.1 --directory _site
```

The build validates every record first, with the rules of `python3 scripts/community.py check`, and writes nothing while a record is invalid. It names the file and the rule. The page writer also refuses any path outside the output folder. Two builds of one revision on one day are identical; set `SOURCE_DATE_EPOCH` to fix the day. A rebuild removes every file an earlier build wrote and this one does not.

`_site/` is ignored. Inventory files, licensed data and private evidence are never build inputs, and `check_site.py` refuses data file types and any XML file other than the feed and the sitemap.

[The Site workflow](../.github/workflows/pages.yml) deploys to GitHub Pages after a push to `main`, once a day, and when an issue is opened, closed or reopened. Pull requests are built and checked by [the Checks workflow](../.github/workflows/checks.yml), without the network and without deploying. [docs/automation.md](../docs/automation.md) describes every workflow.

The design follows [Départ de Sentier's website](https://www.d-d-s.ch/): the green logo from [Depart-de-Sentier/dds-logo](https://github.com/Depart-de-Sentier/dds-logo) by Sylvain Prevost (CC BY 4.0), Nunito from [Google Fonts](https://github.com/google/fonts/tree/main/ofl/nunito) under `site/assets/OFL.txt`, dark green `#3C5343`, beige `#F0EEE1` and sage `#84AE99`. The renderer and stylesheet are meant to be shared with the sibling dataset sites; dataset-specific text lives in `site/config.json` and the Markdown sources.

## Where things are

| File | What it is |
|---|---|
| `scripts/build_site.py` | reads the inputs, decides which pages exist, writes them |
| `scripts/sitebuild/` | the templates, one function per component: `shell` (frame), `prose` (Markdown, tables, step lists), `status` (tracker, meter, status links), `findings`, `contributions`, `overview`, `pages` (feedback, releases, datasets, changes, housekeeping), `data` (JSON outputs) |
| `scripts/triage.py` | the records joined with the issue tracker; `steps(record)` places a finding on its path |
| `scripts/check_site.py` | checks the built site: links, anchors, ids, page basics, JSON and XML, no inventory files |
| `site/style.css` | the stylesheet: tokens first, then one section per component |
| `site/assets/list.js` | search, filters and sorting of the lists; the only script |
| `site/assets/nunito-latin.woff2` | the font, a Latin subset of `site/font/nunito.ttf` (command below) |
| `site/config.json` | name, navigation, footer, the prose pages, the assessment files, the redirects |
| `community/tests/test_site.py` | the tests of the build |

The font subset is made once and committed. To make it again:

```sh
uv run --no-project --python 3.12 --with fonttools==4.55.0 --with brotli==1.1.0 \
  pyftsubset site/font/nunito.ttf --flavor=woff2 --layout-features='*' \
  --unicodes="U+0020-007E,U+00A0-024F,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+2000-206F,U+2070-209F,U+20AC,U+2122,U+2212,U+2215,U+2248,U+2260-2265" \
  --output-file=site/assets/nunito-latin.woff2
```

Nunito has no arrows: the stylesheet draws them. Do not type "→" or "↗" into generated text.

## A sibling site

The scripts in `scripts/`, the stylesheet and the two scripts of the pages are the same files in every dataset's repository. What differs from one dataset to another is said in `site/config.json`, and a test builds a made-up sibling from these files (`community/tests/test_sibling_site.py`). A key that is left out has the value in the last column.

| Key | What it says | Left out |
|---|---|---|
| `provider`, `dataset`, `repository`, `site_url`, `releases` | whose data it is, what the database is called, where the repository and the site are, and the provider's releases. A release has an `id` (any name that can be the name of a page: `2026-v1`, `3.2`), a `name`, and may name its `background` (what the release is built on) | required, except `dataset` |
| `index` | the index colour of this dataset's site: one colour as `"#rrggbb"`, or `{"color", "dark", "tint", "soft"}`. The build works out what is not given and refuses a colour that can't be read (below) | the brand's green |
| `dataset_code_pattern` | what a dataset number looks like, as a pattern (`^[0-9]{6}$`): the findings list then looks a number up exactly and leads to the dataset's page | datasets have no number to look up |
| `lookup_example` | the example in the lookup field | `F1` |
| `finding_label`, `finding_form` | the label of an issue that is a finding, and the file name of its form in `.github/ISSUE_TEMPLATE/`. The form's field for the release is headed "*provider* release it was observed in" | `finding`, `data-finding.yml` |
| `finding_submission_url` | Optional public HTTPS intake address for findings when the project uses a different submission route. The homepage and dataset pages use this URL as given. | omit to use the issue template |
| `older_numbering_until`, `older_numbering_note` | the last finding number of an older numbering, and a sentence about it for the table of findings | this repository's number; a sibling sets `0` |
| `ledger_notes` | sentences for the head of the table of findings (`ledger.md`) | none |
| `download` | how a file of a build is handed out: `{title, intro, points, more, accept, cancel, page, anchor, free}`. A link to a file then asks first: it leads to `page#anchor`, and `assets/download.js` shows these words in a dialog and hands out the file only when the reader accepts. `free` names files that hold no data (a manifest), linked as they are. See "The walk through a run" | a file is linked as it is |
| `patched_page`, `run` | the page about the patched copy, where a site has one (other pages then lead to it), and the workflow whose last run a page walks through (see "The walk through a run") | no such page; no run |
| `build_navigation` | a second row of navigation over the pages of the build: `comparison` (what the comparison of the last run is called), `pages` (`{page: label}`: more pages of the row), `order` (pages the row shows first, in this order), `on_home` (the home page shows the row too). `parent` is the page of `nav` the row hangs under; that page is marked in the main navigation on every page of the row, and the row starts with it. `labels` (`{page: label}`) names any page of the row: by default the parent is "Overview", and the walk through the run, where it is not the parent, has the title of its page. A site that shows two releases, the newest first, sets `parent` to the page of the newest and names both in `labels` | no second row; `parent`: the walk through the run |
| `nav`, `footer`, `documents`, `redirects` | the pages of the site | required |

The shared files, which a sibling copies as they are:

- `scripts/build_site.py`, `scripts/check_site.py`, `scripts/community.py`, `scripts/triage.py`, `scripts/intake.py`, `scripts/sync.py`, `scripts/github_api.py`, `scripts/last_run.py`, `scripts/shared_files.py` and the folders `scripts/sitebuild` and `scripts/runrecord`;
- `site/style.css`, and of `site/assets`: `list.js`, `register.js`, `comparison.js`, `comparison.css`, `replay.js`, `download.js`, `before-after.js`, `before-after.css`, `review.js`, `nunito-latin.woff2`, `OFL.txt`, `dds-logo.svg`, `favicon-32x32.png`;
- the folder `schema`, and `docs/before-after.md`.

### Shared with the sibling repositories

`site/shared-sets.json` is the one list of what is shared. It names the files in sets, so that a repository takes what fits it:

| Set | What it is | Who takes it |
|---|---|---|
| `site` | Everything above: the records and their checks, the intake, the build, the stylesheet, the walk through a run, the page of a comparison. | A repository whose site is this one, with its own configuration and pages. |
| `before-after` | The comparison of two sets of results alone: the format and the counting, the six classes of a value against what was claimed, the page without a frame, its script and styles, `docs/before-after.md`. | A repository whose site has a frame of its own. |
| `review` | The review of a change: the index of builds, causes and compared pairs, its page and its script. It brings `before-after` with it. | A repository that builds more than two states and shows one cause at a time. |
| `run` | The formats of what a run keeps of itself (`scripts/runrecord`), without a page. | A repository that only writes such files. |
| `sharing` | `scripts/shared_files.py`. | Every repository that takes a set. |

The comparison (the sets `before-after` and `review`) has a home of its own since 16 November 2026, [sentier-dev/sentier-diagnostics](https://github.com/sentier-dev/sentier-diagnostics). Its format is changed there and no longer here, and a repository that wants the comparison waits for what that repository gives out; the two sets stay in this list until this repository itself takes the comparison from there. For everything else the rule below holds.

This repository is the source: a shared file is written and tested here. In a repository that takes a set, the files are copies and are never edited. Three commands do all of it:

```sh
python3 scripts/shared_files.py sets                                  # here: what each set holds
python3 scripts/shared_files.py take ../sentier-bafu --commit COMMIT --set before-after   # there: copy, and record in site/shared.json
python3 scripts/shared_files.py check                                 # there: the copies are the recorded files
```

- `take` writes the files as they are in that commit and records the commit, the sets and every file's checksum in the repository's own `site/shared.json`. A later `take` without `--set` takes the same sets again at a newer commit.
- `check` belongs in the repository's checks. It fails when a copy was edited or a file of a shared folder was added by hand. So a change to a shared file can only be made here, and every repository gets it with its next `take`.
- Here, `check` says whether every file a set names exists; the unit tests run it.
- The first time, a repository has no `scripts/shared_files.py` of this kind yet. It copies the script once by hand (`git -C ../sentier-bafu show COMMIT:scripts/shared_files.py > scripts/shared_files.py`) and then takes its sets, which bring the script with them from then on. A repository that took the whole site before the sets had names takes the set `site` without being told.
- Two things are the taking repository's own to settle: `docs/before-after.md` must not be ignored by its `.gitignore`, and a test of its own that lists its own scripts must no longer list `scripts/shared_files.py` among them.

To change a shared file: change it here, with its test; then, in each repository that takes the set, `take` the new commit in a pull request of its own. The tests of that repository say whether the change fits it.

Everything else is a repository's own: its configuration, its pages, its records, its issue forms and its workflows. `scripts/intake.py` reports the checks under the names that the repository's own `.github/workflows/checks.yml` gives its jobs.

What belongs to the patch tool and the build is not shared, and the shared files run without it: `src/`, `scripts/release_build/`, `scripts/build_release.py`, `scripts/export_release.py`, `scripts/patches_snapshot.py`, `site/patch-and-build.md`, `site/run-steps.json`, and the workflows `full-release.yml` and `release-build.yml`. The test builds its sibling from the shared files alone and starts the sibling's own copy of the scripts, so a shared file that reaches for one of these fails there.

### The walk through a run

A site can show the last run of one workflow of its repository, step by step and line for line. The shared files do all of it and know no dataset and no tool; a repository brings four things of its own.

1. `"run"` in `site/config.json`: `{"name": "Build", "workflow": "build.yml", "artifact": "build-results"}`. `name` is what a run is called on the page ("Build 4 of 14 November"). A workflow that also runs for a tag and then keeps its result under that tag adds `"tagged": {"job": "Keep", "tags": "v"}`: how the name of the job that keeps it begins, and how such a tag begins.
2. A workflow that starts its command through the shared wrapper, with the runner's own Python: `python3 scripts/runrecord/transcript.py --out transcript.json -- COMMAND`. The command names each step where it begins, `[name of the step] ...`. Afterwards `--keep transcript.json --into FOLDER` sets the transcript aside if a page can show it.
3. The run's own account, `run.json`, written by the command into the same folder, in the format `scripts/runrecord/summary.py` describes and checks: each step with its result, its time, its figures and its notes; what was in the run; what stands in the way of using its result. The folder is uploaded as the artifact the configuration names. A step that this place can't run by a rule (it needs a licence, a machine, a secret) has the status `not run here` and the reason: the page draws it as open, and the run is not failed for it.
4. `site/run-steps.json`: what each step does, in plain words and without a number, under the name the run gives the step (`short` for its button, `title`, `text`). A step without words is shown under its own name.

Where the workflow keeps runs under a tag (`"tagged"`), the record also holds the last run that was made for such a tag, when that is another run than the last one (`of_tag`). The page then holds both, and a switch above them chooses: the latest, which shows where the work stands, and the latest that has a tag, which is the one others should use. Each has ids of its own (`#run-step-N` and `#tag-run-step-N`), so a link to a step or a line opens the page on the right one. Without the script the two stand one after the other.

A page asks for the walk with `<!-- generated: last-run -->`. The Site workflow reads the run with the token of its job (`actions: read`). A site shows a run only if one of its pages asks for it: without such a page the build reads no run, `"run"` is not needed, and `api/v1/last-run.json` is not written.

**A run a page names.** A workflow that runs once for each release of a provider keeps each release's files apart: one artifact per release, named after the artifact of `"run"` and the release, `ARTIFACT-NAME` (`build-results-4.0`). A page asks for such a run with `<!-- generated: last-run NAME -->` and shows it as the last run is shown, with ids of its own (`#run-4-0-run-step-N`) and its record in a file of its own (`api/v1/last-run-NAME.json`). The page of each release then shows the run of its release. Nothing changes for a site whose pages name no run. `scripts/last_run.py --of NAME` reads such a run, and `scripts/build_site.py --last-run-of NAME=FILE` (repeatable) gives a saved record for it; a record for a run that no page names stops the build.

A run that did not happen on GitHub can be shown as well: `python3 scripts/last_run.py --local --summary run.json --transcript transcript.json --out record.json` makes its record from the two files, and `scripts/build_site.py --last-run record.json` builds a site with it. The page marks it: "Not a run on GitHub". Whether a published site may show such a record is the repository's own rule; a workflow that never passes `--last-run` never does.

**What a run compared.** A run that changes data can say what the change did to the results: it writes `before-after.json` into the same folder as `run.json`, in the format `scripts/runrecord/before_after.py` describes and checks. The build then writes a page for it, `before-after.html` (for the last run made for a tag, `tag-before-after.html`), and the step of the walk that the file names gets a button that leads there. The page is in no navigation and leads back to its step. It shows the file as it is: how many items moved in each indicator, what caused it, and the items that moved with their results before and after. [docs/before-after.md](../docs/before-after.md) says how to read it and how a run writes one. A run that wrote no such file has no such page.

**One cause at a time.** A run that built more than two states can say which pairs of them it compared: it writes `review.json` (`scripts/runrecord/review.py`) beside its comparison, and for each pair a comparison of its own, named as the index names the pair's page (`NAME.html` is the file `NAME.json`). The build then writes `review.html`, a page for each pair, and the same files under `api/v1/`; the step of the walk gets a second button, "One cause at a time". On that page a reader ticks causes and is shown the two builds that differ by exactly those, or told which build is missing. A page of a pair leads back to the review. A record holds at most 40 such comparisons. A pair whose file is missing or of another shape has no page, and the rest is shown.

A finding names its datasets by number (`code`, a whole number). Where the datasets of a provider have no number, a finding lists none and says in `scope` what it is about.

**Files of a build.** A file the run lists (`files` in its account) is offered for download only where a build with a tag holds the very same bytes: GitHub gives each file it keeps a SHA-256, and the page compares it with the run's. A file of a newer run with the same name is other bytes and is not offered in its place. Where the site sets `download`, every link to such a file, in the table, in the box beside the text and in the run's own note of it, asks first. Nothing about the click is recorded. Without the script the link leads to the terms and hands out nothing.

**A preview on a fork.** GitHub starts a workflow by hand or on a schedule only if the workflow is on the repository's default branch. A fork that previews the site and the walk therefore needs three settings: the branch that holds the workflows is its default branch, Pages is built by a workflow, and that branch may deploy to the `github-pages` environment. The Site workflow passes `--source-repository` and `--source-ref` to the build, so that links to source files lead to the branch that was built: a file that only the fork's branch has is then found.

### The index colour

Every Sentier dataset site has the same frame: the logo, the paper, the type. The index colour marks which dataset a reader is on: a band over the masthead, the current item of the navigation, headings, links, buttons, the focus ring, and the dark stage of the walk through a run. Three signals stay the same on every site and are never the index colour: amber for waiting, red-brown for failed, green for good.

The stylesheet reads the colour from four tokens (`--index`, `--index-dark`, `--index-soft`, `--index-tint`). A site that sets `index` gets one rule on every page that sets them, and `scripts/sitebuild/theme.py` checks the colour before anything is written:

| Pair | Least contrast |
|---|---|
| the colour on the paper and on a card; white on the colour | 4.5 to 1 |
| the stage's text on the dark colour | 7 to 1 |
| the dark colour on the tint | 4.5 to 1 |
| the soft colour on the dark colour (marks, never text) | 3 to 1 |

The hue of the colour may not lie between 345 and 60 degrees, where amber and red-brown are: a reader would take the site's colour for a status. A grey passes, whatever its hue.

## Prose pages

A prose page is a Markdown file named under `documents` in `site/config.json`:

```json
{"title": "Take part", "source": "site/take-part.md", "page": "take-part.html", "description": "One sentence for search engines."}
```

`title` is the browser title, `description` the meta description. `also` lists other source paths that lead to the same page (for a source that was renamed). A page with three or more second-level headings gets "On this page" beside it; a page that holds a list of records takes the full width instead.

### Generated blocks

A comment on a line of its own is replaced by a generated block. Both forms work: `<!-- patch-table -->` and `<!-- generated: patch-table -->`.

| Marker | What it puts there |
|---|---|
| `findings-list` | the findings list with its status links, search, filters and sorting |
| `contributions-list` | the contributions list with search and a status filter |
| `status-tracker` | the five steps of a finding's path with the number of findings that wait after each, and the two statuses off the path |
| `status-vocabulary` | every status with its meter and the sentence that explains it |
| `feedback-lists` | reported without answer, answered, resolved, repeated and not yet reported, each as a count and a list; then the reports by date |
| `second-measurement-list` | the five findings that have waited longest for a second measurement, and a link to all of them |
| `recent-changes` | the five newest dated steps |
| `patch-table` | every community patch from `community/patches.json`, which `scripts/patches_snapshot.py` writes from the patch registry: what it does, the finding it answers, who wrote it, who authorised it |
| `last-run` | the last run of the workflow that `"run"` in the configuration names, as the opening of a page: which run it is and whether it worked, then the run step by step (what each step does, the run's figures and notes for it, every line it printed), and the three answers: did it work, what is blocking, what was in it. What precedes the marker and the block itself stand above the page's two columns, over the full width; "On this page" begins below. What a step does is told in `site/run-steps.json`, in plain words and without a number: every figure is one the run states in its own account (`run.json`). The lines are the run's, character for character: they wrap, and a reader can have each on one line, take the whole window for them, copy them, or point at one (the time of a line is its link, `#run-line-N`). The run prints no colour; the name of a step, a command, a word that says how something ended and a checksum are told apart by the page, by the words alone, and no character is added or taken. One button replays the run, and while it plays goes to its end: nothing is paused, because the end is the page as it is. The steps are the run's own and the page adds none: what the run prints after its last step stands with that step, and whether a run made for a tag was kept under it is said with the answers. Read by `scripts/last_run.py` from GitHub when the site is built; `--last-run FILE` gives a saved record instead, and `--offline` builds without one. `<!-- generated: last-run NAME -->` shows the run of the same workflow that keeps its files in the artifact `ARTIFACT-NAME`, one release of several, say (see "A run a page names"). `--built-by OWNER/NAME` names the repository whose runs are read; a copy built by another repository than the site's own carries a preview notice on every page |
| `build-files` | the builds that have a tag, with the files each holds, and the files of the last run with size, checksum and where they can be had. Nothing is offered for download that no tagged build holds. The same files stand, small, beside the text under "On this page" once the reader has scrolled past this block |
| `data-files` | the machine-readable files with links |
| `lookup` | the field that looks up a dataset code, a finding number or a word |

Use `findings-list` and `contributions-list` once per page. A comment with any other text stays a comment.

### Counts

A number that follows the records is never typed. `<!-- count:NAME -->` anywhere in a sentence, a list or a table cell becomes the number:

`findings`, `contributions`, `patches`, `patches-with-finding`, `patches-without-finding`, `findings-with-patch`, `datasets`, `releases`, and `status:KEY` for each status key (`status:filed`, `status:confirmed`, `status:sent`, `status:answered`, `status:fixed`, `status:not-a-defect`, `status:withdrawn`).

An unknown name stops the build.

### Links

Write links as they work on GitHub; the build resolves them.

- To another page source (`take-part.md`, `../docs/terms-of-use.md`): the page built from it.
- To a record (`../community/findings/0/F3.json`): that record's page. A record that is not there stops the build.
- To a file of the built site, named from the `site/` folder (`feed.xml`, `api/v1/findings.json`, `changes.html`, `releases/2026-v1.html`, `datasets/188725.html`): that file. A file the site does not have stops the build.
- To a status in the findings list: `findings.md#stage-filed` (the keys of the table under "Words"). The anchor always exists.
- To anything else in the repository: the file on GitHub.

### Tables and step lists

A table becomes labelled rows on a narrow screen; nothing scrolls sideways. Keep a table to four columns where possible (five or more stack already on a tablet). A first column of short labels stays on one line. A first cell that starts with a bold key of up to three characters (`**A**`) shows the key as a tile.

A table whose first heading is `Step` becomes a numbered step list: the first column is the step's name (a leading "1." is dropped), the last column its state, the columns between its text. The state decides the mark:

| State text | Mark |
|---|---|
| starts with "Works", "Done" or "N patches", without "not", "only", "except", "but" or "part" | works |
| "Planned", "Does not exist …", "Not started" | does not exist yet |
| anything else | works in part |

To say it outright, start the state with `ok:`, `part:` or `todo:`; the prefix is not shown.

### Assessment of a contribution

`assessments` in `site/config.json` names, per contribution, the Markdown files shown as the "Assessment" section of its page, in order. Their headings are lowered by two levels. A link to such a file from another page leads to the contribution's page.

## Words

The public word for where a finding stands is **status**, and the site shows it in words. The keys below stay inside the code, the JSON, `data-stage` attributes and the anchors `#stage-<key>`. Texts carry a `{provider}` placeholder; the name comes from `provider` in `site/config.json`.

| Key | Status shown | Reached when the record has |
|---|---|---|
| `filed` | Needs a second measurement | nothing but `reported` |
| `confirmed` | Repeated, not yet reported | `repeated` with result `reproduced`, by someone other than the reporter |
| `sent` | Reported to BAFU | `sent` |
| `answered` | Answered by BAFU | `answer` |
| `fixed` | Resolved | `fixed_in` |
| `not-a-defect` | For information | `closed.as = "not-a-defect"` |
| `withdrawn` | Withdrawn | `closed.as = "withdrawn"` |

The status is the first that applies of `closed`, `fixed_in`, `answer`, `sent`, `repeated`; otherwise the finding is `filed`. A community patch and BAFU's answer are facts beside the status, never a status.

The tracker shows the five steps of the path, in these words wherever it appears: Measured, Repeated, Reported to BAFU, Answered by BAFU, Resolved. A step is shown as done only when the record holds its evidence. A step without evidence that a later step has passed says "not recorded". The feedback is continuous and not tied to BAFU's releases: a finding is resolved once a BAFU release covers the point, and no generated text frames the path as waiting for a release or says what BAFU will do.

Generated text follows the house style: British spelling; "12 October 2026" in prose and "12 Oct 2026" in lists, always inside `<time datetime>`; no person's name except the author and the authoriser of a community patch, as the registry gives them; never stage, triage, ledger, layer, upstream, provider, candidate or fix (except "import fix") for the site's own things.

Provider releases are a fixed list in `site/config.json` (`releases`: id and name, and `archive_sha256` where the patch tool downloads the release, so that the manifest of a patched copy can name it). Records name releases by id; registering a new BAFU release is one entry there.

`older_numbering_until` in `site/config.json` is the last finding number of an older numbering: above it, the id of a finding is F followed by the number of its issue. It is 47 here, and 47 when the key is absent. A repository whose findings are numbered by their issues from the first one sets it to 0.

## The findings list

`findings.html` holds the 50 most recently changed findings as HTML. `findings/index.json` holds one compact array per finding, in the same order; the script loads it on first use of the search, a filter, a sort or "Show more" and draws rows from it. The state is in the address and can be linked: `findings.html?q=188725&status=filed&release=2026-v1&kind=defect&patch=1&sort=waiting`. A finding number (`F12`) and a six-digit dataset code match exactly; any other word matches anywhere in the row. Addresses of the earlier site (`#stage-…`, `#F12`) keep working.

Without JavaScript the page shows the 50 rows; a status link still filters them (the stylesheet hides the other rows), and a note leads to the complete table (`ledger.md`), `api/v1/findings.json` and the release pages.

`findings/index.json` serves the page and is not part of `api/v1`; tools read `api/v1/findings.json`.

## Interface for page builders

Everything a page needs comes from two modules. Neither is specific to a template.

`scripts/community.py` (records, standard library only):

| Call | Gives |
|---|---|
| `problems(root)` | `(errors, notes, summary)`: every error in the records. The build refuses on any. |
| `load_config(root)` | `provider`, `repository`, `site_url`, `releases`, `stale_after_days`, `older_numbering_until` |
| `load_findings(root)` | every finding record in number order; `record.path` is its file in the repository |
| `load_contributions(root)` | every contribution record; `record.path` likewise |
| `load_patches(root)` | `community/patches.json`: the community patches with the findings they answer, as the patch registry has them |
| `stage(record)` | the status key of a finding |
| `STATUSES`, `statuses(provider)` | the vocabulary in path order: `key`, `label`, `description` (one sentence, true of every finding with that status) |
| `status_label(key, provider)`, `status_description(key, provider)` | the words for one key |
| `KINDS`, `OUTCOMES`, `DATASET_ROLES` | kind of a finding, outcome of BAFU's answer, role of a listed dataset, each with its words |
| `CONTRIBUTION_CLASSES`, `CONTRIBUTION_GROUPS` | class of a contribution; the group says whether it can enter the patched copy or stands beside BAFU's numbers |
| `evidence(record)` | the dated evidence of a record, oldest first: `(date, name, block)` |
| `last_change(record)` | date of the newest evidence: when the finding changed, not when its issue did |
| `waiting_since(record)` | that date while the finding is still on the path; `None` once it is resolved or closed |
| `changes(findings)` | every dated event of every finding, newest first: the changes page and the feed |
| `related(findings)` | `{id: [ids]}` in both directions; a record names a relation on one side only |
| `patches_by_finding(patches)`, `patches_without_finding(patches)` | the join of patches and findings |
| `dataset_index(findings, patches)` | `{code: {name, location, findings: [{id, role}], patches}}` |
| `release_index(findings, config)` | `{release id: {name, findings, corrected}}` |
| `concerns(record)`, `release_names(record, config)`, `discussion_links(record, repository)` | one-line texts and links for lists |
| `index_text(findings, config)` | the one-line-per-finding table published as `ledger.md` |

`scripts/triage.py` (records joined with the tracker):

| Call | Gives |
|---|---|
| `load_issues(repository, snapshot, offline, require)` | the finding issues from GitHub or a snapshot |
| `assemble(findings, repository, issues, patches)` | `findings`: every record as a dict plus `stage`, `path`, `tracker` (the issue's data or `None`), `steps`, `patches`, `related`, `changed`, `waiting_since`; `counts` by status key; `unlisted`: finding issues without a record; `without_issue`; `label_differences` |
| `steps(record)` | the five steps of the path as `{key, state, block}`; `state` is `done`, `now`, `help`, `unrecorded` or `todo` |
| `expected_labels(stage)` | the labels a record's issue should carry |

`label_differences` is for maintainers and for a job that writes labels from records. The housekeeping page names the issues; the build log names the labels to add and to remove.

A dataset in a record has a `role`: `subject` (the default: the observation is in this dataset), `affected` (a consumer whose result changes) or `named` (a supplier or a comparison the text names). The dataset index carries all three, so a lookup by code cannot miss; a page decides which to show.

## Machine-readable outputs

Coordination data only; no inventory rows.

| File | Content |
|---|---|
| `api/v1/findings.json` | the status vocabulary and one entry per finding: `id`, `issue`, `title`, `kind`, `status`, `status_label`, `datasets` (codes), `scope`, `releases`, `patches`, `answer_outcome`, the date of each step, `changed`, `waiting_since`, `url`, `json` |
| `api/v1/findings/F<n>.json` | the full record and what is derived from it: status, patches, related findings, dates, the issue's activity |
| `api/v1/datasets.json` | `{code: {name, location, findings: [{id, role}], patches}}` |
| `api/v1/contributions.json` | the classes and one entry per contribution |
| `api/v1/status.json` | counts by status and the identity of the build |
| `schema/finding.schema.json`, `schema/contribution.schema.json` | the JSON Schema of the records, the same files `community.py check` validates against |
| `ledger.md` | the one-line-per-finding table |
| `feed.xml` | the 100 newest dated steps as an Atom feed |
| `sitemap.xml` | every page |
| `findings.json`, `status.json` | at the root, in their earlier shape, for readers that have not moved to `api/v1` |

Inside `api/v1` a field is never renamed or removed; fields may be added. A change that breaks a reader gets `api/v2` beside it.
