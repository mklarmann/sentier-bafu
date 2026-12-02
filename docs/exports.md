# Exports of the patched copy

`scripts/export_release.py` turns a Brightway build of the patched copy into files for
openLCA, SimaPro and Brightway, each with its provenance. It also packs the patched copy in
the format BAFU's release comes in, ecoSpold v1, with the same provenance. It is the last
step of a build and runs outside the package project, on its own pinned requirements.

The writers come from [bw-interchange-export](https://gitlab.com/eos-lci/bw-interchange-export)
(MIT), pinned by commit in the script. The step adds what BAFU's
[Terms of Use](terms-of-use.md) ask of anything passed on: the credit, the *Modified Data*
label and the record of modifications.

## Run it

As the last steps of the whole path, for the patched copy and for every contribution
built beside it (see [The whole path](release-build.md)):

```sh
python3 scripts/build_release.py release path/to/bafu-2026-v1 output/run
```

Or on its own, on a database that `build_release.py build` wrote. The build's `build.json`
names everything the step needs under `export`:

```sh
uv run --locked --python 3.12 scripts/export_release.py \
    --brightway-dir output/patched/brightway --project bafu-2026-v1-patched \
    --database bafu-2026-v1-patched --database ef-3.1-biosphere \
    --database bafu-2026-v1-patched-residual \
    --summary output/patched/release-summary.json \
    --extra-steps output/patched/build-steps.json \
    --release "BAFU:2026 v1" --name bafu-2026-v1-patched --out output/exports
```

Add `--ecospold output/patched/release`, the folder the patch run wrote, to get the
ecoSpold v1 archive too. The whole path always does, for the patched copy.

The script names its requirements at its top, and `scripts/export_release.py.lock` pins them
with everything they pull in. `--locked` uses exactly those versions and stops when the lock
no longer fits the requirements. After changing a requirement, write the lock again:

```sh
uv lock --script scripts/export_release.py --python 3.12
```

`--brightway-dir` is required: the step reads only the Brightway folder you name and never
the projects in the default location. The output folder must be new or empty. `--summary`
is the run summary of the patch tool (`bafu-fixes run --summary`); the address and the
checksum of BAFU's release are taken from it. The step runs on Python 3.12.

The step exports only a database that says what it is. It refuses, before it writes
anything:

- a database without the build's marker (`release_build` in its metadata, label
  *Modified Data*), or one whose marker says it was built from other files than the run
  summary describes;
- a record that names a changed dataset the database does not have;
- exchanges that point at a database you did not name (the writers would drop the rows).

A build with a tag keeps the export files under its tag on GitHub, beside its manifest, with
BAFU's terms at the top of the tag's notes. The site asks the reader to accept those terms
before it links a file. That question is a notice in the page, not a gate: the tag's page on
GitHub lists the same files, and each downloads there, or by its address, without a question.
A build without a tag keeps no export file. A format that is held back (`HELD_BACK` in
`scripts/export_release.py`: today openLCA and ILCD, see below) is written and read back in
every build and is not among the files a tag keeps.

## Formats that are held back

Two formats are written and read back in every build and are not among its files: openLCA
and ILCD (`HELD_BACK` in `scripts/export_release.py`, each with its reason). Their files are
set aside in `held-back/`, the manifest lists them under `held_back` and not under `files`,
and a tag does not keep them.

- **openLCA.** The read-back compares the direction of every elementary exchange: an input
  for a flow taken from nature (a flow whose declared section is "Resources"), an output for
  every other. The writer marks every elementary exchange as an input, emissions too, so the
  read-back finds a difference in every dataset that emits something. The file is the
  database in every other respect the read-back compares.
- **ILCD.** The read-back counts the datasets and searches each for the credit and the label.
  It compares no exchange, so the manifest says `"counted"` for it, never `true`. Its writer
  takes the direction of an exchange from the sign of its amount.

The corrections are proposed upstream: for openLCA in
[bw-interchange-export!15](https://gitlab.com/eos-lci/bw-interchange-export/-/merge_requests/15),
for ILCD in [bw-ilcd-bridge!5](https://gitlab.com/eos-lci/bw-ilcd-bridge/-/merge_requests/5)
(`HELD_BACK_FIX`). The reason a build records for a held-back format names that change and
the version of the writer it ran (`held_reason`), and the notes of a tag print it, so a
reader of a tag sees why a format is missing and what would bring it back.

The list is strict. A format on it whose read-back compares every exchange and finds no
difference fails the step, with the words to take it off the list. So when the writers are
corrected and their pinned version moves, the build says so. A format that is held back
fails no run by its differences: it is not offered.

## What it writes

| File | For | Read with |
|---|---|---|
| `<name>.bw2package` | Brightway | `bw2io.BW2Package.import_file(path)` |
| `held-back/<name>-openlca.zip` | openLCA | its JSON-LD import. Held back: see below |
| `held-back/<name>-ilcd.zip` | ILCD readers | written by the same call; counted, not compared. Held back |
| `<name>-simapro.csv` | SimaPro | its CSV import |
| `<name>-ecospold1.zip` | readers of ecoSpold v1, BAFU's own format | an EcoSpold 1 import; `bafu-fixes` reads the files too |
| `MODIFICATIONS.md`, `MODIFICATIONS.json` | everyone | the record of modifications |
| `manifest.json`, `SHA256SUMS` | everyone | provenance, tool versions, checksums, checks |

The Brightway file is a `.bw2package` because it installs the datasets, with names and
metadata, into a Brightway project of the user's choice (tested with bw2data 4.8), and
because the two other writers read exactly this file: all three exports come from one
checksummed source. It does not replace the `registry/` and `bw_package/` files that
`bafu-brightway files` writes for calculating without a project.

## Where the provenance is

| | Credit and label | Ids of the modifications | Per dataset | Full record |
|---|---|---|---|---|
| Brightway | database metadata `provenance` | same | not written | `MODIFICATIONS.*` beside it; checksum in the metadata |
| openLCA | each process: restrictions | same | each process: description | `MODIFICATIONS.*` beside it |
| ILCD | each process: access restrictions | same | not written | `MODIFICATIONS.*` beside it |
| SimaPro | header, one literature reference | same | each process: comment | `MODIFICATIONS.*` beside it |
| ecoSpold v1 | each dataset: `bcf:dataset` (`label`, `credit`) and the start of its general comment | each dataset: `bcf:importFix`, `bcf:patch` | each dataset: the start of its general comment | `MODIFICATIONS.*` and `NOTICE.txt` inside the archive |

The per-dataset note says *Modified Data* on every dataset and names the steps that
changed it. The run summary names a changed dataset by its file, `process_<code>.xml`, and
the build gives the dataset that code, so the two are joined exactly; `MODIFICATIONS.json`
adds the name and location the database has. `manifest.json` counts how many datasets were
joined (11,601 of 11,947 in BAFU:2026 v1: every changed dataset).

None of the three formats has a place for the full record inside the file, so it travels
beside them. Keep the folder together when passing it on.

## Labels: units and compartments

The step gives the writers the labels of a declared table,
`scripts/release_build/export_labels.toml`. A label is a name. No amount is multiplied,
divided or dropped because of the table, and the manifest says so
(`labels.amounts_converted: 0`).

**Units.** One row per unit of BAFU's files (20 strings, two of them, `p` and `unit`, for
one thing), with what the Brightway build writes and what each format is given:

- openLCA and ILCD get the Brightway spelling, which their writer knows, for every unit but
  one. It has no unit named `normal cubic meter` or `Nm3` and refuses both. openLCA's
  reference data lists `Nm3` as a synonym of its unit `m3`, so these files write `cubic
  meter` and each such dataset's description says: "Unit in BAFU's release: Nm3. It is
  written here as cubic meter; the amounts are unchanged." 669 datasets are in `Nm3`.
- SimaPro gets BAFU's own unit symbols (`kg`, `kWh`, `Nm3`, `personkm`, …), each declared in
  the file's Units block.
- The Brightway package keeps the database's own spelling.

A unit that the table does not have and the JSON-LD writer does not know fails the openLCA
and ILCD formats; the other formats are still written.

**An input whose declared unit is another quantity than its supplier's** is written with
the amount the database holds, in the supplier's unit, with the declared unit in the
exchange's comment, and is listed in the manifest with the finding it belongs to. BAFU:2026
v1 has one: `Electricity, from natural gas` (FI) declares 0.0156738 kWh of a dataset whose
unit is MJ (finding F13). It is not converted and not dropped. 40 more inputs declare `m3`
for a dataset in `Nm3`: the same quantity by the table, counted in the manifest.

**Compartments.** The elementary flows of the build carry the three-level compartments of
the EF 3.1 flow list (`Emissions / Emissions to water / Emissions to fresh water`) or, for
flows without an EF 3.1 flow, BAFU's own (`emissions to water / river`). The SimaPro CSV
has one section per compartment. The table declares the section of each compartment; the
subcompartment written is the rest of the flow's compartment as the database has it. A
flow in use whose compartment is not declared fails the SimaPro format.

**Flows that share a name and a compartment.** SimaPro tells elementary flows apart by name
and compartment. 206 of the 1,927 elementary flows in use in BAFU:2026 v1 share both with
another flow in the build's flow list (for example five flows `Waste Heat` to `air`); in
the CSV each of them carries its code after its name, so that they stay different flows.

**Letters the SimaPro file can't hold.** A SimaPro CSV file is written in Windows-1252, and
the writer puts "?" for a character that encoding lacks: the flow would be read under
another name than it has, and the read-back refuses the file. So a name is written as the
encoding can hold it. A Greek letter is spelled out ("Γ-butyrolactone" is
"Gamma-butyrolactone"; mu is the micro sign, which the encoding has), and a character that
is another form of one the encoding has is written as that one ("CO₂" is "CO2"). The
manifest lists each flow written so (`simapro.flows_with_a_letter_spelled_out`). A character
that no rule writes fails the SimaPro format with the flow's name. No flow of BAFU:2026 v1
needs this under the build's own linking; under the second linking one does. The other
formats hold every name as the database has it. A name that is spelled out
and is then the name of another flow in the same compartment (`α-HCH` beside `alpha-HCH`)
stops the SimaPro export: the file could not be mapped back to the database.

**Flows in use.** The build's flow databases hold 93,154 elementary flows; the inventory
uses 1,927. The openLCA, ILCD and SimaPro files hold the flows in use. The Brightway
package holds the databases whole.

## The ecoSpold v1 archive

Nothing is converted for it. The patches are applied to BAFU's EcoSpold 1 files, and the
Brightway database of a build is made from the result. The archive holds those files, one
for every dataset, and the step adds one thing to each dataset: the label and the credit.
They are written twice, because one file can be passed on without the others:

- in the dataset's extension element, `<bcf:dataset label="Modified Data" credit="...">`,
  where the patch tool already lists the import fixes and patches that changed the dataset.
  A program reads the label there;
- at the start of the dataset's general comment (`referenceFunction/@generalComment`), which
  LCA tools show. BAFU's own comment follows, unchanged.

`MODIFICATIONS.md`, `MODIFICATIONS.json` and `NOTICE.txt` (the statement) travel inside the
archive. The same patched files give the same archive, byte for byte.

A contribution's database gets no ecoSpold v1 archive: a contribution changes the tables the
database is built from, and no EcoSpold 1 file holds its changes.

## What the step checks

After writing, every file is read back with an independent reader (`olca_schema`,
`bw_simapro_csv`, `bw2io`) and compared with the database: the same datasets, exchanges,
amounts and units; every link resolves, by provider in openLCA and by product name in
SimaPro; each elementary flow is in the section of its compartment; the credit and the
label are present; an input with a declared unit of another quantity carries its note.

The ecoSpold v1 archive is checked against the files it was packed from, because the
database was built from those. Before packing, the files must be the ones the run summary
describes (the same number, the same fingerprint). After packing, the archive is read back:
it holds one file for every dataset of the database and no other; every file is valid by
the EcoSpold 1 schema; every dataset carries the label, the credit and its note; and with
those taken off again, every file equals the file the patch run wrote, compared as canonical
XML. It is not compared exchange by exchange with the database.

Each format is written and checked on its own. One that can't be written, or that reads
back differently, is recorded in `manifest.json` under `formats` with the stage (`write` or
`read back`) and the reason; a file that could not be written is removed; the other formats
are still written and checked. If any format failed the step exits 1 and the manifest says
`"status": "failed"`.

## Measured on BAFU:2026 v1

The export of the patched database built by the whole path on 13 November 2026 (11,947
datasets, 420,063 exchanges, 1,927 elementary flows in use):

| File | Size | Read back |
|---|---:|---|
| `bafu-2026-v1-patched.bw2package` | 16.1 MB | every node of the three databases equal to the database; credit and label in the metadata |
| `bafu-2026-v1-patched-openlca.zip` | 48.3 MB | 11,947 processes and 13,874 flows; every exchange with its flow, unit, provider and amount; credit and label in every process. In that run the direction of an exchange was not yet compared; since 20 November 2026 it is, and the file is held back |
| `bafu-2026-v1-patched-ilcd.zip` | 54.8 MB | 11,947 process datasets counted; the credit and the label searched in each. Not compared exchange by exchange; held back |
| `bafu-2026-v1-patched-simapro.csv` | 50.9 MB | 11,947 processes; 114,291 input rows, each resolving to one product; 293,747 elementary rows with section, name, subcompartment, unit and amount |
| `bafu-2026-v1-patched-ecospold1.zip` | 46.8 MB | 11,947 files, one for every dataset of the database; each valid EcoSpold 1, with the label and the credit; with those taken off, each equal to the file the patch run wrote (267 MB in all, fingerprint `f08a6b23…0978`) |
| `MODIFICATIONS.json`, `MODIFICATIONS.md` | 4.3 MB, 19 kB | |

No difference was found in any of the first four, in each of three runs. The step took 188 s
and 3.0 GB at its peak in the first run (330 s in the two others, on a machine under load).
The ecoSpold v1 archive was added on 14 November 2026 and has been measured in one run,
build 8 on GitHub: written in 11 s, read back in 17 s, no difference.
The SimaPro file has 78 input rows fewer than the database has technosphere exchanges: an
input of a dataset's own product is not a row, it is subtracted from the product amount.

## What an export does not do yet

Read these before relying on a file. Each is pinned by a test in `export-tests/`.

- **Elementary flows keep Brightway's identity.** In openLCA they get ids minted from the
  database name and the node code; in SimaPro they get the Brightway names and
  subcompartments. They do not merge with EF 3.1 or with a tool's reference flows.
- **Units and flow properties are the file's own**, with minted ids. Imported into an
  openLCA database that has reference data, they sit beside it.
- **Every elementary exchange is written as an input** in the JSON-LD, emissions too. The
  read-back finds it, and the openLCA file is held back for it (see above).
- **An activity with a second product** is written as an allocated co-product, where
  Brightway credits the second product against its other producer. Scores differ. The
  BAFU:2026 v1 files have none: every dataset has one reference product and no co-product.
- **SimaPro product names** are `product | activity | location` (the writer's "linked"
  naming). With its default naming an input cannot be linked to one provider wherever two
  activities share a name, as 4,526 of the 11,947 BAFU:2026 v1 datasets do.
- **SimaPro's own names** for elementary flows, subcompartments and units are not used:
  the file keeps the names of the build, so it does not merge with SimaPro's flows.
- **The EF 3.1 methods are not in the files.** The step can write impact factors into the
  openLCA archive (`--methods-cf`); the build does not hand them over yet.
- **Not every file has the same checksum in two runs.** Measured on two independent runs
  at two revisions of this repository: the ILCD package and the SimaPro CSV were byte for
  byte the same. The Brightway package held the same 105,101 nodes, none differing, and
  differed in its metadata where that names this repository's revision. The openLCA archive
  differed: every dataset in it carries the time the patch run finished.
- **Formulas** of parameterised amounts are not written; the amounts are.
- **The ecoSpold v1 archive is not compared with the database exchange by exchange.** It is
  compared with the files the database was built from, and with the database by its
  datasets only. On the test data the same files give the same archive; on BAFU:2026 v1 its
  checksum has been measured in one run.
- **A contribution has no ecoSpold v1 archive.** Its changes exist in its database and in
  the four other formats.
- **No file has been imported into openLCA or SimaPro.** The checks read the files with
  independent parsers. Scores recomputed from the files equal Brightway's on the test
  database; that is a reading of the files, not a run of either tool. The ecoSpold v1
  archive has not been opened in a tool either.

## Tests

```sh
uv run --no-project --python 3.12 --with-requirements export-tests/requirements.txt \
    pytest export-tests
```

The ecoSpold v1 archive has tests of its own, on files that a real patch run wrote:
`uv run pytest tests/test_ecospold_export.py`.

The tests build a small made-up database (`export-tests/synthetic.py`), export it, read it
back and compare. Tests marked `xfail` state what the writers do not do yet; they fail the
day a writer closes the gap.
