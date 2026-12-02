"""Factors of one country, for the flows that name the country.

BAFU has elementary flows that name a country in their name: ``Water, CH``, or
``Occupation, traffic area, rail network, CH``. The mapping of sentier-mappings links such a
flow to its EF 3.1 flow and states the country beside it (``target.location``).
sentier-methods holds, beside each method's factors without a location, factors of single
countries: for water use mostly, and for land use.

``locate`` brings the two statements together. A linked flow that names a country for which
at least one method has that country's factor gets a target of its own: the EF 3.1 flow in
that country. In every method that has the country's factor the target takes it; in every
other method it takes the flow's factor without a location, so nothing is lost by the
country being named.

Which methods' factors of countries are handed to ``locate`` is the build's choice
(``of_methods``). By default only water use's (``BY_DEFAULT``). For two flows of rail land
that name Switzerland, land use has a factor of the country, and BAFU's published results
follow the factor without a location; that reading is to be settled with BAFU first
(docs/brightway-build.md, "Which methods take a country's factor").

A flow that names no country keeps the factor without a location, whatever the location of
the dataset it is in. BAFU's exchanges carry no location of their own, and BAFU's published
results agree with that reading where it can be seen (acidification, terrestrial
eutrophication).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from sentier_brightway.bridge import BridgeEntry
from sentier_brightway.methods import MethodSpec

#: method id -> {(EF flow code, location): factor}: the factors of single countries
#: (``countries.load_factors_of_countries``). The installer's own reader of the methods
#: leaves them out, so they are read and handed in beside the methods.
Countries = Mapping[str, Mapping[tuple[str, str], float]]

SEPARATOR = "@"

#: the EF 3.1 water use method
WATER_USE = "ef-3.1:water-use"
#: method id -> its name in a report: the methods whose factors of single countries a build
#: uses unless it is told to use every method's (``located_everywhere``)
BY_DEFAULT: Mapping[str, str] = MappingProxyType({WATER_USE: "water use"})


def of_methods(countries: Countries, everywhere: bool = False) -> Countries:
    """The factors of single countries a build uses: those of the methods of `BY_DEFAULT`,
    or with `everywhere` those of every method that has any."""
    if everywhere:
        return countries
    return MappingProxyType(
        {method_id: found for method_id, found in countries.items() if method_id in BY_DEFAULT}
    )


def located_code(code: str, location: str) -> str:
    """The code of the node for the flow ``code`` in ``location``."""
    return f"{code}{SEPARATOR}{location}"


@dataclass(frozen=True)
class Located:
    #: source flow code -> its link; the target is the located one where the flow names a
    #: country that has a factor of its own
    bridge: Mapping[str, BridgeEntry]
    #: the methods, with the factors of the located targets added
    methods: tuple[MethodSpec, ...]
    #: located target code -> (the flow's own code, the location)
    nodes: Mapping[str, tuple[str, str]]
    #: source flows that take a country's factor
    flows: int
    #: source flows that name a country for which no method has a factor of that country
    flows_without: int
    #: method id -> how many located targets have that method's own factor of the country
    per_method: Mapping[str, int]


def locate(
    bridge: Mapping[str, BridgeEntry], methods: tuple[MethodSpec, ...], countries: Countries
) -> Located:
    """Give each linked flow that names a country the target and the factors of that country.

    A second pass changes nothing and reports the same: a link that already ends on the
    target of a country is left as it is, its target is among `nodes` again, and
    `per_method` counts it in the methods that have the country's factor."""
    named = {
        (entry.target_code, entry.target_location)
        for entry in bridge.values()
        if entry.target_location and SEPARATOR not in entry.target_code
    }
    with_factor = sorted(
        pair for pair in named if any(pair in countries.get(spec.method_id, {}) for spec in methods)
    )
    nodes = {located_code(code, location): (code, location) for code, location in with_factor}
    # what an earlier pass located: the code says which flow, the link which country
    done = {
        entry.target_code: (entry.target_code.rsplit(SEPARATOR, 1)[0], entry.target_location)
        for entry in bridge.values()
        if entry.target_location and SEPARATOR in entry.target_code
    }
    nodes |= done

    links: dict[str, BridgeEntry] = {}
    flows = flows_without = 0
    for source, entry in bridge.items():
        pair = (entry.target_code, entry.target_location)
        if pair in named and located_code(*pair) in nodes:
            links[source] = replace(entry, target_code=located_code(*pair))
            flows += 1
        else:
            links[source] = entry
            flows += entry.target_code in done
            flows_without += pair in named
    if not nodes:
        return Located(
            bridge, methods, MappingProxyType({}), 0, flows_without, MappingProxyType({})
        )

    specs, per_method = [], {}
    for spec in methods:
        table = dict(spec.cfs)
        of_countries = countries.get(spec.method_id, {})
        added, own = [], 0
        for key, (code, location) in nodes.items():
            if key in table:
                # an earlier pass gave the target its factor: it is counted again, so that
                # a second pass reports the same methods as the first
                own += (code, location) in of_countries
                continue
            if (code, location) in of_countries:
                added.append((key, of_countries[(code, location)]))
                own += 1
            elif code in table:
                # the method knows the flow and has no factor of this country
                added.append((key, table[code]))
        if own:
            per_method[spec.method_id] = own
        specs.append(replace(spec, cfs=(*spec.cfs, *added)) if added else spec)
    return Located(
        bridge=MappingProxyType(links),
        methods=tuple(specs),
        nodes=MappingProxyType(nodes),
        flows=flows,
        flows_without=flows_without,
        per_method=MappingProxyType(per_method),
    )
