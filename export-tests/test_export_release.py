"""The export step on a made-up database: written, read back, compared with the source.

Tests marked `xfail(strict=True)` state what an export should do and does not do yet;
each names the gap. They start failing the day the writer closes it, which is the
signal to turn them into ordinary tests.
"""

import bz2
import copy
import hashlib
import json
import math
import uuid
import zipfile
from xml.etree import ElementTree

import bw2data as bd
import olca_schema as o
import pytest
import recompute
import synthetic
from bw2io import BW2Package
from conftest import BRIGHTWAY_DIR, RELEASE, export, marker, project, run_summary, step

CREDIT = "Life Cycle Inventory database of the Swiss Federal Administration, BAFU:2026"
CLIMATE = synthetic.methods()[("synthetic", "climate change")][1]
WATER = synthetic.methods()[("synthetic", "water use")][1]
INVENTORY, FLOWS = synthetic.INVENTORY, synthetic.FLOWS


def path(folder, manifest, kind):
    """Where a format's file is: among the files, or set aside when the format is held back."""
    if kind in manifest.get("held_back", {}):
        return folder / step.HELD_FOLDER / manifest["held_back"][kind]["name"]
    return folder / manifest["files"][kind]["name"]


def close(a, b):
    """Equal scores. Brightway keeps amounts as 32-bit floats, so not to the last digit."""
    return a.keys() == b.keys() and all(
        math.isclose(a[k], b[k], rel_tol=1e-6, abs_tol=1e-12) for k in a
    )


# --- Written, read back, the same ----------------------------------------------------


def fine(manifest, kind):
    """Whether a format came out as it should: completed and read back without a difference."""
    return manifest["formats"][kind]["status"] == "completed" and manifest["checks"][kind]["passed"]


def test_every_export_reads_back_and_matches_the_database(base):
    manifest, out, _ = base
    problems = {kind: check["problems"] for kind, check in manifest["checks"].items()}
    assert problems == {kind: [] for kind in step.FORMATS}
    assert step.HELD_BACK == {} and manifest["held_back"] == {}
    assert {kind: check["depth"] for kind, check in manifest["checks"].items()} == {
        "brightway": "compared",
        "openlca": "compared",
        "ilcd": "compared",
        "simapro": "compared",
    }
    assert manifest["status"] == "completed"
    assert manifest["counts"] == {
        "activities": 9,
        "elementary_flows": 8,
        "elementary_flows_in_use": 8,
        "exchanges": 40,
        "datasets_matched_to_the_record": 2,
    }
    assert manifest["simapro"]["links"] == {"resolved": 15, "ambiguous": 0, "missing": 0}
    assert {kind: entry["status"] for kind, entry in manifest["formats"].items()} == {
        "brightway": "completed",
        "openlca": "completed",
        "ilcd": "completed",
        "simapro": "completed",
    }
    assert set(manifest["formats"]["simapro"]["seconds"]) == {"write", "read back"}


@pytest.fixture
def holding(monkeypatch):
    """A list as it stood while the writers had their defects: no format is on it now."""
    monkeypatch.setattr(step, "HELD_BACK", {"openlca": "A defect.", "ilcd": "Only counted."})
    fixes = {"openlca": ("writer-a", "https://a.test/1"), "ilcd": ("writer-b", "https://b.test/2")}
    monkeypatch.setattr(step, "HELD_BACK_FIX", fixes)
    monkeypatch.setattr(step, "DEPTH", {"ilcd": "counted"})


def test_a_held_back_format_is_set_aside_with_its_reason(holding, tmp_path):
    file = tmp_path / "a-openlca.zip"
    file.write_text("x")
    files, checks = {"openlca": file}, {"openlca": ["one difference"]}
    formats = {"openlca": {"status": "failed", "stage": "read back", "seconds": {}}}
    held = step.hold_back(formats, checks, files, tmp_path, {"writer-a": "1.0"})
    assert held == {
        "openlca": "A defect. The correction is proposed in https://a.test/1; "
        "this build's writer is writer-a 1.0."
    }
    assert formats["openlca"]["status"] == "held back"
    assert formats["openlca"]["error"] == "1 difference(s) from the database"
    assert files["openlca"] == tmp_path / step.HELD_FOLDER / file.name and not file.exists()


def test_a_format_held_back_without_a_reason_left_fails_the_step(holding, tmp_path):
    """The list is strict: a format whose read-back compares every exchange and finds
    nothing is not held back any longer, and the step says so instead of going on."""
    files = {"openlca": tmp_path / "a-openlca.zip", "ilcd": tmp_path / "a-ilcd.zip"}
    for file in files.values():
        file.write_text("x")
    formats = {kind: {"status": "completed", "seconds": {}} for kind in files}
    checks = {"openlca": [], "ilcd": []}
    held = step.hold_back(formats, checks, files, tmp_path)
    # openLCA is compared exchange by exchange: no difference left, so no reason to hold it.
    assert (formats["openlca"]["status"], formats["openlca"]["stage"]) == ("failed", "held back")
    assert "take it off HELD_BACK" in formats["openlca"]["error"] and checks["openlca"]
    assert files["openlca"].parent == tmp_path, "it stays where it was"
    # ILCD is only counted: it stays held back however clean the count is.
    assert held == {"ilcd": step.held_reason("ilcd", {})}
    assert held["ilcd"] == f"{step.HELD_BACK['ilcd']} The correction is proposed in " + (
        f"{step.HELD_BACK_FIX['ilcd'][1]}."
    )
    assert files["ilcd"].parent.name == step.HELD_FOLDER
    # A format that failed before its read-back is a failure, held back or not.
    formats = {"openlca": {"status": "failed", "stage": "write", "error": "no unit"}}
    files["openlca"].write_text("x")
    assert step.hold_back(formats, {"openlca": ["write stopped"]}, files, tmp_path) == {}
    assert formats["openlca"]["status"] == "failed"


def test_manifest_holds_release_credit_label_tools_and_checksums(base):
    manifest, out, _ = base
    assert manifest["label"] == "Modified Data"
    assert manifest["release"] == RELEASE
    assert manifest["credit"] == CREDIT
    assert manifest["source"]["fingerprint_sha256"] == "ab" * 32
    assert "@db7af57cabd59b4256d00516027cc298bbcfc2ad" in manifest["tools"]["bw-interchange-export"]
    assert {"python", "bw-ilcd-bridge", "olca-schema", "bw-simapro-csv", "bw2io", "bw2data"} <= set(
        manifest["tools"]
    )
    for entry in manifest["files"].values():
        assert step.sha256(out / entry["name"]) == entry["sha256"]
        assert (out / entry["name"]).stat().st_size == entry["bytes"]
    listed = dict(line.split("  ")[::-1] for line in (out / "SHA256SUMS").read_text().splitlines())
    assert listed == {
        p.name: step.sha256(p) for p in out.iterdir() if p.is_file() and p.name != "SHA256SUMS"
    }


def test_record_of_modifications_travels_with_the_files(base):
    manifest, out, _ = base
    record = json.loads((out / "MODIFICATIONS.json").read_text())
    assert record["label"] == "Modified Data" and record["credit"] == CREDIT
    # Steps that changed nothing in this run are not modifications of this release.
    assert [s["id"] for s in record["steps"]] == ["unit-names", "0001-flour-share", "0003-waiting"]
    assert record["steps"][1]["authored_by"] == "Ann Author"
    assert record["steps"][1]["rationale"] == "Why 0001-flour-share is needed."
    # The summary names a changed dataset by file and number; the database adds the rest.
    assert [(d["code"], d["number"], d["name"], d["location"]) for d in record["datasets"]] == [
        ("bread-ch", 101, "bread production", "CH"),
        ("wheat", 102, "wheat grains, at farm", "CH"),
    ]
    assert record["patched_fingerprint_sha256"] == run_summary()["output"]["fingerprint"]
    readable = (out / "MODIFICATIONS.md").read_text()
    assert "**Modified Data.**" in readable and CREDIT in readable
    assert (
        "| 0003-waiting | patch | Correct a location | 1 | 2 | Ann Author | not yet authorised |"
        in (readable)
    )


def test_brightway_package_restores_with_its_provenance_and_the_same_scores(base):
    manifest, out, databases = base
    source, _ = project()
    before = recompute.brightway(source, INVENTORY, CLIMATE)

    bd.projects.set_current("restored")
    BW2Package.import_file(str(path(out, manifest, "brightway")))
    for name, database in databases.items():
        restored = bd.Database(name).load()
        assert restored.keys() == database["data"].keys()
        for key, node in restored.items():
            assert step._canonical(node) == step._canonical(database["data"][key])
        provenance = bd.databases[name]["provenance"]
        assert provenance["label"] == "Modified Data" and provenance["credit"] == CREDIT
        assert provenance["modifications"]["sha256"] == manifest["files"]["modifications"]["sha256"]
        assert [s["id"] for s in provenance["modifications"]["steps"]] == [
            "unit-names",
            "0001-flour-share",
            "0003-waiting",
        ]
    assert close(recompute.brightway("restored", INVENTORY, CLIMATE), before)


def test_openlca_archive_names_credit_label_and_changes_in_every_process(base):
    manifest, out, databases = base
    _, process_id = step.olca_ids(step.NAMESPACE)
    processes = step.read_openlca(path(out, manifest, "openlca"))["processes"]
    assert len(processes) == 9
    for process in processes.values():
        restrictions = process.process_documentation.restrictions_description
        assert restrictions == manifest["statement"]
        assert CREDIT in restrictions and "Modified Data" in restrictions
        assert "unit-names" in restrictions and "0001-flour-share" in restrictions
        assert process.description.startswith("Modified Data: part of a patched copy")
        assert process.last_change == run_summary()["finished"]
    bread = processes[process_id((INVENTORY, "bread-ch"))]
    assert bread.description.endswith("Changed by: 0001-flour-share.")
    wheat = processes[process_id((INVENTORY, "wheat"))]
    assert wheat.description.endswith("Changed by: unit-names, 0003-waiting.")
    assert "Changed by" not in processes[process_id((INVENTORY, "heat"))].description


def test_simapro_file_names_credit_label_and_changes(base):
    manifest, out, _ = base
    csv = step.read_simapro(path(out, manifest, "simapro"))
    assert f"{{Project: {RELEASE} patched copy, Modified Data}}" in csv["header"]
    assert f"{{{manifest['statement']}}}" in csv["header"]
    (reference,) = csv["literature"]
    assert reference["Name"] == "Source database attribution"
    assert reference["Description"] == manifest["statement"]
    comments = {i: p["metadata"]["Comment"] for i, p in csv["processes"].items()}
    assert all(c.startswith("Modified Data: part of a patched copy") for c in comments.values())
    assert comments[f"{INVENTORY}|bread-ch"].endswith("Changed by: 0001-flour-share.")


# --- A contribution's database names itself, and never as the patched copy ---------


def contribution_export(tmp_path, authorised_by=None, changes=("bread-ch", "heat")):
    """The synthetic database as if the build had made it with a contribution's layer:
    the bread, which a patch changed too, and the heat, which only the layer changes."""
    name, names = project()
    databases = step.load_databases(name, names)
    databases[INVENTORY]["metadata"][step.MARKER] = marker(
        contribution={
            "id": "C900",
            "name": "other-flour",
            "step": "C900-other-flour",
            "database": "synthetic-v1-c900-other-flour",
            "title": "A made-up contribution",
            "authored_by": "Ann Author",
            "authorised_by": authorised_by,
            "layer_sha256": "0" * 64,
            "changes": [
                {"dataset": code, "replaced_supplier": "a", "new_supplier": "b"} for code in changes
            ],
        }
    )
    out = tmp_path / "out"
    manifest = step.export_release(
        databases, run_summary(), out, release=RELEASE, name="synthetic-v1-c900-other-flour"
    )
    return manifest, out


@pytest.fixture(scope="module")
def contribution(tmp_path_factory):
    return contribution_export(tmp_path_factory.mktemp("contribution"))


def test_a_contributions_export_says_whose_database_it_is(contribution):
    manifest, out = contribution
    assert manifest["status"] == "completed"
    assert all(fine(manifest, kind) for kind in manifest["checks"])
    statement = manifest["statement"]
    assert (
        "This is the database synthetic-v1-c900-other-flour of contribution C900 "
        "(other-flour), proposed, not authorised." in statement
    )
    assert "It is not the patched copy and not BAFU's original data." in statement
    assert "This is a patched copy" not in statement
    assert CREDIT in statement and "Modified Data" in statement
    assert manifest["contribution"]["id"] == "C900"
    assert manifest["contribution"]["standing"] == "proposed, not authorised"
    assert manifest["files"]["brightway"]["name"] == "synthetic-v1-c900-other-flour.bw2package"


def test_a_contributions_record_of_modifications_names_it(contribution):
    _, out = contribution
    readable = (out / "MODIFICATIONS.md").read_text()
    first = readable.splitlines()[0]
    assert first == f"# Record of modifications: {RELEASE}, contribution C900 (other-flour)"
    assert "patched copy" not in first
    assert "This is the database `synthetic-v1-c900-other-flour` of contribution C900" in readable
    assert "proposed, not authorised" in readable and "it is not the patched copy" in readable
    assert "3 of 9 datasets were changed, 2 of them by the contribution." in readable
    record = json.loads((out / "MODIFICATIONS.json").read_text())
    assert record["datasets_changed"] == 3
    assert record["contribution"]["datasets_changed"] == 2
    assert record["contribution"]["standing"] == "proposed, not authorised"
    by_code = {dataset["code"]: dataset for dataset in record["datasets"]}
    assert by_code["bread-ch"]["contribution"] == "C900-other-flour"
    assert by_code["bread-ch"]["patches"] == ["0001-flour-share"]
    # a dataset that only the layer changes is in the record; the run summary has no number
    assert by_code["heat"]["contribution"] == "C900-other-flour"
    assert by_code["heat"]["number"] is None and by_code["heat"]["patches"] == []
    assert "contribution" not in by_code["wheat"]


def test_every_dataset_of_a_contributions_export_names_the_contribution(contribution):
    manifest, out = contribution
    _, process_id = step.olca_ids(step.NAMESPACE)
    processes = step.read_openlca(path(out, manifest, "openlca"))["processes"]
    start = "Modified Data: part of the database of contribution C900 (other-flour), proposed, not"
    for process in processes.values():
        assert process.description.startswith(start)
        assert "part of a patched copy" not in process.description
        assert process.process_documentation.restrictions_description == manifest["statement"]
    bread = processes[process_id((INVENTORY, "bread-ch"))]
    assert bread.description.endswith("Changed by: 0001-flour-share, C900-other-flour.")
    heat = processes[process_id((INVENTORY, "heat"))]
    assert heat.description.endswith("Changed by: C900-other-flour.")
    wheat = processes[process_id((INVENTORY, "wheat"))]
    assert wheat.description.endswith("Changed by: unit-names, 0003-waiting.")
    csv = step.read_simapro(path(out, manifest, "simapro"))
    project_line = (
        f"{{Project: {RELEASE} contribution C900 other-flour, proposed, not authorised, "
        "Modified Data}"
    )
    assert project_line in csv["header"]
    assert "patched copy, Modified Data}" not in "".join(csv["header"])
    comments = {i: p["metadata"]["Comment"] for i, p in csv["processes"].items()}
    assert all(comment.startswith(start) for comment in comments.values())


def test_an_authorised_contribution_says_who_authorised_it(tmp_path):
    manifest, out = contribution_export(tmp_path, authorised_by="Rita Reviewer")
    assert "contribution C900 (other-flour), authorised by Rita Reviewer." in manifest["statement"]
    assert "not authorised" not in manifest["statement"]
    assert manifest["contribution"]["standing"] == "authorised by Rita Reviewer"


def test_a_contribution_that_names_a_dataset_the_database_lacks_is_refused(tmp_path):
    with pytest.raises(step.ExportError, match="Contribution C900 names 1 changed dataset"):
        contribution_export(tmp_path, changes=("bread-ch", "not-there"))


def test_an_export_of_the_patched_release_names_no_contribution(base):
    manifest, out, _ = base
    assert manifest["contribution"] is None
    assert "This is a patched copy of" in manifest["statement"]
    record = json.loads((out / "MODIFICATIONS.json").read_text())
    assert record["contribution"] is None
    assert all("contribution" not in dataset for dataset in record["datasets"])


def test_ilcd_package_names_the_credit_in_every_process(base):
    manifest, out, _ = base
    with zipfile.ZipFile(path(out, manifest, "ilcd")) as archive:
        processes = [n for n in archive.namelist() if n.startswith("ILCD/processes/")]
        assert len(processes) == 9
        assert all(CREDIT in archive.read(n).decode() for n in processes)


# --- Provenance is not optional ------------------------------------------------------


def test_step_refuses_a_run_summary_that_is_missing_or_incomplete(tmp_path):
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps({"steps": []}))
    with pytest.raises(step.ExportError, match="not a `bafu-fixes run --summary` file"):
        step.read_summary(summary)
    summary.write_text(json.dumps(run_summary() | {"status": "failed"}))
    with pytest.raises(step.ExportError, match="did not complete"):
        step.read_summary(summary)
    incomplete = {k: v for k, v in run_summary().items() if k not in ("release", "output")}
    summary.write_text(json.dumps(incomplete))
    with pytest.raises(step.ExportError, match="lacks release, output"):
        step.read_summary(summary)


def test_step_refuses_a_database_without_the_modified_data_marker(tmp_path):
    name, names = project()
    databases = step.load_databases(name, names)

    def refused(metadata, summary=None):
        changed = copy.deepcopy(databases)
        changed[INVENTORY]["metadata"] = metadata
        with pytest.raises(step.ExportError) as error:
            step.export_release(
                changed, summary or run_summary(), tmp_path / "out", release=RELEASE
            )
        assert not (tmp_path / "out").exists()
        return str(error.value)

    meta = databases[INVENTORY]["metadata"]
    unmarked = {k: v for k, v in meta.items() if k != step.MARKER}
    assert "does not carry the 'Modified Data' marker" in refused(unmarked)
    provider = meta | {step.MARKER: marker(label="Provider release", modified_data=False)}
    assert "does not carry the 'Modified Data' marker" in refused(provider)
    relabelled = meta | {step.MARKER: marker(modified_data=False)}
    assert "does not carry the 'Modified Data' marker" in refused(relabelled)
    # Marked, but built from other patched files than the run summary describes.
    other = run_summary() | {"output": {"files": 9, "bytes": 1, "fingerprint": "ef" * 32}}
    assert "built from other files than the run summary describes" in refused(meta, other)


def test_step_refuses_a_record_that_names_a_dataset_the_database_lacks(tmp_path):
    summary = run_summary()
    summary["datasets"].append(
        {"file": "process_gone.xml", "number": 103, "import_fixes": [], "patches": ["0003-waiting"]}
    )
    name, names = project()
    with pytest.raises(step.ExportError, match="1 changed dataset.*not in the database.*'gone'"):
        step.export_release(
            step.load_databases(name, names), summary, tmp_path / "out", release=RELEASE
        )


def test_files_written_without_provenance_are_found_out(base, tmp_path):
    from bw_interchange_export import export_openlca_ilcd, export_simapro_csv

    manifest, out, databases = base
    nodes, marks = step.all_nodes(databases), (CREDIT, "Modified Data")
    package = path(out, manifest, "brightway")
    (tmp_path / "m.json").write_text("{}")
    bare = {k: tmp_path / k for k in ("olca.zip", "ilcd.zip", "simapro.csv", "bare.bw2package")}
    export_openlca_ilcd(
        package, tmp_path / "m.json", bare["olca.zip"], bare["ilcd.zip"],
        namespace=step.NAMESPACE, quiet=True,
    )  # fmt: skip
    export_simapro_csv(package, bare["simapro.csv"], quiet=True, product_naming="linked")
    step.write_bw2package(databases, None, bare["bare.bw2package"])

    openlca = step.check_openlca(bare["olca.zip"], nodes, step.NAMESPACE, marks)
    assert sum("restrictions lack" in p for p in openlca) == 2 * 9
    assert sum("description lacks 'Modified Data'" in p for p in openlca) == 9
    simapro, _ = step.check_simapro(bare["simapro.csv"], nodes, marks)
    assert "header lacks 'Modified Data'" in simapro
    assert f"literature reference lacks {CREDIT!r}" in simapro
    assert sum("comment lacks 'Modified Data'" in p for p in simapro) == 9
    assert step.check_ilcd(bare["ilcd.zip"], nodes, step.NAMESPACE, marks) != []
    assert step.check_bw2package(bare["bare.bw2package"], databases, marks) == [
        f"{name}: metadata lacks {mark!r}" for name in (FLOWS, INVENTORY) for mark in marks
    ]


def test_step_fails_when_a_file_lacks_the_credit(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(step, "attribution", lambda record, terms_url=None: "Modified Data.")
    manifest, out, _ = export(tmp_path)
    assert manifest["status"] == "failed"
    assert json.loads((out / "manifest.json").read_text())["status"] == "failed"
    assert not manifest["checks"]["openlca"]["passed"]
    assert not manifest["checks"]["simapro"]["passed"]
    assert not manifest["checks"]["ilcd"]["passed"]


def test_checks_notice_data_that_differs_from_the_database(base):
    manifest, out, databases = base
    nodes, marks = copy.deepcopy(step.all_nodes(databases)), (CREDIT, "Modified Data")
    wheat = nodes[(INVENTORY, "wheat")]
    wheat["exchanges"][1]["amount"] *= 2  # transport
    wheat["exchanges"][3]["amount"] *= 2  # water
    nodes[(INVENTORY, "heat")]["exchanges"].pop()  # its emission

    openlca = step.check_openlca(path(out, manifest, "openlca"), nodes, step.NAMESPACE, marks)
    # The dropped emission was the only use of its flow, which the file still holds.
    assert sorted(openlca) == [
        *(f"{(INVENTORY, code)}: exchanges differ from the database" for code in ("heat", "wheat")),
        "17 flows instead of 16",
    ]
    simapro, _ = step.check_simapro(path(out, manifest, "simapro"), nodes, marks)
    assert sorted(simapro) == [
        f"{(INVENTORY, 'heat')}: elementary flows differ from the database",
        f"{(INVENTORY, 'wheat')}: elementary flows differ from the database",
        f"{(INVENTORY, 'wheat')}: inputs differ from the database, or link elsewhere",
    ]
    changed = copy.deepcopy(databases)
    changed[INVENTORY]["data"][(INVENTORY, "wheat")]["exchanges"][1]["amount"] *= 2
    assert step.check_bw2package(path(out, manifest, "brightway"), changed, marks) == [
        f"{INVENTORY}: 1 nodes differ, first {(INVENTORY, 'wheat')}"
    ]


def test_step_refuses_exchanges_that_point_outside_the_selection():
    name, _ = project()
    with pytest.raises(step.ExportError, match=r"synthetic-flows \(15 exchanges\)"):
        step.export_release(
            step.load_databases(name, [INVENTORY]), run_summary(), "unused", release=RELEASE
        )


# --- Scores ----------------------------------------------------------------------------


def test_brightway_scores_of_the_synthetic_database_are_the_ones_worked_out_by_hand():
    name, _ = project()
    climate = recompute.brightway(name, INVENTORY, CLIMATE)
    flour = (1250 * (0.05 * 0.100596 + 0.02 * 0.03) + 80 * 0.03 + 30 * 0.50746) / 980
    by_hand = {
        "electricity-ch": 0.03,
        "electricity-de": 0.45 + 0.001 * 29.8,
        "heat": 0.06 + 0.01 * 0.4798,
        "transport": 0.1 + 2e-5 * 29.8,
        "waste": 0.05 * 0.03 + 0.5 + 2e-4 * 29.8,
        "wheat": 0.05 * 0.100596 + 0.02 * 0.03,
        "flour": flour,
        "bread-ch": 0.75 * flour + 2 * 0.064798 + 0.3 * 0.03 + 0.1 * 0.100596 + 0.02 * 0.50746,
        "bread-de": 0.75 * flour + 2.2 * 0.064798 + 0.3 * 0.4798,
    }
    assert close(climate, by_hand)
    water = recompute.brightway(name, INVENTORY, WATER)["wheat"]
    assert math.isclose(water, 0.3 + 0.02 * 0.002, rel_tol=1e-6)


@pytest.mark.parametrize("method", [CLIMATE, WATER], ids=["climate", "water"])
def test_scores_computed_from_the_exported_files_equal_brightways(base, method):
    manifest, out, databases = base
    nodes = step.all_nodes(databases)
    expected = recompute.brightway(project()[0], INVENTORY, method)
    assert any(expected.values())
    from_openlca = recompute.openlca(path(out, manifest, "openlca"), nodes, step.NAMESPACE, method)
    from_simapro = recompute.simapro(path(out, manifest, "simapro"), nodes, method)
    assert close(from_openlca, expected)
    assert close(from_simapro, expected)


# --- Shapes that need care ---------------------------------------------------------------


def test_reference_product_that_differs_from_the_name_keeps_its_links_in_simapro(base):
    manifest, out, _ = base
    csv = step.read_simapro(path(out, manifest, "simapro"))
    bread = csv["processes"][f"{INVENTORY}|bread-ch"]
    assert bread["metadata"]["Process name"] == "bread production"
    assert bread["products"][0]["name"] == "bread | bread production | CH"
    inputs = {row["name"]: (row["amount"], row["unit"]) for row in bread["inputs"]}
    assert inputs["electricity, low voltage | electricity, low voltage, at grid | CH"] == (
        pytest.approx(0.3),
        "kWh",
    )
    providers, _ = step.simapro_links(csv)
    assert set(providers.values()) == {f"{INVENTORY}|{code}" for code in (
        "electricity-ch", "electricity-de", "heat", "transport", "waste", "wheat", "flour",
    )}  # fmt: skip


def test_simapro_legacy_naming_breaks_the_links_of_this_database(tmp_path):
    manifest, out, databases = export(tmp_path, simapro_naming="legacy")
    # Two products are named "electricity, low voltage" and their users ask for
    # "electricity, low voltage, at grid": none of the six electricity inputs resolves.
    assert manifest["simapro"]["links"] == {"resolved": 9, "ambiguous": 0, "missing": 6}
    assert manifest["status"] == "failed"
    assert manifest["checks"]["simapro"]["problems"][0] == (
        "6 input rows name no product in the file and 0 name more than one"
    )
    nodes = step.all_nodes(databases)
    scores = recompute.simapro(path(out, manifest, "simapro"), nodes, CLIMATE)
    assert sorted(code for code, score in scores.items() if math.isnan(score)) == [
        "bread-ch", "bread-de", "flour", "heat", "waste", "wheat",
    ]  # fmt: skip


@pytest.mark.xfail(strict=True, reason="CSV writer: its default product naming breaks links")
def test_simapro_default_naming_keeps_links(tmp_path):
    from bw_interchange_export import export_simapro_csv

    manifest, out, _ = export(tmp_path)
    export_simapro_csv(path(out, manifest, "brightway"), tmp_path / "default.csv", quiet=True)
    _, links = step.simapro_links(step.read_simapro(tmp_path / "default.csv"))
    assert links["missing"] == links["ambiguous"] == 0


def test_units_and_amounts_are_written_as_they_are(base):
    manifest, out, _ = base
    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    archive = step.read_openlca(path(out, manifest, "openlca"))
    bread = archive["processes"][process_id((INVENTORY, "bread-ch"))]
    written = {
        e.flow.id: (e.amount, archive["units"][e.unit.id].name, e.flow_property.name)
        for e in bread.exchanges
    }
    assert written[flow_id((INVENTORY, "electricity-ch"))] == (0.3, "kilowatt hour", "Energy")
    assert written[flow_id((INVENTORY, "heat"))] == (2.0, "megajoule", "Energy")
    assert written[flow_id((INVENTORY, "transport"))] == (0.1, "ton kilometer", "Goods transport")
    electricity = archive["processes"][process_id((INVENTORY, "electricity-ch"))]
    written = {
        e.flow.id: (e.amount, archive["units"][e.unit.id].name, e.flow_property.name)
        for e in electricity.exchanges
    }
    assert written[flow_id((FLOWS, "radon-air"))] == (0.5, "kilo Becquerel", "Radioactivity")
    assert written[flow_id((FLOWS, "water-river"))] == (0.002, "cubic meter", "Volume")
    # 1 kWh is 3.6 of the group's reference unit: the factor is declared, the amount untouched.
    kwh = next(u for u in archive["units"].values() if u.name == "kilowatt hour")
    assert kwh.conversion_factor == 3.6

    csv = step.read_simapro(path(out, manifest, "simapro"))
    rows = csv["processes"][f"{INVENTORY}|electricity-ch"]["elementary"]
    assert {(r["name"], r["unit"], r["amount"]) for r in rows} == {
        ("Carbon dioxide, fossil", "kg", 0.03),
        ("Radon-222", "kBq", 0.5),
        ("Water, river", "m3", 0.002),
    }


def test_openlca_preserves_self_consumption_while_simapro_uses_net_production(base):
    manifest, out, _ = base
    _, process_id = step.olca_ids(step.NAMESPACE)
    flour = step.read_openlca(path(out, manifest, "openlca"))["processes"][
        process_id((INVENTORY, "flour"))
    ]
    (reference,) = [e for e in flour.exchanges if e.is_quantitative_reference]
    assert reference.amount == 1000.0
    assert len(flour.exchanges) == 5
    assert any(
        e.is_input and e.flow.id == reference.flow.id and e.amount == 20.0 for e in flour.exchanges
    )
    csv = step.read_simapro(path(out, manifest, "simapro"))
    assert csv["processes"][f"{INVENTORY}|flour"]["products"][0]["amount"] == 980.0


def test_waste_treatment_is_an_input_of_its_user_in_both_formats(base):
    manifest, out, _ = base
    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    archive = step.read_openlca(path(out, manifest, "openlca"))
    bread = archive["processes"][process_id((INVENTORY, "bread-ch"))]
    (waste,) = [e for e in bread.exchanges if e.flow.id == flow_id((INVENTORY, "waste"))]
    assert (waste.is_input, waste.amount) == (True, 0.02)
    assert waste.default_provider.id == process_id((INVENTORY, "waste"))
    csv = step.read_simapro(path(out, manifest, "simapro"))
    rows = csv["processes"][f"{INVENTORY}|bread-ch"]["inputs"]
    (row,) = [r for r in rows if r["name"].startswith("disposal, municipal solid waste")]
    # Written under Materials/fuels, not under SimaPro's "Waste to treatment".
    assert (row["section"], row["amount"]) == ("Materials/fuels", 0.02)


def test_parameterised_amount_is_exported_as_its_value_without_the_formula(base):
    manifest, out, databases = base
    source = databases[INVENTORY]["data"][(INVENTORY, "bread-ch")]["exchanges"][1]
    assert source["formula"] == "flour_share * loaf_mass" and source["amount"] == 0.75
    with zipfile.ZipFile(path(out, manifest, "openlca")) as archive:
        assert not any("flour_share" in archive.read(n).decode() for n in archive.namelist())
    assert "flour_share" not in path(out, manifest, "simapro").read_text(encoding="cp1252")
    # The Brightway package keeps it.
    restored = BW2Package.load_file(str(path(out, manifest, "brightway")))
    data = {obj["name"]: obj["data"] for obj in restored}[INVENTORY]
    assert data[(INVENTORY, "bread-ch")]["exchanges"][1]["formula"] == "flour_share * loaf_mass"


def test_two_activities_with_one_name_and_location_get_distinct_simapro_products(tmp_path):
    manifest, out, _ = export(tmp_path, synthetic.with_a_namesake)
    assert manifest["status"] == "completed"
    assert manifest["simapro"]["links"] == {"resolved": 16, "ambiguous": 0, "missing": 0}
    csv = step.read_simapro(path(out, manifest, "simapro"))
    assert {
        csv["processes"][f"{INVENTORY}|{code}"]["products"][0]["name"]
        for code in ("transport", "transport-km")
    } == {"transport, lorry | RER | transport", "transport, lorry | RER | transport-km"}


# --- A unit the JSON-LD writer does not know -----------------------------------------------


def test_unit_without_a_label_fails_the_openlca_formats_and_leaves_the_others(tmp_path):
    manifest, out, _ = export(tmp_path, synthetic.with_normal_cubic_metre)
    assert manifest["status"] == "failed"
    for kind in ("openlca", "ilcd"):
        entry = manifest["formats"][kind]
        assert (entry["status"], entry["stage"]) == ("failed", "write")
        assert "'Nm3' (2 nodes)" in entry["error"] and "--openlca-unit-label" in entry["error"]
        assert not manifest["checks"][kind]["passed"]
        assert kind not in manifest["files"]
    assert not list(out.glob("*-openlca.zip")) and not list(out.glob("*-ilcd.zip"))
    # The Brightway package and the SimaPro file are written and read back all the same.
    for kind in ("brightway", "simapro"):
        assert manifest["formats"][kind]["status"] == "completed"
        assert manifest["checks"][kind] == {
            "passed": True, "problems": [], "total": 0, "depth": "compared"
        }  # fmt: skip
        assert (out / manifest["files"][kind]["name"]).is_file()


def test_normal_cubic_metre_exports_under_a_declared_label(tmp_path):
    manifest, out, _ = export(
        tmp_path, synthetic.with_normal_cubic_metre, openlca_unit_labels={"Nm3": "m3"}
    )
    assert manifest["status"] == "completed"
    assert manifest["openlca"]["unit_labels"] == {
        "normal cubic meter": "cubic meter",  # from the declared table
        "Nm3": "m3",  # given for this export
    }
    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    archive = step.read_openlca(path(out, manifest, "openlca"))
    boiler = archive["processes"][process_id((INVENTORY, "heat-gas"))]
    (gas,) = [e for e in boiler.exchanges if e.flow.id == flow_id((INVENTORY, "gas"))]
    assert (gas.amount, archive["units"][gas.unit.id].name) == (0.03, "m3")
    # SimaPro has the unit, and the Brightway package keeps the database's own label.
    csv = step.read_simapro(path(out, manifest, "simapro"))
    (row,) = csv["processes"][f"{INVENTORY}|heat-gas"]["inputs"]
    assert (row["amount"], row["unit"]) == (0.03, "Nm3")
    restored = BW2Package.load_file(str(path(out, manifest, "brightway")))
    data = {obj["name"]: obj["data"] for obj in restored}[INVENTORY]
    assert data[(INVENTORY, "gas")]["unit"] == "Nm3"


@pytest.mark.xfail(strict=True, raises=ValueError, reason="JSON-LD writer: no quantity for Nm3")
def test_openlca_writer_accepts_normal_cubic_metre(tmp_path):
    from bw_interchange_export import export_openlca_ilcd

    manifest, out, _ = export(
        tmp_path, synthetic.with_normal_cubic_metre, openlca_unit_labels={"Nm3": "m3"}
    )
    (tmp_path / "m.json").write_text("{}")
    export_openlca_ilcd(
        path(out, manifest, "brightway"), tmp_path / "m.json", tmp_path / "o.zip",
        tmp_path / "i.zip", namespace=step.NAMESPACE, quiet=True,
    )  # fmt: skip


# --- Labels come from a declared table, and never change an amount ---------------------------


def test_every_unit_of_the_table_is_written_under_its_declared_label(tmp_path):
    labels = step.load_labels()
    units = list(labels["units"])
    assert len(units) == 19  # the 20 strings of BAFU's files; `p` and `unit` are one
    manifest, out, _ = export(tmp_path, synthetic.with_every_unit(units))
    assert manifest["status"] == "completed", manifest["checks"]
    assert manifest["labels"]["amounts_converted"] == 0
    assert manifest["labels"]["file"] == "export_labels.toml"

    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    archive = step.read_openlca(path(out, manifest, "openlca"))
    assembly = archive["processes"][process_id((INVENTORY, "all-units"))]
    written = {e.flow.id: (e.amount, archive["units"][e.unit.id].name) for e in assembly.exchanges}
    csv = step.read_simapro(path(out, manifest, "simapro"))
    rows = csv["processes"][f"{INVENTORY}|all-units"]["inputs"]
    by_amount = {row["amount"]: row["unit"] for row in rows}
    for position, unit in enumerate(units):
        row, amount = labels["units"][unit], 1.5 + position
        assert written[flow_id((INVENTORY, f"unit-{position}"))] == (amount, row["openlca"])
        assert by_amount[amount] == row["simapro"]
        product = csv["processes"][f"{INVENTORY}|unit-{position}"]["products"][0]
        assert (product["amount"], product["unit"]) == (1.0, row["simapro"])
    # The one label that is not the Brightway spelling: BAFU's Nm3.
    assert manifest["labels"]["openlca_units"] == {"normal cubic meter": "cubic meter"}
    gas = archive["processes"][process_id((INVENTORY, f"unit-{units.index('normal cubic meter')}"))]
    assert "Unit in BAFU's release: Nm3. It is written here as cubic meter" in gas.description
    # The Brightway package keeps the database's own spelling.
    restored = BW2Package.load_file(str(path(out, manifest, "brightway")))
    data = {obj["name"]: obj["data"] for obj in restored}[INVENTORY]
    assert [data[(INVENTORY, f"unit-{i}")]["unit"] for i in range(len(units))] == units


def test_the_table_gives_two_labels_the_same_quantity_only_where_one_unit_is_one_unit():
    units = step.load_labels()["units"]

    def same(a, b):
        size = lambda unit: (units[unit]["quantity"], units[unit]["per_reference"])  # noqa: E731
        return size(a) == size(b)

    assert same("cubic meter", "normal cubic meter")
    assert not same("kilowatt hour", "megajoule")  # one quantity, 3.6 apart
    assert not same("kilometer", "meter") and not same("kilogram", "unit")
    # What the table says of a unit is what the JSON-LD writer's own table says.
    from bw_ilcd.units import resolve_unit

    for row in units.values():
        identity = resolve_unit(row["openlca"])
        assert (identity.property_name, identity.factor) == (row["quantity"], row["per_reference"])


# --- An input whose declared unit is another quantity than its supplier's ----------------------


def test_writer_refuses_a_declared_unit_of_another_quantity(tmp_path):
    from bw_interchange_export import export_openlca_ilcd

    manifest, out, _ = export(tmp_path, synthetic.with_a_declared_unit_of_another_quantity)
    (tmp_path / "m.json").write_text("{}")
    with pytest.raises(ValueError, match="Conflicting units 'kilowatt hour' and 'megajoule'"):
        export_openlca_ilcd(
            path(out, manifest, "brightway"), tmp_path / "m.json", tmp_path / "o.zip",
            tmp_path / "i.zip", namespace=step.NAMESPACE, quiet=True,
        )  # fmt: skip


def test_declared_unit_is_preserved_in_openlca_and_reconciled_to_ilcd_native_unit(tmp_path):
    labels = step.load_labels()
    labels["differences"] = [
        {
            "finding": "F99",
            "supplier": "plant",
            "declared": "kilowatt hour",
            "supplier_unit": "megajoule",
        }
    ]
    manifest, out, databases = export(
        tmp_path, synthetic.with_a_declared_unit_of_another_quantity, labels=labels
    )
    assert manifest["status"] == "completed", manifest["checks"]
    assert manifest["declared_units"] == {
        "exchanges_whose_declared_unit_is_not_the_suppliers": 1,
        "same_quantity_other_label": {},
        "another_quantity_written_as_built": [
            {
                "dataset": "supply",
                "dataset_name": "electricity, from gas",
                "dataset_location": "FI",
                "position": 1,
                "kind": "technosphere",
                "supplier": "plant",
                "supplier_name": "electricity, gas, at power plant",
                "supplier_location": "FI",
                "declared_unit": "kilowatt hour",
                "supplier_unit": "megajoule",
                "amount_as_built": 0.0157,
                "same_quantity": False,
                "finding": "F99",
            }
        ],
    }
    # openLCA: the amount the database holds, in the supplier's unit, and a note beside it.
    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    archive = step.read_openlca(path(out, manifest, "openlca"))
    supply = archive["processes"][process_id((INVENTORY, "supply"))]
    (edge,) = [e for e in supply.exchanges if e.flow.id == flow_id((INVENTORY, "plant"))]
    assert (edge.amount, archive["units"][edge.unit.id].name) == (0.0157, "kilowatt hour")
    assert "0.0157 kilowatt hour" in edge.description and "Finding F99" in edge.description
    # SimaPro follows the Brightway interpretation.
    csv = step.read_simapro(path(out, manifest, "simapro"))
    (row,) = [r for r in csv["processes"][f"{INVENTORY}|supply"]["inputs"] if r["amount"] == 0.0157]
    assert row["unit"] == "MJ" and "Declared unit in the provider release" in row["comment"]
    # Brightway: the package is the database, declared unit included.
    restored = BW2Package.load_file(str(path(out, manifest, "brightway")))
    data = {obj["name"]: obj["data"] for obj in restored}[INVENTORY]
    assert data[(INVENTORY, "supply")]["exchanges"][1]["unit"] == "kilowatt hour"
    assert (
        restored[-1]["metadata"]["provenance"]["declared_units_of_another_quantity"][0]["finding"]
        == "F99"
    )
    # Scores from the files equal Brightway's: nothing was converted on the way.
    nodes = step.all_nodes(databases)
    name, _ = project(synthetic.with_a_declared_unit_of_another_quantity)
    expected = recompute.brightway(name, INVENTORY, CLIMATE)
    assert math.isclose(expected["supply"], 0.0157 * 0.15 + 0.9843 * 0.4798, rel_tol=1e-6)
    exported = recompute.openlca(path(out, manifest, "openlca"), nodes, step.NAMESPACE, CLIMATE)
    assert math.isclose(exported["supply"], 0.0157 * 3.6 * 0.15 + 0.9843 * 0.4798, rel_tol=1e-6)
    assert close(recompute.simapro(path(out, manifest, "simapro"), nodes, CLIMATE), expected)


def test_declared_unit_of_another_quantity_without_a_finding_says_so(tmp_path):
    manifest, out, _ = export(tmp_path, synthetic.with_a_declared_unit_of_another_quantity)
    (row,) = manifest["declared_units"]["another_quantity_written_as_built"]
    assert row["finding"] is None
    assert manifest["status"] == "completed"  # written as built; the audit raises the finding


def test_a_missing_note_of_the_declared_unit_is_found_out(tmp_path):
    manifest, out, databases = export(tmp_path, synthetic.with_a_declared_unit_of_another_quantity)
    nodes = step.all_nodes(databases)
    rows = [r for r in step.declared_unit_differences(nodes, step.load_labels())]
    assert [(r["dataset"], r["same_quantity"]) for r in rows] == [("supply", False)]
    marks = (CREDIT, "Modified Data")
    # The check passes on the file as written, and fails if it is asked for a note on an
    # exchange that has none.
    assert (
        step.check_openlca(path(out, manifest, "openlca"), nodes, step.NAMESPACE, marks, None, rows)
        == []
    )
    other = [rows[0] | {"supplier": "electricity-de"}]
    assert step.check_openlca(
        path(out, manifest, "openlca"), nodes, step.NAMESPACE, marks, None, other
    ) == [f"{(INVENTORY, 'supply')}: an exchange lacks the note of its declared unit"]


# --- Elementary flows: the ones in use, in the compartment they are in -------------------------


def test_flow_that_nothing_uses_stays_in_the_brightway_package_only(tmp_path):
    manifest, out, _ = export(tmp_path, synthetic.with_an_unused_flow)
    assert manifest["status"] == "completed", manifest["checks"]
    assert manifest["counts"]["elementary_flows"] == 9
    assert manifest["counts"]["elementary_flows_in_use"] == 8
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    flows = step.read_openlca(path(out, manifest, "openlca"))["flows"]
    assert flow_id((FLOWS, "krypton-air")) not in flows and len(flows) == 9 + 8
    assert "Krypton-85" not in path(out, manifest, "simapro").read_text(encoding="cp1252")
    restored = BW2Package.load_file(str(path(out, manifest, "brightway")))
    assert (FLOWS, "krypton-air") in {obj["name"]: obj["data"] for obj in restored}[FLOWS]


def test_compartments_of_the_build_go_to_their_simapro_section(tmp_path):
    manifest, out, databases = export(tmp_path, synthetic.with_ef_compartments)
    assert manifest["status"] == "completed", manifest["checks"]
    csv = step.read_simapro(path(out, manifest, "simapro"))
    rows = {
        (row["name"], *row["context"], row["unit"], row["amount"])
        for row in csv["processes"][f"{INVENTORY}|farm"]["elementary"]
    }
    assert rows == {
        ("sulfur dioxide", "Emissions to air", "Emissions to air, unspecified", "kg", 0.5),
        ("nitrate", "Emissions to water", "Emissions to fresh water", "kg", 1.5),
        ("zinc", "Emissions to soil", "Emissions to agricultural soil", "kg", 2.5),
        ("from arable", "Resources", "", "m2", 3.5),
        ("natural gas", "Resources", "Non-renewable energy resources from ground", "MJ", 4.5),
        # Two flows with one name in one compartment carry their code, and stay two.
        ("waste heat | heat-1", "Emissions to air", "", "MJ", 5.5),
        ("waste heat | heat-2", "Emissions to air", "", "MJ", 6.5),
        ("Uranium alpha", "Emissions to water", "river", "kBq", 7.5),
        ("Noise, road", "Non material emissions", "unspecified", "km", 8.5),
        # a biotic resource goes with the raw materials; without its block in the table of
        # labels the export stops, because the writer would put it under air
        ("wood, standing", "Resources", "", "m3", 9.5),
    }
    assert manifest["simapro"]["flows_named_with_their_code"] == 2
    # openLCA keeps the compartment as the database has it, and each flow its own id.
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    flows = step.read_openlca(path(out, manifest, "openlca"))["flows"]
    assert flows[flow_id((FLOWS, "nitrate-ef"))].category == (
        "Emissions/Emissions to water/Emissions to fresh water"
    )
    assert flows[flow_id((FLOWS, "heat-1"))].name == flows[flow_id((FLOWS, "heat-2"))].name


def test_writer_alone_puts_those_compartments_under_air_and_the_check_says_so(tmp_path):
    from bw_interchange_export import export_simapro_csv

    manifest, out, databases = export(tmp_path, synthetic.with_ef_compartments)
    nodes, marks = step.all_nodes(databases), (CREDIT, "Modified Data")
    export_simapro_csv(
        path(out, manifest, "brightway"), tmp_path / "bare.csv", quiet=True, product_naming="linked"
    )
    csv = step.read_simapro(tmp_path / "bare.csv")
    sections = {
        row["name"]: row["context"][0]
        for row in csv["processes"][f"{INVENTORY}|farm"]["elementary"]
    }
    assert sections["nitrate"] == "Emissions to air"  # a water emission
    problems, _ = step.check_simapro(tmp_path / "bare.csv", nodes, marks, step.load_labels())
    assert f"{(INVENTORY, 'farm')}: elementary flows differ from the database" in problems
    # The file the step wrote passes the same check.
    assert (
        step.check_simapro(path(out, manifest, "simapro"), nodes, marks, step.load_labels())[0]
        == []
    )


def test_compartment_that_no_table_names_fails_simapro_and_leaves_the_others(tmp_path):
    manifest, out, _ = export(tmp_path, synthetic.with_an_undeclared_compartment)
    assert manifest["status"] == "failed"
    entry = manifest["formats"]["simapro"]
    assert (entry["status"], entry["stage"]) == ("failed", "write")
    assert (
        "No SimaPro section is declared for these compartments: 'sky' (1 flows)" in entry["error"]
    )
    assert not list(out.glob("*.csv"))
    for kind in ("brightway", "openlca", "ilcd"):
        assert fine(manifest, kind), kind


def test_a_letter_the_simapro_file_lacks_is_spelled_out_and_read_back(tmp_path):
    manifest, out, databases = export(tmp_path, synthetic.with_letters_the_simapro_file_lacks)
    assert manifest["status"] == "completed", manifest["checks"]
    assert manifest["checks"]["simapro"]["passed"]
    csv = step.read_simapro(path(out, manifest, "simapro"))
    names = {row["name"] for row in csv["processes"][f"{INVENTORY}|heat"]["elementary"]}
    assert {"Gamma-butyrolactone", "alpha-hexachlorocyclohexane", "CO2 of a made-up kind"} <= names
    # no name of the file holds the "?" the writer puts for a character it can't encode
    assert not [name for name in names if "?" in name]
    assert manifest["simapro"]["flows_with_a_letter_spelled_out"] == [
        {"name": "CO₂ of a made-up kind", "written_as": "CO2 of a made-up kind"},
        {"name": "Γ-butyrolactone", "written_as": "Gamma-butyrolactone"},
        {"name": "α-hexachlorocyclohexane", "written_as": "alpha-hexachlorocyclohexane"},
    ]
    # the other formats hold the name as the database has it
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    flows = step.read_openlca(path(out, manifest, "openlca"))["flows"]
    assert flows[flow_id((FLOWS, "lactone"))].name == "Γ-butyrolactone"


def test_the_writer_alone_writes_a_question_mark_and_the_check_says_so(tmp_path):
    from bw_interchange_export import export_simapro_csv

    manifest, out, databases = export(tmp_path, synthetic.with_letters_the_simapro_file_lacks)
    nodes, marks = step.all_nodes(databases), (CREDIT, "Modified Data")
    export_simapro_csv(
        path(out, manifest, "brightway"), tmp_path / "bare.csv", quiet=True, product_naming="linked"
    )
    assert "?-butyrolactone" in (tmp_path / "bare.csv").read_text(encoding="cp1252")
    problems, _ = step.check_simapro(tmp_path / "bare.csv", nodes, marks, step.load_labels())
    assert f"{(INVENTORY, 'heat')}: elementary flows differ from the database" in problems


def test_a_spelled_out_name_that_another_flow_has_fails_simapro_and_leaves_the_others(tmp_path):
    """`α-HCH` is written `alpha-HCH`. Beside a flow that is named `alpha-HCH` in the same
    compartment the file could not be mapped back, so the SimaPro file is not written."""
    manifest, out, _ = export(tmp_path, synthetic.with_a_spelled_out_name_that_is_taken)
    assert manifest["status"] == "failed"
    entry = manifest["formats"]["simapro"]
    assert (entry["status"], entry["stage"]) == ("failed", "write")
    assert "1 elementary flow(s) would be written under a name that another flow" in entry["error"]
    assert "'α-hexachlorocyclohexane' as 'alpha-hexachlorocyclohexane'" in entry["error"]
    assert not list(out.glob("*.csv"))
    for kind in ("brightway", "openlca", "ilcd"):
        assert fine(manifest, kind), kind
    # two flows of one name that no rule rewrote still carry their code, and stay two
    # (test_compartments_of_the_build_go_to_their_simapro_section)


def test_a_name_that_no_rule_writes_fails_simapro_and_leaves_the_others(tmp_path):
    manifest, out, _ = export(tmp_path, synthetic.with_a_name_no_rule_writes)
    assert manifest["status"] == "failed"
    entry = manifest["formats"]["simapro"]
    assert (entry["status"], entry["stage"]) == ("failed", "write")
    assert "1 elementary flow(s) have a name or subcompartment with a character" in entry["error"]
    assert "'Snow ☃, made up' (U+2603)" in entry["error"]
    assert not list(out.glob("*.csv"))
    for kind in ("brightway", "openlca", "ilcd"):
        assert fine(manifest, kind), kind


def test_a_text_is_written_as_the_simapro_file_can_hold_it():
    assert step.simapro_text("Γ-butyrolactone") == ("Gamma-butyrolactone", [])
    # the Greek mu (U+03BC) is written as the micro sign (U+00B5), which the encoding has
    assert step.simapro_text("β-HCH, 5 \u03bcg, Ω") == ("beta-HCH, 5 \u00b5g, Omega", [])
    assert step.simapro_text("Äthan, 20 °C, 5 µm, café") == ("Äthan, 20 °C, 5 µm, café", [])
    assert step.simapro_text("CO₂ and m³") == ("CO2 and m³", [])
    assert step.simapro_text("Łódź ☃") == ("Łódź ☃", ["Ł", "ź", "☃"])


# --- An activity with a second product -----------------------------------------------------


def test_co_product_is_refused_by_simapro_linked_naming_and_the_other_formats_complete(
    tmp_path,
):
    manifest, out, _ = export(tmp_path, synthetic.with_co_product)
    assert manifest["status"] == "failed"
    entry = manifest["formats"]["simapro"]
    assert (entry["status"], entry["stage"]) == ("failed", "write")
    assert "co-product row names a product another block" in entry["error"]
    assert manifest["checks"]["simapro"]["problems"][0].startswith("write stopped: ValueError")
    assert "simapro" not in manifest["files"] and not list(out.glob("*.csv"))
    for kind in ("brightway", "openlca", "ilcd"):
        assert fine(manifest, kind), kind
    listed = {line.split("  ")[1] for line in (out / "SHA256SUMS").read_text().splitlines()}
    assert listed == {p.name for p in out.iterdir() if p.is_file()} - {"SHA256SUMS"}


def test_co_product_is_written_as_an_allocated_output_not_as_a_credit(tmp_path):
    manifest, out, databases = export(tmp_path, synthetic.with_co_product, simapro_naming="legacy")
    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    unit = step.read_openlca(path(out, manifest, "openlca"))["processes"][
        process_id((INVENTORY, "cogeneration"))
    ]
    (heat,) = [e for e in unit.exchanges if e.flow.id == flow_id((INVENTORY, "heat"))]
    assert (heat.is_input, heat.amount, heat.is_avoided_product) == (False, 2.0, None)
    assert unit.allocation_factors is None

    csv = step.read_simapro(path(out, manifest, "simapro"))
    products = csv["processes"][f"{INVENTORY}|cogeneration"]["products"]
    # Shares follow the bare amounts, 1 kWh against 2 MJ.
    assert [(p["name"], p["amount"], p["unit"], round(p["allocation"], 2)) for p in products] == [
        ("electricity, at cogeneration unit", 1.0, "kWh", 33.33),
        ("heat, at boiler", 2.0, "MJ", 66.67),
    ]
    assert csv["processes"][f"{INVENTORY}|cogeneration"]["avoided"] == []
    # Two blocks now make "heat, at boiler": both bread activities link ambiguously.
    assert manifest["simapro"]["links"] == {"resolved": 7, "ambiguous": 2, "missing": 6}


@pytest.mark.xfail(strict=True, reason="writers: a co-product is not exported as a credit")
def test_co_product_scores_computed_from_the_files_equal_brightways(tmp_path):
    manifest, out, databases = export(tmp_path, synthetic.with_co_product, simapro_naming="legacy")
    nodes = step.all_nodes(databases)
    name, _ = project(synthetic.with_co_product)
    expected = recompute.brightway(name, INVENTORY, CLIMATE)["cogeneration"]
    # The heat displaces the boiler's: Brightway credits it.
    assert math.isclose(expected, 0.6 - 2.0 * 0.064798, rel_tol=1e-6)
    from_openlca = recompute.openlca(path(out, manifest, "openlca"), nodes, step.NAMESPACE, CLIMATE)
    from_simapro = recompute.simapro(path(out, manifest, "simapro"), nodes, CLIMATE)
    # Today: 0.6 from the openLCA file (no credit) and 0.2 from the SimaPro file (a third).
    assert math.isclose(from_openlca["cogeneration"], expected, rel_tol=1e-6)
    assert math.isclose(from_simapro["cogeneration"], expected, rel_tol=1e-6)


# --- Elementary flows -------------------------------------------------------------------


def test_elementary_flows_get_minted_ids_and_brightway_names_today(base):
    manifest, out, databases = base
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    flows = step.read_openlca(path(out, manifest, "openlca"))["flows"]
    written = {
        code: (f.id, f.name, f.category, f.cas)
        for code in synthetic.databases()[FLOWS]
        for f in [flows[flow_id(code)]]
    }
    seed = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/sentier-dev/sentier-bafu")
    minted = str(uuid.uuid5(seed, "synthetic-flows|co2-air"))
    assert minted == "9148fa77-8cd0-5af7-8607-af1e6ff33ca9"
    assert written[(FLOWS, "co2-air")] == (minted, "Carbon dioxide, fossil", "air", "000124-38-9")
    assert written[(FLOWS, "co2-air-urban")][1:3] == (
        "Carbon dioxide, fossil",
        "air/high population density",
    )
    assert written[(FLOWS, "water-river")][1:3] == ("Water, river", "natural resource/in water")
    # The id is a function of the namespace, the database name and the code, nothing else.
    other, _ = step.olca_ids("https://example.org/another-project")
    assert other((FLOWS, "co2-air")) != written[(FLOWS, "co2-air")][0]

    csv = step.read_simapro(path(out, manifest, "simapro"))
    rows = {
        (row["name"], *row["context"])
        for process in csv["processes"].values()
        for row in process["elementary"]
    }
    assert rows == {
        ("Carbon dioxide, fossil", "Emissions to air", ""),
        ("Carbon dioxide, fossil", "Emissions to air", "high population density"),
        ("Methane, fossil", "Emissions to air", "low population density"),
        ("Radon-222", "Emissions to air", ""),
        ("Nitrate", "Emissions to water", "ground-"),
        ("Cadmium", "Emissions to soil", "agricultural"),
        ("Water, river", "Resources", "in water"),
        ("Occupation, arable", "Resources", "land"),
    }


def test_both_readers_reject_a_wrong_side_even_when_the_amount_and_flow_match(base):
    manifest, out, databases = base
    nodes = copy.deepcopy(step.all_nodes(databases))
    wheat = nodes[(INVENTORY, "wheat")]
    exchange = next(e for e in wheat["exchanges"] if tuple(e["input"]) == (FLOWS, "water-river"))
    assert exchange["source_direction"] == "input"
    exchange["source_direction"] = "output"
    marks = (CREDIT, "Modified Data")
    for name, check in (("ilcd", step.check_ilcd), ("openlca", step.check_openlca)):
        problems = check(path(out, manifest, name), nodes, step.NAMESPACE, marks)
        assert len(problems) == 1 and "wheat" in problems[0]


def test_ilcd_names_a_mapped_flow_and_retains_the_inventory_alias(tmp_path):
    def alias(flows, inventory):
        rows = inventory["wheat"]["_exchanges"]
        for index, row in enumerate(rows):
            if row[1] == "nitrate-water":
                rows[index] = (*row, {"name": "Inventory label for nitrate"})

    manifest, out, _ = export(tmp_path, alias)
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    fid = flow_id((FLOWS, "nitrate-water"))
    with zipfile.ZipFile(path(out, manifest, "ilcd")) as archive:
        flow = ElementTree.fromstring(archive.read(f"ILCD/flows/{fid}.xml"))
        assert flow.findtext(".//{*}name/{*}baseName") == "Nitrate"
        for member in archive.namelist():
            if member.startswith("ILCD/processes/"):
                doc = ElementTree.fromstring(archive.read(member))
                for row in doc.findall(".//{*}exchanges/{*}exchange"):
                    ref = row.find("{*}referenceToFlowDataSet")
                    if ref.get("refObjectId") == fid:
                        assert ref.findtext("{*}shortDescription") == "Nitrate"
                        assert "Source exchange name: Inventory label for nitrate" in row.findtext(
                            "{*}generalComment"
                        )
                        return
    pytest.fail("Missing nitrate exchange")


def test_signed_exchange_uses_its_declared_side_in_both_formats(tmp_path):
    def add_rows(flows, inventory):
        inventory["wheat"]["_exchanges"].extend(
            [
                ("biosphere", "water-river", -0.125, {"source_direction": "input"}),
                ("biosphere", "water-river", -0.125, {"source_direction": "output"}),
            ]
        )

    manifest, out, databases = export(tmp_path, add_rows)
    assert manifest["checks"]["ilcd"]["passed"] and manifest["checks"]["openlca"]["passed"]
    flow_id, process_id = step.olca_ids(step.NAMESPACE)
    proc = step.read_openlca(path(out, manifest, "openlca"))["processes"][
        process_id((INVENTORY, "wheat"))
    ]
    written = [
        x.is_input
        for x in proc.exchanges
        if x.amount == -0.125 and x.flow.id == flow_id((FLOWS, "water-river"))
    ]
    assert sorted(written) == [False, True]


def test_openlca_emissions_are_outputs_and_resources_inputs(base):
    manifest, out, databases = base
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    resources = {
        flow_id(key) for key, node in databases[FLOWS]["data"].items()
        if node["type"] == "natural resource"
    }  # fmt: skip
    archive = step.read_openlca(path(out, manifest, "openlca"))
    for process in archive["processes"].values():
        for exchange in process.exchanges:
            flow = archive["flows"][exchange.flow.id]
            if flow.flow_type == o.FlowType.ELEMENTARY_FLOW:
                assert exchange.is_input == (flow.id in resources)


@pytest.mark.xfail(strict=True, reason="JSON-LD writer: product flows take the activity's name")
def test_openlca_product_flow_is_named_after_the_reference_product(base):
    manifest, out, _ = base
    flow_id, _ = step.olca_ids(step.NAMESPACE)
    flows = step.read_openlca(path(out, manifest, "openlca"))["flows"]
    assert flows[flow_id((INVENTORY, "bread-ch"))].name == "bread"


# --- The command ---------------------------------------------------------------------------


def _arguments(tmp_path, *more):
    name, names = project()
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps(run_summary()))
    arguments = ["--brightway-dir", BRIGHTWAY_DIR, "--project", name]
    arguments += [x for database in names for x in ("--database", database)]
    arguments += ["--summary", str(summary), "--release", RELEASE, "--out", str(tmp_path / "out")]
    return [*arguments, *more]


def test_command_writes_the_exports_and_reports_the_read_back(tmp_path, capsys):
    step.main(_arguments(tmp_path, "--source-sha256", "cd" * 32, "--name", "demo"))
    output = capsys.readouterr().out
    for kind in ("openlca", "ilcd", "simapro"):
        assert f"{kind}: read back and matches" in output
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [
        "MODIFICATIONS.json",
        "MODIFICATIONS.md",
        "SHA256SUMS",
        "demo-ilcd.zip",
        "demo-openlca.zip",
        "demo-simapro.csv",
        "demo.bw2package",
        "manifest.json",
    ]
    manifest = json.loads((tmp_path / "out/manifest.json").read_text())
    assert manifest["source"]["sha256"] == "cd" * 32


def test_credit_can_be_given_for_data_that_is_not_bafus(tmp_path):
    manifest, out, _ = export(tmp_path, credit="Made-up test data")
    assert manifest["status"] == "completed"
    assert manifest["credit"] == "Made-up test data"
    assert "Source: Made-up test data." in manifest["statement"]
    assert "Swiss Federal Administration" not in manifest["statement"]


def test_command_exits_1_when_a_read_back_differs(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit:
        step.main(_arguments(tmp_path, "--simapro-product-naming", "legacy"))
    assert exit.value.code == 1
    assert "simapro: DIFFERS" in capsys.readouterr().out


def test_command_needs_the_summary_and_an_explicit_brightway_folder(tmp_path, capsys):
    arguments = _arguments(tmp_path)
    without_summary = [
        a for a in arguments if a not in ("--summary", str(tmp_path / "summary.json"))
    ]
    with pytest.raises(SystemExit) as exit:
        step.main(without_summary)
    assert exit.value.code == 2 and "--summary" in capsys.readouterr().err
    with pytest.raises(SystemExit) as exit:
        step.main(arguments[2:])
    assert exit.value.code == 2 and "--brightway-dir" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="Not exported: No Brightway project 'nope'"):
        step.main([*arguments[:3], "nope", *arguments[4:]])


# --- The patched copy as ecoSpold v1 again ---------------------------------------------

ECOSPOLD = """<?xml version='1.0' encoding='UTF-8'?>
<ecoSpold xmlns="http://www.EcoInvent.org/EcoSpold01" xmlns:bcf="urn:bafu-community-fixes:extensions:1">
  <dataset number="{number}" generator="made up" timestamp="2026-01-01T00:00:00">
    <metaInformation>
      <processInformation>
        <referenceFunction datasetRelatesToProduct="true" name="{code}" localName="{code}" infrastructureProcess="false" amount="1.0" unit="kg" category="made up" subCategory="made up" localCategory="made up" localSubCategory="made up"{comment}/>
        <geography location="CH" text=""/>
        <technology text="Made up"/>
        <timePeriod dataValidForEntirePeriod="true">
          <startDate>2026-01-01</startDate>
          <endDate>2026-12-31</endDate>
        </timePeriod>
        <dataSetInformation type="1" impactAssessmentResult="false" timestamp="2026-01-01T00:00:00" version="1.0" internalVersion="1.0" energyValues="0" languageCode="en" localLanguageCode="de"/>
      </processInformation>
      <modellingAndValidation>
        <representativeness percent="100.0"/>
        <source number="1" sourceType="0" firstAuthor="Doe J." additionalAuthors="" year="2026" title="Made up" placeOfPublications="Nowhere"/>
        <validation proofReadingDetails="" proofReadingValidator="1"/>
      </modellingAndValidation>
      <administrativeInformation>
        <dataEntryBy person="1"/>
        <dataGeneratorAndPublication person="1" dataPublishedIn="0" copyright="false" accessRestrictedTo="0"/>
        <person number="1" name="Jane Doe" address="Nowhere" companyCode="MADEUPX" countryCode="CH"/>
      </administrativeInformation>
    </metaInformation>
    <flowData>
      <exchange number="{number}" category="made up" subCategory="made up" name="{code}" location="CH" unit="kg" meanValue="1.0" uncertaintyType="0" infrastructureProcess="false">
        <outputGroup>0</outputGroup>
      </exchange>
    </flowData>{extensions}
  </dataset>
</ecoSpold>
"""  # noqa: E501
CHANGED_BY = """
    <bcf:extensions>
      <bcf:dataset>
        <bcf:patch>0001-flour-share</bcf:patch>
      </bcf:dataset>
    </bcf:extensions>"""


def patched_files(folder):
    """Made-up EcoSpold 1 files, one for every activity of the synthetic database, as a
    patch run would have written them, and their `(count, fingerprint)`."""
    folder.mkdir()
    codes = sorted(synthetic.databases()[INVENTORY])
    for number, (_, code) in enumerate(codes, start=1):
        text = ECOSPOLD.format(
            number=number,
            code=code,
            comment="" if code == "heat" else ' generalComment="Made up."',
            extensions=CHANGED_BY if code == "bread-ch" else "",
        )
        (folder / f"process_{code}.xml").write_text(text, encoding="utf-8")
    digest = hashlib.sha256()
    for file in sorted(folder.iterdir()):
        digest.update(file.name.encode() + b"\0" + file.read_bytes())
    return len(codes), digest.hexdigest()


def ecospold_export(tmp_path, change=None):
    """The export with the files of the patch run: `(manifest, folder)`. `change(files)`
    runs after the summary was written, as something that happened to the files since."""
    files = tmp_path / "patched"
    count, fingerprint = patched_files(files)
    name, names = project()
    databases = step.load_databases(name, names)
    databases[INVENTORY]["metadata"][step.MARKER] = marker(built_release_tree_sha256=fingerprint)
    summary = run_summary()
    summary["output"] = {"files": count, "bytes": 1, "fingerprint": fingerprint}
    if change:
        change(files)
    out = tmp_path / "out"
    manifest = step.export_release(databases, summary, out, release=RELEASE, ecospold=files)
    return manifest, out


@pytest.fixture(scope="module")
def ecospold(tmp_path_factory):
    return ecospold_export(tmp_path_factory.mktemp("ecospold"))


def test_the_patched_files_are_packed_as_ecospold_v1_and_read_back(ecospold):
    manifest, out = ecospold
    assert manifest["status"] == "completed"
    assert manifest["formats"]["ecospold1"]["status"] == "completed"
    assert set(manifest["formats"]["ecospold1"]["seconds"]) == {"write", "read back"}
    assert manifest["checks"]["ecospold1"] == {
        "passed": True, "problems": [], "total": 0, "depth": "compared"
    }  # fmt: skip
    assert list(manifest["formats"]) == ["brightway", "openlca", "ilcd", "simapro", "ecospold1"]
    archive = path(out, manifest, "ecospold1")
    assert archive.name == "synthetic-2026-v1-patched-ecospold1.zip"
    assert (
        f"{manifest['files']['ecospold1']['sha256']}  {archive.name}"
        in (out / "SHA256SUMS").read_text()
    )
    assert manifest["ecospold1"]["written"]["files"] == 9
    assert manifest["ecospold1"]["written"]["datasets"] == 9
    assert manifest["ecospold1"]["inside"] == [
        "MODIFICATIONS.json",
        "MODIFICATIONS.md",
        "NOTICE.txt",
    ]
    assert "lxml" in manifest["tools"]


def test_every_ecospold_dataset_carries_the_label_the_credit_and_what_changed_it(ecospold):
    manifest, out = ecospold
    part = "Modified Data: part of a patched copy of SYNTHETIC:2026 v1, not BAFU's original."
    with zipfile.ZipFile(path(out, manifest, "ecospold1")) as archive:
        names = [name for name in archive.namelist() if name.endswith(".xml")]
        texts = {name: archive.read(name).decode() for name in names}
        record, notice = archive.read("MODIFICATIONS.json"), archive.read("NOTICE.txt").decode()
    assert len(texts) == 9
    for text in texts.values():
        assert f'<bcf:dataset label="Modified Data" credit="{CREDIT}"' in text
        assert f'generalComment="{part}' in text
        assert f"Source: {CREDIT}." in text
    bread, heat = texts["process_bread-ch.xml"], texts["process_heat.xml"]
    assert f"{part} Changed by: 0001-flour-share. Source: {CREDIT}.&#10;&#10;Made up." in bread
    assert "<bcf:patch>0001-flour-share</bcf:patch>" in bread
    # a dataset that had no comment has the note alone
    assert f'generalComment="{part} Source: {CREDIT}."' in heat
    assert record == (out / "MODIFICATIONS.json").read_bytes()
    assert notice.startswith(manifest["statement"])


def test_without_the_files_of_a_patch_run_nothing_is_packed_as_ecospold(base):
    manifest, out, _ = base
    assert "ecospold1" not in manifest
    assert "ecospold1" not in manifest["formats"] and "ecospold1" not in manifest["checks"]
    assert "ecospold1" not in manifest["files"]
    assert not list(out.glob("*ecospold*"))


def test_files_that_are_not_the_ones_of_the_patch_run_fail_ecospold_and_leave_the_others(
    tmp_path,
):
    def change(files):
        file = files / "process_wheat.xml"
        file.write_text(file.read_text().replace('meanValue="1.0"', 'meanValue="2.0"'))

    manifest, out = ecospold_export(tmp_path, change)
    assert manifest["status"] == "failed"
    entry = manifest["formats"]["ecospold1"]
    assert (entry["status"], entry["stage"]) == ("failed", "write")
    assert "are not the ones the summary of the patch run describes" in entry["error"]
    assert not manifest["checks"]["ecospold1"]["passed"]
    assert "ecospold1" not in manifest["files"] and not list(out.glob("*ecospold*"))
    for kind in ("brightway", "openlca", "ilcd", "simapro"):
        assert fine(manifest, kind), kind


def test_an_ecospold_archive_without_the_label_is_found_out(tmp_path, monkeypatch):
    monkeypatch.setattr(step.ecospold_export, "label", lambda root, note, mark, credit: None)
    manifest, _ = ecospold_export(tmp_path)
    entry, check = manifest["formats"]["ecospold1"], manifest["checks"]["ecospold1"]
    assert (entry["status"], entry["stage"]) == ("failed", "read back")
    assert check["total"] == 2 * 9
    assert "the extension lacks the label or the credit" in " ".join(check["problems"])
    assert manifest["status"] == "failed"


def test_a_contributions_database_is_not_packed_as_ecospold(tmp_path):
    files = tmp_path / "patched"
    patched_files(files)
    name, names = project()
    databases = step.load_databases(name, names)
    databases[INVENTORY]["metadata"][step.MARKER] = marker(
        contribution={
            "id": "C900",
            "name": "other-flour",
            "step": "C900-other-flour",
            "database": "synthetic-v1-c900-other-flour",
            "title": "A made-up contribution",
            "authored_by": "Ann Author",
            "authorised_by": None,
            "layer_sha256": "0" * 64,
            "changes": [],
        }
    )
    with pytest.raises(step.ExportError, match="no patch run wrote the database of contribution"):
        step.export_release(
            databases, run_summary(), tmp_path / "out", release=RELEASE, ecospold=files
        )
    assert not (tmp_path / "out").exists()


def test_command_takes_the_folder_of_the_patch_run_and_says_how_ecospold_ended(tmp_path, capsys):
    patched_files(tmp_path / "patched")  # not the files the summary of `_arguments` describes
    with pytest.raises(SystemExit) as exit:
        step.main(_arguments(tmp_path, "--ecospold", str(tmp_path / "patched")))
    assert exit.value.code == 1
    output = capsys.readouterr().out
    assert "ecospold1: NOT WRITTEN (EcospoldError: The files in " in output
    assert "simapro: read back and matches" in output


def test_no_file_names_who_confirmed_a_problem_for_the_provider(tmp_path):
    """The run summary may name a person who confirmed for the provider. The files may be
    handed on, so the record in them says only the organisation and the date."""
    files = tmp_path / "patched"
    count, fingerprint = patched_files(files)
    name, names = project()
    databases = step.load_databases(name, names)
    databases[INVENTORY]["metadata"][step.MARKER] = marker(built_release_tree_sha256=fingerprint)
    summary = run_summary()
    summary["output"] = {"files": count, "bytes": 1, "fingerprint": fingerprint}
    summary["steps"][1]["confirmed_by"] = "Jane Someone, BAFU (email, 12 October 2026)"
    out = tmp_path / "out"
    manifest = step.export_release(databases, summary, out, release=RELEASE, ecospold=files)
    assert manifest["status"] == "completed"
    record = json.loads((out / "MODIFICATIONS.json").read_text())
    (step_,) = [entry for entry in record["steps"] if entry["id"] == "0001-flour-share"]
    assert step_["confirmed_by"] == "BAFU (12 October 2026)"
    assert "Confirmed by: BAFU (12 October 2026)" in (out / "MODIFICATIONS.md").read_text()
    texts = [path.read_bytes() for path in out.iterdir() if path.suffix in (".json", ".md", ".csv")]
    texts += [bz2.decompress(path.read_bytes()) for path in out.glob("*.bw2package")]
    for archive in out.glob("*.zip"):
        with zipfile.ZipFile(archive) as packed:
            texts += [packed.read(member) for member in packed.namelist()]
    assert texts and not any(b"Jane Someone" in text for text in texts)
