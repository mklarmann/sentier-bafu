"""What got linked, what did not, and the citation the user must carry.

The counts of the installer (``sentier_brightway.report.Coverage``), and beside them what
this package adds: the flows that name a country and in which methods they take its factor,
and how the flows were linked."""

from __future__ import annotations

from dataclasses import dataclass

from sentier_brightway.constants import (
    BIOSPHERE_DB,
    DEFAULT_SOURCE,
    citation,
    inventory_db,
    residual_db,
)

from .located import BY_DEFAULT


@dataclass(frozen=True)
class Coverage:
    flows_used: int  # distinct BAFU flow codes appearing in biosphere exchanges
    flows_mapped: int  # of those, relinked to an EF flow
    exchange_rows: int  # biosphere exchange rows
    exchange_rows_mapped: int
    residual_by_compartment: tuple[tuple[str, int], ...]  # (compartment, unmapped flow count)
    processes: int
    methods: int
    # subset of flows_mapped: linked, but the EF target has no factor (impact zero)
    flows_nomenclature: int = 0
    # EF flows targeted by bridge entries that disagree on the target unit (first wins)
    unit_conflicts: int = 0
    # inventory source the install was built from, and the database names derived from it
    source: str = DEFAULT_SOURCE
    inventory_db: str = inventory_db(DEFAULT_SOURCE)
    residual_db: str = residual_db(DEFAULT_SOURCE)
    # subset of flows_mapped: flows that name a country and are linked to the flow of that
    # country, with the country's factor in water use (``located.BY_DEFAULT``), or, with
    # ``located_everywhere``, in every method that has one
    flows_located: int = 0
    # per method, how many flows of a country take that country's own factor in it, sorted by
    # method id: the methods in which naming a country can move a score, and no other
    located_by_method: tuple[tuple[str, int], ...] = ()
    # linked flows that name a country for which none of those methods has a factor of that
    # country: they keep the factor without a location
    flows_named_without: int = 0
    # the countries' factors were taken in every method that has one, not only in water use
    located_everywhere: bool = False
    # how the elementary flows were linked: through the mapping folder of sentier-mappings,
    # or through Brightway Flows (then ``link_lines`` is that linking's own report)
    linking: str = "sentier-mappings"
    link_lines: tuple[str, ...] = ()

    @property
    def flow_share(self) -> float:
        return self.flows_mapped / self.flows_used if self.flows_used else 0.0

    @property
    def exchange_share(self) -> float:
        return self.exchange_rows_mapped / self.exchange_rows if self.exchange_rows else 0.0


def render(cov: Coverage) -> str:
    residual_lines = [f"  {comp}: {n}" for comp, n in cov.residual_by_compartment] or ["  none"]
    if cov.located_everywhere:
        where, which = "where a method has one", "no method has a"
    else:
        named = " and ".join(BY_DEFAULT.values())
        where = f"in {named}, and the factor without a location in every other method"
        which = f"{named} has no"
    located_lines = []
    if cov.flows_located:
        located_lines = [
            f"  {cov.flows_located} of the linked flows name a country and take that country's "
            f"factor {where}"
        ]
        if cov.located_by_method:
            located_lines.append(
                "  a country's own factor in: "
                + ", ".join(f"{method} ({n})" for method, n in cov.located_by_method)
            )
    if cov.flows_named_without:
        located_lines.append(
            f"  {cov.flows_named_without} of the linked flows name a country for which {which} "
            "factor of that country; they keep the factor without a location"
        )
    conflict_lines = []
    if cov.unit_conflicts:
        conflict_lines = [
            f"  {cov.unit_conflicts} EF flows targeted with conflicting units "
            "(check sentier-mappings)"
        ]
    if cov.link_lines:
        return "\n".join(
            [
                f"Installed {cov.inventory_db}: {cov.processes} processes",
                f"Installed {BIOSPHERE_DB} and {cov.methods} EF 3.1 methods",
                *cov.link_lines,
                *located_lines,
                f"  {cov.exchange_rows_mapped}/{cov.exchange_rows} biosphere exchanges linked "
                f"({cov.exchange_share:.1%})",
                f"Unlinked flows kept in {cov.residual_db}:",
                *residual_lines,
                "",
                citation(cov.source),
            ]
        )
    lines = [
        f"Installed {cov.inventory_db}: {cov.processes} processes",
        f"Installed {BIOSPHERE_DB} and {cov.methods} EF 3.1 methods",
        f"Linked {cov.flows_mapped}/{cov.flows_used} {cov.source} flows to EF 3.1 "
        f"({cov.flow_share:.1%}); {cov.exchange_rows_mapped}/{cov.exchange_rows} biosphere "
        f"exchanges ({cov.exchange_share:.1%})",
        f"  {cov.flows_nomenclature} of the linked flows point at EF flows with no factor "
        "(nomenclature only, impact zero)",
        *located_lines,
        *conflict_lines,
        f"Unlinked flows kept in {cov.residual_db} (no EF 3.1 counterpart in the bridge):",
        *residual_lines,
        "",
        citation(cov.source),
    ]
    return "\n".join(lines)
