"""A flow that names a country takes that country's factor (``located.py``): in water use
by default, in every method that has one with ``located_everywhere``, in none without
``include_located``.

The made-up climate method has a factor of DE; the tests that read the step through it ask
for every method. The made-up water use and land use methods (`add_water_and_land_use`)
show the default."""

import json
from types import MappingProxyType

import pytest
from conftest import B1, B2, CLIMATE, E1, E2, FLOWS, IONISING, P1, P1_CLIMATE_SCORE
from sentier_brightway.bridge import BridgeEntry, load_bridge
from sentier_brightway.constants import BIOSPHERE_DB
from sentier_brightway.methods import MethodSpec, load_methods

import bafu_brightway
from bafu_brightway import cli
from bafu_brightway.countries import load_factors_of_countries
from bafu_brightway.located import WATER_USE, locate, located_code, of_methods

E1_DE = located_code(E1, "DE")
LAND_USE = "ef-3.1:land-use"


#: the factors of single countries of the methods a test made with `spec`, by method id:
#: the installer's methods do not hold them, so they are handed to `locate` beside the methods
COUNTRIES: dict = {}


@pytest.fixture(autouse=True)
def no_factors_of_countries_left_over():
    COUNTRIES.clear()


def spec(method_id, cfs, located=None):
    if located:
        COUNTRIES[method_id] = MappingProxyType(located)
    return MethodSpec(
        key=("sentier", "EF v3.1", method_id),
        method_id=method_id,
        unit="x",
        description="",
        cfs=tuple(cfs.items()),
        flow_context=MappingProxyType({}),
        flow_name=MappingProxyType({}),
    )


def entry(code, location=None):
    return BridgeEntry(target_code=code, target_unit="kilogram", target_location=location)


def test_the_factors_of_single_countries_are_read_beside_the_methods(data_root):
    climate, ionising = load_methods(data_root)
    # the made-up climate method has a factor of 2.0 for E1 in DE beside the 1.0 without one.
    # The installer's reader leaves it out; this package reads it from the same file.
    assert dict(climate.cfs) == {E1: 1.0}
    countries = load_factors_of_countries(data_root)
    assert {method: dict(found) for method, found in countries.items()} == {
        CLIMATE: {(E1, "DE"): 2.0}
    }


def test_a_flow_that_names_a_country_takes_that_countrys_factor():
    bridge = {"water-de": entry("w", "DE"), "water": entry("w"), "other": entry("o", "DE")}
    methods = (
        spec("water-use", {"w": 40.0}, {("w", "DE"): 1.5, ("w", "FR"): 9.0}),
        spec("land-use", {"w": 7.0, "o": 3.0}),  # knows the flow, has no factor of DE
        spec("climate", {"c": 1.0}),  # does not know the flow
    )
    found = locate(bridge, methods, COUNTRIES)
    key = located_code("w", "DE")
    assert found.nodes == {key: ("w", "DE")}
    # the flow that names DE moves to the target of its own; the others stay
    assert found.bridge["water-de"].target_code == key
    assert found.bridge["water-de"].target_location == "DE"
    assert found.bridge["water"].target_code == "w"
    # "o" names DE too, and no method has a factor of DE for it: it keeps its target
    assert found.bridge["other"].target_code == "o"
    assert (found.flows, found.flows_without) == (1, 1)
    water, land, climate = (dict(m.cfs) for m in found.methods)
    assert water == {"w": 40.0, key: 1.5}  # the country's own factor
    assert land == {"w": 7.0, "o": 3.0, key: 7.0}  # the factor without a location
    assert climate == {"c": 1.0}  # still none
    assert found.per_method == {"water-use": 1}
    # no factor of a country nobody names is installed
    assert all("FR" not in code for m in found.methods for code, _ in m.cfs)


def test_two_flows_of_one_country_share_one_target_and_a_second_pass_changes_nothing():
    bridge = {"a": entry("w", "DE"), "b": entry("w", "DE")}
    methods = (spec("water-use", {"w": 40.0}, {("w", "DE"): 1.5}),)
    once = locate(bridge, methods, COUNTRIES)
    assert len(once.nodes) == 1 and once.flows == 2
    twice = locate(once.bridge, once.methods, COUNTRIES)
    assert twice.bridge == once.bridge
    assert (dict(twice.nodes), twice.flows, twice.flows_without) == (dict(once.nodes), 2, 0)
    # the report publishes `per_method`: empty on a second pass would read "nothing moves"
    assert dict(once.per_method) == {"water-use": 1} == dict(twice.per_method)
    assert [dict(m.cfs) for m in twice.methods] == [dict(m.cfs) for m in once.methods]


def test_without_a_named_country_nothing_changes():
    bridge = {"a": entry("w")}
    methods = (spec("water-use", {"w": 40.0}, {("w", "DE"): 1.5}),)
    found = locate(bridge, methods, COUNTRIES)
    assert found.bridge is bridge and found.methods is methods
    assert (dict(found.nodes), found.flows, found.flows_without) == ({}, 0, 0)


def name_the_country(data_root, source_code=B1, location="DE"):
    """Make the made-up mapping state a country for one flow, as sentier-mappings does."""
    path = data_root / "sentier-mappings/data/bafu-2026-v1__ef-3.1/biosphere-1-curated.json"
    package = json.loads(path.read_text())
    for item in package["replace"]:
        if item["source"]["code"] == source_code:
            item["target"]["location"] = location
    path.write_text(json.dumps(package))


def test_the_build_gives_the_flow_a_node_of_its_country_and_scores_with_its_factor(data_root):
    name_the_country(data_root)
    assert load_bridge(data_root)[B1].target_location == "DE"
    result = bafu_brightway.assemble(data_root, located_everywhere=True)
    node = result.biosphere[(BIOSPHERE_DB, E1_DE)]
    base = result.biosphere[(BIOSPHERE_DB, E1)]
    assert node["name"] == f"{base['name']}, DE" and node["location"] == "DE"
    assert (node["categories"], node["type"]) == (base["categories"], base["type"])
    assert node["unit"] == "kilogram"  # the unit of the links that end on it
    assert "location" not in base
    # every exchange of the flow is on the country's node
    inputs = [
        exchange["input"]
        for process in result.inventory.values()
        for exchange in process["exchanges"]
        if exchange["type"] == "biosphere"
    ]
    assert (BIOSPHERE_DB, E1_DE) in inputs and (BIOSPHERE_DB, E1) not in inputs
    climate = next(m for m in result.methods if m.method_id == CLIMATE)
    ionising = next(m for m in result.methods if m.method_id == IONISING)
    assert dict(climate.cfs)[(BIOSPHERE_DB, E1_DE)] == 2.0
    assert dict(climate.cfs)[(BIOSPHERE_DB, E1)] == 1.0
    assert (BIOSPHERE_DB, E1_DE) not in dict(ionising.cfs)  # that method does not know E1
    assert result.coverage.flows_located == 1
    assert result.links[B1].target_code == E1_DE and result.links[B2].target_code == E2
    # the methods in which naming a country can move a score: climate has DE's factor,
    # ionising radiation does not know the flow
    assert result.coverage.located_by_method == ((CLIMATE, 1),)
    assert f"a country's own factor in: {CLIMATE} (1)" in bafu_brightway.render(result.coverage)


def test_a_build_from_links_that_are_located_already_writes_the_whole_node(data_root):
    """A second pass finds the targets of countries in place. The node must still get its
    name, its categories and its location, not the bare code."""
    from sentier_brightway.flows import load_ef_flows, load_source_flows
    from sentier_brightway.inventory import load_inventory

    name_the_country(data_root)
    countries = load_factors_of_countries(data_root)
    once = locate(load_bridge(data_root), load_methods(data_root), countries)
    assert once.bridge[B1].target_code == E1_DE
    tables = (
        load_inventory(data_root),
        load_ef_flows(data_root),
        load_source_flows(data_root, "bafu-2026"),
    )
    first = bafu_brightway.assemble(data_root, located_everywhere=True)
    first = first.biosphere[(BIOSPHERE_DB, E1_DE)]
    again = bafu_brightway.build(
        *tables,
        bridge=once.bridge,
        methods=once.methods,
        countries=countries,
        located_everywhere=True,
    )
    node = again.biosphere[(BIOSPHERE_DB, E1_DE)]
    assert node == first and node["location"] == "DE" and node["name"].endswith(", DE")
    assert again.coverage.flows_located == 1


def test_the_report_says_which_flows_name_a_country_without_a_factor_of_its_own(data_root):
    """B2 names FR, and no method has a factor of FR: it keeps the factor without a
    location, and the report says so beside the flows that were located."""
    name_the_country(data_root)
    name_the_country(data_root, source_code=B2, location="FR")
    result = bafu_brightway.assemble(data_root, located_everywhere=True)
    assert result.links[B2].target_code == E2
    assert (result.coverage.flows_located, result.coverage.flows_named_without) == (1, 1)
    line = (
        "  1 of the linked flows name a country for which no method has a factor of that "
        "country; they keep the factor without a location"
    )
    assert line in bafu_brightway.render(result.coverage)
    # by default only water use's factors of countries are taken, and the made-up data has
    # none: B1's factor of DE is climate change's, so both flows keep the factor without one
    default = bafu_brightway.assemble(data_root)
    assert (default.coverage.flows_located, default.coverage.flows_named_without) == (0, 2)
    line = (
        "  2 of the linked flows name a country for which water use has no factor of that "
        "country; they keep the factor without a location"
    )
    assert line in bafu_brightway.render(default.coverage)
    # with the countries' factors left out, no flow is counted either way
    plain = bafu_brightway.assemble(data_root, include_located=False)
    assert (plain.coverage.flows_located, plain.coverage.flows_named_without) == (0, 0)
    assert "name a country" not in bafu_brightway.render(plain.coverage)


def test_the_score_follows_the_countrys_factor(data_root, tmp_path):
    """P1 emits 1 kg of the flow itself and 0.5 kg per kWh through 2 kWh of P2: with the
    factor of DE (2.0) in place of 1.0 its climate score doubles."""
    from sentier_brightway.backtest import by_short
    from sentier_brightway.backtest.scorer import score_all

    name_the_country(data_root)
    scores = {}
    for name, located in (("with", True), ("without", False)):
        out = tmp_path / name
        bafu_brightway.import_files(
            out, data_root=data_root, include_located=located, located_everywhere=located
        )
        frame = score_all(out, (by_short("climate"),)).frame.set_index("code")
        scores[name] = float(frame.loc[P1, "climate"])
    assert scores["without"] == pytest.approx(P1_CLIMATE_SCORE)
    assert scores["with"] == pytest.approx(2 * P1_CLIMATE_SCORE)


def test_the_report_says_how_many_flows_take_a_countrys_factor(data_root, capsys):
    name_the_country(data_root)
    command = ["coverage", "--data-root", str(data_root)]
    assert cli.main([*command, "--located-in-every-method"]) == 0
    assert (
        "1 of the linked flows name a country and take that country's factor where a method has one"
    ) in capsys.readouterr().out
    # the made-up factor of DE is climate change's, which the default does not take
    assert cli.main(command) == 0
    assert "1 of the linked flows name a country for which water use has no factor" in (
        capsys.readouterr().out
    )
    assert cli.main([*command, "--skip-located"]) == 0
    assert "name a country" not in capsys.readouterr().out


def test_a_data_root_that_names_no_country_builds_as_before(data_root):
    result = bafu_brightway.assemble(data_root)
    assert result.coverage.flows_located == 0
    assert not any("@" in code for _, code in result.biosphere)


def add_factor_of_a_country(data_root, method_id, code, location, value):
    """Give a made-up method one more factor of a single country."""
    import pandas as pd

    path = data_root / "sentier-methods/data/01-ef-3.1/characterization-factors.parquet"
    table = pd.read_parquet(path)
    row = table[(table["method_id"] == method_id) & table["location"].isna()].iloc[[0]].copy()
    row["flow"] = FLOWS + code
    row["factor_value"] = value
    row["location"] = location
    pd.concat([table, row], ignore_index=True).to_parquet(path, index=False)


def test_the_same_factor_of_a_country_twice_is_refused(data_root):
    add_factor_of_a_country(data_root, CLIMATE, E1, "DE", 5.0)  # the made-up data has one
    with pytest.raises(ValueError, match="duplicate .method_id, flow, location."):
        load_factors_of_countries(data_root)


def test_the_links_of_brightway_flows_take_the_country_from_the_mapping(data_root, tmp_path):
    """The links end ``Water, CH`` and ``Water`` on one flow and state no country. The
    mapping does, and the build follows it in the second linking too."""
    from test_brightway_flows import rows, write

    name_the_country(data_root)
    links = write(tmp_path / "targets.csv", rows())
    result = bafu_brightway.assemble(data_root, flow_links=links, located_everywhere=True)
    assert result.links[B1].target_code == E1_DE
    assert result.biosphere[(BIOSPHERE_DB, E1_DE)]["location"] == "DE"
    climate = next(m for m in result.methods if m.method_id == CLIMATE)
    assert dict(climate.cfs)[(BIOSPHERE_DB, E1_DE)] == 2.0
    assert result.coverage.flows_located == 1 and result.coverage.linking == "brightway-flows"
    # not by default, where the factor of DE is climate change's and not water use's
    default = bafu_brightway.assemble(data_root, flow_links=links)
    assert default.links[B1].target_code == E1 and default.coverage.flows_located == 0
    # and not where it is switched off
    plain = bafu_brightway.assemble(data_root, flow_links=links, include_located=False)
    assert plain.links[B1].target_code == E1 and plain.coverage.flows_located == 0


def test_a_flow_outside_ef_takes_the_countrys_factor_of_the_flow_named_for_it(data_root, tmp_path):
    """Uranium is linked to a flow outside EF 3.1 that takes its factors from E2. Where the
    BAFU flow names a country and E2 has that country's factor, the flow takes it too."""
    from test_brightway_flows import OUTSIDE, rows, write

    add_factor_of_a_country(data_root, IONISING, E2, "FR", 9.0)
    name_the_country(data_root, B2, "FR")
    links = write(tmp_path / "targets.csv", rows())
    result = bafu_brightway.assemble(data_root, flow_links=links, located_everywhere=True)
    key = located_code(OUTSIDE, "FR")
    assert result.links[B2].target_code == key
    ionising = next(m for m in result.methods if m.method_id == IONISING)
    factors = dict(ionising.cfs)
    assert factors[(BIOSPHERE_DB, key)] == 9.0
    assert factors[(BIOSPHERE_DB, OUTSIDE)] == 3.0  # the factor without a location, carried
    node = result.biosphere[(BIOSPHERE_DB, key)]
    assert node["name"] == "uranium-238, to a lake, FR" and node["unit"] == "kilo Becquerel"


def test_the_measurement_says_what_the_countrys_factor_changes(data_root, tmp_path):
    """`scripts/compare_located_factors.py`, on the made-up data with one flow that names a
    country: both datasets emit it, and both double in climate change and move nowhere else.
    The script compares every method's factors of countries with none, so the made-up
    factor of climate change counts."""
    import importlib.util
    from pathlib import Path

    script = Path(__file__).parents[1] / "scripts" / "compare_located_factors.py"
    spec = importlib.util.spec_from_file_location("compare_located_factors", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    name_the_country(data_root)
    out = tmp_path / "comparison.json"
    arguments = ["--data-root", str(data_root), "--work", str(tmp_path / "work")]
    assert module.main([*arguments, "--out", str(out)]) == 0
    found = json.loads(out.read_text())
    assert found["data"] == "supplied with --data-root"
    flows = found["flows"]
    assert flows["flows_that_name_a_country"] == 1
    assert flows["of_which_take_a_factor_of_their_country"] == 1
    assert flows["targets_with_the_methods_own_factor_of_the_country"] == {CLIMATE: 1}
    assert flows["name_a_country_no_method_has_a_factor_for"] == 0
    assert found["scores"]["datasets"] == 2
    assert found["scores"]["categories_in_which_a_dataset_moves"] == [
        {
            "category": "climate",
            "method": CLIMATE,
            "moved_over_1_percent": 2,
            "moved_over_10_percent": 2,
            "lower": 0,
            "higher": 2,
            "near_zero_no_direction": 0,
            "floor": pytest.approx(1e-9 * P1_CLIMATE_SCORE, rel=0.5),
        }
    ]
    assert "against_published_results" not in found


def test_a_direction_is_given_by_value_and_not_for_a_score_that_is_zero_to_the_solve():
    """Two machines give 1e-17 and -1e-17 for a dataset without water use. It has moved by
    the rule of 1 %, and which way is noise; the three counts still add up to the moved."""
    import importlib.util
    from pathlib import Path

    import numpy as np

    script = Path(__file__).parents[1] / "scripts" / "compare_located_factors.py"
    spec = importlib.util.spec_from_file_location("compare_located_factors", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    x = np.array([1.0, 2.0, -3.0, 2.3e-17, -2.3e-17, 5.0])
    y = np.array([0.5, 4.0, -6.0, -2.3e-17, 1.1e-17, 5.0])
    moved = module.relative(x, y) > 0.01
    assert moved.tolist() == [True, True, True, True, True, False]
    found = module.directions(x, y, moved)
    # -3 to -6 is lower by value, although the amount is larger
    assert (found["lower"], found["higher"], found["near_zero_no_direction"]) == (2, 1, 2)
    assert found["lower"] + found["higher"] + found["near_zero_no_direction"] == moved.sum()
    # the median of the larger scores (2.3e-17 twice, 1, 4, 5, 6) is 2.5
    assert found["floor"] == pytest.approx(module.NEAR_ZERO * 2.5)
    assert module.directions(np.zeros(2), np.zeros(2), np.zeros(2, bool))["floor"] == 0.0


def add_water_and_land_use(data_root):
    """Two more made-up methods, under the ids of EF 3.1's water use and land use. Each has a
    factor without a location and a factor of DE for E1, the flow B1 is linked to."""
    import pandas as pd

    folder = data_root / "sentier-methods/data/01-ef-3.1"
    methods = pd.read_parquet(folder / "methods.parquet")
    added = methods.iloc[[0, 0]].copy()
    added["method_id"] = [WATER_USE, LAND_USE]
    added["impact_category"] = ["Water use", "Land use"]
    pd.concat([methods, added], ignore_index=True).to_parquet(
        folder / "methods.parquet", index=False
    )
    cfs = pd.read_parquet(folder / "characterization-factors.parquet")
    row = cfs[(cfs["method_id"] == CLIMATE) & cfs["location"].isna()].iloc[[0]]
    rows = []
    for method_id, category, without, of_de in (
        (WATER_USE, "Water use", 40.0, 1.5),
        (LAND_USE, "Land use", 7.0, 3.0),
    ):
        for location, value in ((None, without), ("DE", of_de)):
            one = row.copy()
            one["method_id"], one["impact_category"] = method_id, category
            one["factor_value"], one["location"] = value, location
            rows.append(one)
    pd.concat([cfs, *rows], ignore_index=True).to_parquet(
        folder / "characterization-factors.parquet", index=False
    )


def factors_of(result, code=E1_DE) -> dict:
    """Per method id, the factor of the flow node `code`, where the method has one."""
    key = (BIOSPHERE_DB, code)
    return {m.method_id: dict(m.cfs)[key] for m in result.methods if key in dict(m.cfs)}


def test_only_water_uses_factors_of_countries_are_taken_by_default():
    countries = {
        WATER_USE: {("w", "CH"): 1.5},
        LAND_USE: {("w", "CH"): 3.0},
        CLIMATE: {("c", "CH"): 2.0},
    }
    assert {key: dict(found) for key, found in of_methods(countries).items()} == {
        WATER_USE: {("w", "CH"): 1.5}
    }
    assert of_methods(countries, everywhere=True) is countries


def test_by_default_a_flow_that_names_a_country_takes_its_factor_in_water_use_only(
    data_root, tmp_path
):
    """B1 names DE, and water use, land use and climate change each have a factor of DE for
    its flow. By default the flow takes it in water use, and the factor without a location
    in land use and climate change."""
    name_the_country(data_root)
    add_water_and_land_use(data_root)
    result = bafu_brightway.assemble(data_root)
    assert result.links[B1].target_code == E1_DE
    assert factors_of(result) == {WATER_USE: 1.5, LAND_USE: 7.0, CLIMATE: 1.0}
    assert (result.coverage.flows_located, result.coverage.located_everywhere) == (1, False)
    assert (
        "  1 of the linked flows name a country and take that country's factor in water use, "
        "and the factor without a location in every other method"
    ) in bafu_brightway.render(result.coverage)
    bafu_brightway.import_files(tmp_path / "out", data_root=data_root)
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert (manifest["include_located"], manifest["located_everywhere"]) == (True, False)


def test_the_switch_gives_the_countrys_factor_in_every_method_that_has_one(
    data_root, tmp_path, capsys
):
    name_the_country(data_root)
    add_water_and_land_use(data_root)
    result = bafu_brightway.assemble(data_root, located_everywhere=True)
    assert result.links[B1].target_code == E1_DE
    assert factors_of(result) == {WATER_USE: 1.5, LAND_USE: 3.0, CLIMATE: 2.0}
    assert result.coverage.located_everywhere is True
    out = tmp_path / "out"
    command = ["files", "--out", str(out), "--data-root", str(data_root)]
    assert cli.main([*command, "--located-in-every-method"]) == 0
    assert "take that country's factor where a method has one" in capsys.readouterr().out
    manifest = json.loads((out / "manifest.json").read_text())
    assert (manifest["include_located"], manifest["located_everywhere"]) == (True, True)


def test_skip_located_gives_no_factor_of_a_country(data_root, tmp_path, capsys):
    name_the_country(data_root)
    add_water_and_land_use(data_root)
    result = bafu_brightway.assemble(data_root, include_located=False)
    assert result.links[B1].target_code == E1
    assert not any("@" in code for _, code in result.biosphere)
    assert factors_of(result, E1) == {WATER_USE: 40.0, LAND_USE: 7.0, CLIMATE: 1.0}
    # the switch for every method changes nothing where the factors of countries are off
    same = bafu_brightway.assemble(data_root, include_located=False, located_everywhere=True)
    assert same.links[B1].target_code == E1 and same.coverage.located_everywhere is False
    out = tmp_path / "out"
    command = ["files", "--out", str(out), "--data-root", str(data_root)]
    assert cli.main([*command, "--skip-located"]) == 0
    assert "name a country" not in capsys.readouterr().out
    manifest = json.loads((out / "manifest.json").read_text())
    assert (manifest["include_located"], manifest["located_everywhere"]) == (False, False)
    # and the two options exclude each other
    with pytest.raises(SystemExit):
        cli.main([*command, "--skip-located", "--located-in-every-method"])


def test_every_exchange_keeps_the_direction_the_inventory_states(data_root):
    """The installer leaves the direction out, and the files for openLCA and ILCD need it."""
    from sentier_brightway.inventory import load_inventory

    table = load_inventory(data_root).exchanges
    stated = {}
    for process, name, side in zip(
        table["process_id"], table["flow_name"], table["direction"], strict=True
    ):
        stated.setdefault(process, []).append((name, side))
    built = bafu_brightway.assemble(data_root)
    kept = {
        process: [(e["name"], e["source_direction"]) for e in node["exchanges"]]
        for (_, process), node in built.inventory.items()
        if node["exchanges"]
    }
    assert kept == stated
    assert {side for rows in kept.values() for _, side in rows} == {"input", "output"}


def test_a_direction_never_lands_on_another_exchange(data_root):
    from sentier_brightway.inventory import load_inventory

    inventory = load_inventory(data_root)
    nodes = bafu_brightway.assemble(data_root).inventory
    node = next(n for n in nodes.values() if len(n["exchanges"]) > 1)
    node["exchanges"] = node["exchanges"][1:]
    with pytest.raises(ValueError, match="not those of the inventory"):
        bafu_brightway._keep_directions(inventory, nodes)
