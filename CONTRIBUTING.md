# Contributing

This file is for people who change this repository: its records, its site or its scripts. To report a finding, verify one or propose a contribution, start on the site's [Contribute](https://sentier-dev.github.io/sentier-bafu/take-part.html) page.

Open an issue or a pull request. For a contribution, name the BAFU release and the exact version of what you propose, and give public evidence, the steps to apply it beside BAFU's release, the results of the checks and the positions of the people involved. Start from the templates in [`community/templates/`](community/templates/). Keep objections on record.

The [Sources register](site/sources.md) collects the public material behind a case. Before adding another source, look for an existing report, database or inventory and reuse its identifier. For additional public evidence, add its title, kind, public URL and related case identifiers to `community/sources.json`. The register links each source to every case that cites it.

Use the [case register](site/cases.md) to find the numbered observation. Record the independent measurement and provider response in the finding record, with their dates and public evidence. Carry that finding number into any proposed patch and its checks. The [contribution workflow](community/workflow.md) describes how to record review and authorisation. The [feedback page](site/feedback.md) reads the recorded reporting dates and answers.

## Check a change

Run the checks that fit your change before you open a pull request. This section is the one place that lists them. The workflows run the same commands, and a test compares the two lists. [docs/automation.md](docs/automation.md) says which workflow runs what.

The checks use three environments. All of them need [uv](https://docs.astral.sh/uv/).

- The records, the site and their tests need Python 3.12 and the `markdown` package. They run outside the package project, with `uv run --no-project --python 3.12`.
- This repository's project has two packages: the patch tool (`src/bafu_community_fixes`) and what the build adds to the Brightway installer (`src/bafu_brightway`). They share Python 3.14, one `pyproject.toml` and one lock. `uv sync --locked` installs the patch tool alone, which is all it needs. `uv sync --locked --extra brightway` adds the installer itself, [sentier-brightway](https://github.com/sentier-dev/sentier-brightway), pinned by commit, and what it needs (pandas, bw2data and others). This repository ships no copy of the installer.
- The build of a Brightway database uses that environment with the extra, and makes one more for sentier-importers at the version pinned in `scripts/release_build/pins.toml`.

### Records, site and unit tests

```sh
uv run --no-project --python 3.12 python scripts/community.py check
uv run --no-project --python 3.12 --with-requirements site/requirements.txt --with pyyaml==6.0.2 python -m unittest discover -s community/tests
uv run --no-project --python 3.12 python scripts/build_checks.py community/templates/build-audit.json
uv run --no-project --python 3.12 --with pandas==2.2.3 --with pyarrow==19.0.1 python -m unittest discover -s registry-tests
uv run --no-project --python 3.12 --with markdown==3.7 python scripts/build_site.py --offline --out _site
uv run --no-project --python 3.12 python scripts/check_site.py _site
uv run --no-project --python 3.12 --with markdown==3.7 --with pyyaml==6.0.2 python community/tests/lifecycle_steps.py
```

- `check` validates every finding record and every contribution record, and it compares [`community/patches.json`](community/patches.json) with the patches in `src/bafu_community_fixes/patches/`. It names the file and the rule that a record breaks.
- The unit tests read frozen copies of the records, so that a real finding can move on without a test being edited. Without the `markdown` package the tests of the site are skipped.
- `build_checks.py` checks a build audit. The template is an example of the format, not a measured build.
- The tests in `registry-tests/` check the export audit. They need other packages, so they run apart.
- The site is built from the records alone and then checked: every local link, and no data file in the output.
- `lifecycle_steps.py` takes each step of a finding's life on a copy of the repository (a new record, a second measurement, a report, an answer, a correction, a withdrawal, a new release, a new patch) and runs the unit tests on the copy.

### The patch tool

```sh
uv sync --locked
uv run ruff check
uv run ruff format --check
uv run pytest
uv run python scripts/community.py check
rev="$(git log -1 --format=%H -- docs/plans/bafu-community/integration-receipt.json)"
uv run --no-project --python 3.12 python scripts/check_integration_receipt.py --rev "$rev"
```

- `ruff` checks every Python file the project's settings cover: the patch tool, the installer and the scripts.
- The tests run on a small made-up dataset, in an environment without the installer's dependencies. They need none of BAFU's data.
- The second `check` runs where the patch tool is installed. It compares `community/patches.json` with the patches as the tool itself lists them. The first one reads the patch files without the tool.
- The last two lines check the receipt that accounts for every file of the two repositories that were brought together here. The check needs the whole history (`git fetch --unshallow` in a shallow clone).

### The Brightway installer

```sh
uv sync --locked --extra brightway
uv run --no-sync pytest installer-tests
```

- `src/bafu_brightway` calls the installer and adds the countries' factors, the second linking, the build's own data pins and a report ([docs/brightway-installer.md](docs/brightway-installer.md)). Its tests are in `installer-tests/` and need the `brightway` extra, so `uv run pytest` alone does not run them. A change to the installer itself is a pull request to sentier-brightway; the pin in `pyproject.toml` then moves.
- The tests build a made-up data root. They need none of BAFU's data and download nothing.
- `uv sync --locked` without the extra removes the installer's dependencies again. With the extra installed, the patch tool's commands above run as before.

### The build, on a made-up release

These tests build a Brightway database and the exports from eight made-up datasets. They need none of BAFU's data. The first command clones [sentier-importers](https://github.com/sentier-dev/sentier-importers) at its pinned version into `output/tools` and downloads 37 MB of pinned flow lists and impact methods. The patch tool and the installer run from the project's environment with the `brightway` extra (`uv sync --locked --extra brightway`, above), and so does the second command. The three variables belong to the first command alone: with them set, the second command would build everything a second time.

```sh
RELEASE_BUILD_WHOLE_PATH=1 RELEASE_BUILD_TOOLS=output/tools RELEASE_BUILD_PINNED_DATA=output/pinned-data \
  uv run --no-project --python 3.12 python -m unittest discover -s release-build-tests -p test_whole_path.py
uv run --no-sync python -m unittest discover -s release-build-tests
uv run --no-project --python 3.12 --with-requirements export-tests/requirements.txt pytest export-tests
uv run --no-project --python 3.12 python scripts/build_brightway_flows_targets.py --check
```

The last command downloads two files of Brightway Flows 1.1.0 from Zenodo (62 MB) and checks that `scripts/release_build/brightway-flows-targets-bafu-2026-v1.csv`, which the build's second way of linking flows reads, is what they give.

### On BAFU's release

These commands download BAFU's release (about 37 MB) and check it against a known checksum. BAFU's Terms of Use apply to it and to everything built from it: read [docs/terms-of-use.md](docs/terms-of-use.md), and keep `output/` on your machine.

```sh
uv run --no-sync bafu-fixes run latest output/patched --strict --summary output/summary.json
uv run --no-sync python scripts/check_patched_release.py output/patched --summary output/summary.json
uv run --no-sync python scripts/full_release_table.py output/summary.json --check
uv run --no-project --python 3.12 python scripts/build_release.py release latest output/release-run
```

- The first three lines apply the import fixes and every community patch, check the files that were written, and print what each patch changed. A pull request that touches the patch tool runs them for its own version and for the version it starts from.
- The last line runs everything: a Brightway database of BAFU's release and one of the patched copy, their checks and their comparison, the exports with a read-back of each file, and a manifest. It starts in an empty folder. [docs/release-build.md](docs/release-build.md) describes each step.

## Build the site

```sh
uv run --no-project --python 3.12 --with markdown==3.7 python scripts/build_site.py --offline --out _site
python3 -m http.server 8765 --bind 127.0.0.1 --directory _site
```

The build refuses to write anything while a record is invalid. `--offline` builds from the records alone; without it the build also reads the comment counts of the issues from GitHub. [site/README.md](site/README.md) describes the build.

## Add or change a record

- **A finding** is one file in [`community/findings/`](community/findings/README.md). A pull request that adds a finding adds that one file. Evidence is added with the commands `repeat`, `send`, `answer`, `fixed` and `close` of `scripts/community.py`; that README shows each of them. Nobody writes a status: it is computed from the evidence.
- **A contribution** is one file in `community/contributions/`. [community/workflow.md](community/workflow.md) describes the record, the steps and the comparison of two builds. A contribution that changes the inventory also has a file in [`community/layers/`](community/layers/README.md), which its record names.
- **A community patch** is one file in `src/bafu_community_fixes/patches/`, with its test. The next section says how to start one. Do not copy a patch into a finding record.

## Write a community patch

```sh
uv run python scripts/new_patch.py storage-pump-wind --finding F14
python3 scripts/patches_snapshot.py
```

The first command creates the patch and its test with the next free number. The patch names the finding it answers; a patch that answers no finding is started with `--no-finding`. [docs/patch-tool.md](docs/patch-tool.md#writing-a-patch) explains how to write the patch, how to name its author and the person who authorised it, and where supporting data goes. Leave `authorised_by` out until the patch is approved: the tool applies the patch and marks it as not yet authorised, and a release is not published while such a patch changes data.

The second command writes [`community/patches.json`](community/patches.json) from the patches in the repository. The site reads the patches from that file. Never edit it by hand: `check` fails while it differs from the patches.

A pull request for a patch holds three files: the patch, its test and `community/patches.json`. Its checks run the patch on BAFU's release and show what it changes there.

The Brightway Flows data in `src/bafu_community_fixes/data/` is rebuilt with its script, not edited (see [its README](src/bafu_community_fixes/data/README.md)).

## House style for records

Records are published: the site shows their text, and the JSON files carry it. New records follow this style. Older records are brought in line when they are next edited.

### Title of a finding

1. The form is `<what it is about>: <what the data says>`. The subject comes first, in plain words.
2. One observation per title. A second observation is a second finding.
3. At most 80 characters.
4. The title states what was observed. It names no cause, no remedy and no status.
5. No dataset codes. The record lists the datasets, and the site shows them under the title.
6. At most two numbers, as plain decimals with a unit.
7. A question mark only when the finding is a question to BAFU.
8. Sentence case, no full stop.

Example, the title of F2: `Refrigerant R134a: HFC, HCFC and CFC emissions exactly 10× the ecoinvent process`.

### Observation

1. Only the observation. BAFU's answer, the community patch, the history and the next step have their own fields.
2. Four parts, in this order, in full sentences: what the data says (value, unit, where); what it was compared with; what it affects, if known; the question to BAFU, if there is one.
3. One idea per sentence. At most about 120 words. Longer material goes into the notes.
4. Several datasets: one value per dataset with its location. Do not write values as a slashed row.
5. Names of datasets and flows in code style, with the dataset code in brackets after the name.
6. Present tense for the data ("The dataset declares …"), past tense for what was done.
7. Say what was not measured.
8. Quote dataset codes, names and single values. Never quote text from BAFU's LCI reports.

### Next step

One or two sentences that start with what happens next, for example: "A second person verifies the finding on BAFU's release files. Then the finding is reported to BAFU." Name no label and no internal state.

### Title of a contribution

A noun phrase that names the thing proposed, at most 90 characters. No verb of intent such as "validate" or "integrate", and no person's name.

### Dates, numbers and spelling

- Date fields hold `2026-10-12`. In text, write "12 October 2026".
- Numbers are plain decimals with a unit: "0.00043 tkm/kg", not "4.3E-4". Write "5%" without a space. Write CO₂, SO₂, m³ and Nm³.
- British spelling: authorised, characterisation, behaviour, licence (the noun).
- Full sentences. No "we" and no "our": a record does not say who "we" is.

### Words

| For | Write |
|---|---|
| Where a finding stands | its **status**, in the words the site shows, such as "Awaiting verification" |
| A community change to the files | a **community patch** ("patch 0001") |
| A preparation that every reader of the files needs | an **import fix** |
| What BAFU publishes to put something right | a **correction** ("corrected by BAFU") |
| The whole | **the database** (first mention: the BAFU/UVEK life-cycle inventory database) |
| One process in it | a **dataset** |
| A release | **BAFU:2026 v1** |
| Checking a finding again | a **verification**; to **verify the finding** (not "measurement": an issue in a database is already there) |
| Telling BAFU | to **report to BAFU** |
| What BAFU said | **BAFU's answer** |

These words are not used in a record or on the site: stage, triage, ledger, layer, upstream, provider, candidate, and fix or fixed for anything but an import fix.

### People and sources

- BAFU's answer is summarised, never quoted. It is attributed to BAFU and names no person. Do not mention private correspondence.
- A record names a person only as the reporter, as the person who verified a finding, or as the author or the authoriser of a community patch.
- Record text is Markdown. It holds no raw HTML, no image and no heading, and every link is a full `https://` address. `check` refuses anything else.

## Work done with an AI agent

These rules are stated in this repository today.

- Work done with an AI agent says so.
- People review and merge. A person reviews every pull request that adds or changes a record.
- A community patch names its author and the person who authorised it. The authorisation is a named person's recorded approval.
- Nobody is named as a reviewer or contact without their agreement.
- An agent reads [AGENTS.md](AGENTS.md) and [CONTEXT.md](CONTEXT.md) before it changes this repository.

## Data and confidential material

BAFU's data stays under BAFU's Terms of Use: read [docs/terms-of-use.md](docs/terms-of-use.md). Commit no inventory files. Keep restricted exports, generated datasets and confidential notes in local folders that are not committed: `.local/`, `inputs/`, `output/`, `cache/` and `notes/private/` are ignored.
