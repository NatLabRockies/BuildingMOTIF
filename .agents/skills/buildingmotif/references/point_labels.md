# Point labels and class mapping

## Contents

- [Workflow](#workflow)
- [Source coordinates](#source-coordinates)
- [Starter Brick mappings](#starter-brick-mapping-patterns)
- [BuildingMOTIF label parser](#buildingmotif-label-parser)
- [Synthesize graph triples](#synthesizing-graph-triples-from-token-records)
- [Non-BMS inputs](#non-bms-inputs)
- [Reporting](#reporting)

## Workflow

For compact labels like `VAV-1/SAT` a parser can expose repeated tokens.
For tables, use the equipment, object name, description, I/O type and units
columns directly. For schedules, keep the sheet or page with the extracted
record. Choose the target vocabulary from the project requirements. A SCADA
export can describe WaTr properties just as readily as Brick points.
For WaTr, use [the WaTr patterns](watr_vocabulary.md) and
[223 properties and sensors](223p_vocabulary.md). The Brick mappings below
apply to Brick projects. Put the [selected release](ontology_imports.md)
in the output model's `owl:imports`. Verify the actual types in the draft
against the requested vocabulary before reporting completion.

A mapping table can capture each site's supported expansions and exceptions.
Group unknown tokens and parsing failures by frequency. Keep the original
label and scope locally repeated identifiers to their actual equipment or site.
When a recurring pattern is uncertain, a representative graph can expose
modeling errors cheaply. Cross-record constraints need the combined model.

## Source coordinates

```python
from buildingmotif.ingresses import CSVIngress

table = CSVIngress("points.csv", source_id="point-export")
for record in table.iter_records():
    print(record.fields, record.refs.get("Units"))
```

In row layout the first row gives field names. For transposed inputs use
`layout="columns"` so the first column gives field names. Coordinates start
at zero including headers and blank records. Quoted newlines stay in one
record. Explicit empty cells have references, omitted trailing fields do
not. Preserve references through parsing for [citations](evidence.md).

## Starter Brick mapping patterns

Treat these as examples, not universal truth. Confirm with units, I/O type, and nearby
columns before applying them.

| Source token examples | Likely Brick class pattern |
|---|---|
| `ZN-T`, `ZNT`, `Zone Air Temp`, `RoomTmp`, `SPACE_TMP` | `brick:Zone_Air_Temperature_Sensor` or `brick:Room_Temperature_Sensor` |
| `SAT`, `SA-T`, `SaTmp` | `brick:Supply_Air_Temperature_Sensor` |
| `RAT`, `RA-T` | `brick:Return_Air_Temperature_Sensor` |
| `DAT`, `DA-T` | `brick:Discharge_Air_Temperature_Sensor` |
| `HSP`, `HTG STPT`, `Heating Spt` | heating temperature setpoint class |
| `CSP`, `CLG STPT`, `Cooling Spt` | cooling temperature setpoint class |
| `STPT`, `SP`, `Spt` | a `Setpoint`; make it temperature/pressure/etc. from context |
| `COMD`, `CMD`, `Command` | a `Command`; compose with the controlled quantity/equipment |
| `STS`, `Status`, `Run Status` | often `brick:Run_Status`, not necessarily a `Sensor` |
| `DMPR COMD`, `Damper Cmd` | damper position or open/close command, depending on units/type |
| `VLV COMD`, `VlvOut`, `VlvPos` | valve command or position sensor; distinguish AO/BO from AI |
| `OAFMS`, `Flow`, `Air Flow` | air flow sensor/setpoint; use location/system words |

Use a conservative fallback for unknown suffixes: leave them unmapped and report the
distinct tokens. Do not silently map `CCO`, `HRWS`, or site-specific tags from intuition.

## BuildingMOTIF label parser

Use `buildingmotif.label_parsing` when labels follow a repeated naming convention. The
parser combinators turn strings into typed `TokenResult`s; `NamingConventionIngress` turns
successful parses into `Record(rtype="token", fields={"label": ..., "tokens": [...]})`
records that a graph-building step can consume.

The example below illustrates one site's grammar. The class constants are
parser outputs to check against the project's release before asserting them.

```python
from buildingmotif.ingresses import CSVIngress, NamingConventionIngress
from buildingmotif.label_parsing.combinators import (
    COMMON_EQUIP_ABBREVIATIONS_BRICK,
    abbreviations,
    constant,
    maybe,
    regex,
    sequence,
    string,
)
from buildingmotif.label_parsing.parser import parse
from buildingmotif.label_parsing.tokens import Constant, Delimiter, Identifier
from buildingmotif.namespaces import BRICK

equip_abbreviations = abbreviations(COMMON_EQUIP_ABBREVIATIONS_BRICK)
point_abbreviations = abbreviations({
    "RoomTmp": BRICK.Room_Temperature_Sensor,
    "Room_RH": BRICK.Relative_Humidity_Sensor,
    "SaTmp": BRICK.Supply_Air_Temperature_Sensor,
    "OccCmd": BRICK.Occupancy_Command,
    "EffOcc": BRICK.Occupancy_Status,
    "ChwVlvPos": BRICK.Position_Sensor,
    "HwVlvPos": BRICK.Position_Sensor,
    "UnoccHtgSpt": BRICK.Unoccupied_Air_Temperature_Heating_Setpoint,
    "OccClgSpt": BRICK.Occupied_Air_Temperature_Cooling_Setpoint,
})

def custom_parser(target):
    return sequence(
        string(":", Delimiter),
        constant(Constant(BRICK.Building)),
        regex(r"[^_]+", Identifier),
        string("_", Delimiter),
        constant(Constant(BRICK.Air_Handling_Unit)),
        regex(r"[0-9a-zA-Z]+", Identifier),
        string(":", Delimiter),
        equip_abbreviations,
        regex(r"[0-9a-zA-Z]+", Identifier),
        string("_", Delimiter),
        maybe(sequence(regex(r"[A-Z]+[0-9]+", Identifier), string("_", Delimiter))),
        point_abbreviations,
    )(target)

source = CSVIngress(data="""label
:BuildingName_02:FCU503_ChwVlvPos
:BuildingName_02:FCU510_EffOcc
""")
ing = NamingConventionIngress(source, custom_parser)
for rec in ing.records:
    print(rec.fields)
ing.dump_failed_labels()

print(parse(custom_parser, ":BuildingName_02:FCU563_BO4_HighSpdFanOut").errors)
```

Use `dump_failed_labels()` early. It groups failures by the unparsed tail, which is exactly
what you need to extend the suffix map.

`results_to_tokens` pairs each `Constant` class token with the next `Identifier`. A final
point class token with no following identifier gets the full source label as its
identifier. This is why notebook output looks like:

```python
{
    "label": ":BuildingName_02:FCU503_ChwVlvPos",
    "tokens": [
        {"identifier": "BuildingName", "type": "https://brickschema.org/schema/Brick#Building"},
        {"identifier": "02", "type": "https://brickschema.org/schema/Brick#Air_Handling_Unit"},
        {"identifier": "503", "type": "https://brickschema.org/schema/Brick#Fan_Coil_Unit"},
        {"identifier": ":BuildingName_02:FCU503_ChwVlvPos", "type": "https://brickschema.org/schema/Brick#Position_Sensor"},
    ],
}
```

That token format is convenient but lossy: it does not preserve relationship semantics by
itself. Your graph builder must decide which token is the building, which is upstream
equipment, which is the owning equipment, and which is the point.

## Synthesizing graph triples from token records

There is no single universal semantic graph synthesis API because the right graph depends
on the source convention. A point-list build usually needs a small graph builder that:

- creates or reuses the equipment node;
- creates the point node from the real source label or point ID;
- asserts the verified Brick point class;
- links equipment to point with `brick:hasPoint`;
- adds `rdfs:label` and source-reference triples when available.

For bulk point-list builds, direct triples for point leaves are normal. Templates are still
valuable for equipment types and repeated equipment structure, but a CSV row that only says
"VAV-101_ZN-T is a zone temperature point on VAV-101" does not need a custom template just
to assert the point type and `hasPoint` edge.

```python
from rdflib import Graph, Literal, Namespace
from buildingmotif.namespaces import BRICK, RDF, RDFS

BLDG = Namespace("urn:bldg/")

from urllib.parse import quote

def node_id(raw: str) -> str:
    return quote(raw, safe="")

def add_point(g: Graph, equip_id: str, point_label: str, point_class):
    equip = BLDG["equipment/" + node_id(equip_id)]
    point = BLDG["point/" + node_id(equip_id) + "/" + node_id(point_label)]
    g.add((point, RDF.type, point_class))
    g.add((point, RDFS.label, Literal(point_label)))
    g.add((equip, BRICK.hasPoint, point))
    return point
```

Here `equip_id` is unique within the building and labels are unique per
equipment. Include a site, controller or object identifier when needed.
Add a specific equipment type when the source supports it.

### Custom `GraphIngressHandler` for token records

When using `NamingConventionIngress`, attach a graph ingress that consumes its token
records. This mirrors BuildingMOTIF's ingress architecture and keeps parsing separate from
graph semantics:

```python
from rdflib import Graph, Literal, Namespace, URIRef
from buildingmotif.ingresses.base import GraphIngressHandler
from buildingmotif.namespaces import BRICK, RDF, RDFS

class TokenRecordToBrick(GraphIngressHandler):
    def __init__(self, upstream):
        self.upstream = upstream

    def graph(self, ns: Namespace) -> Graph:
        g = Graph()
        for rec in self.upstream.records:
            tokens = rec.fields["tokens"]

            # Convention-specific: for :Building_02:FCU503_Point, the last
            # equipment token owns the final point token.
            point_token = tokens[-1]
            equip_token = tokens[-2]

            owner = node_id(equip_token["identifier"])
            equip = ns["equipment/" + owner]
            point = ns["point/" + owner + "/" + node_id(point_token["identifier"])]
            equip_class = URIRef(equip_token["type"])
            point_class = URIRef(point_token["type"])

            g.add((equip, RDF.type, equip_class))
            g.add((point, RDF.type, point_class))
            g.add((point, RDFS.label, Literal(point_token["identifier"])))
            g.add((equip, BRICK.hasPoint, point))
        return g
```

This example intentionally leaves the convention-specific choice visible. In another
naming convention, the owner may be the first equipment token, a chain of equipment may
need `brick:feeds` or `brick:hasPart`, or the building/AHU token may represent location or
system membership rather than point ownership.

### Template ingress for structured records

If the parsed or tabular records line up with template parameters, use
`TemplateIngress`/`TemplateIngressWithChooser` instead of writing graph triples:

```python
from buildingmotif.ingresses import TemplateIngress

# record_ingress.records must produce fields that map to template parameters,
# or provide a mapper.
ingress = TemplateIngress(template, mapper=None, upstream=record_ingress)
graph = ingress.graph(BLDG)
```

This is best for equipment or assemblies with a reusable template body. For heterogeneous
rows, `TemplateIngressWithChooser` can choose a template from `rec.rtype` or parsed class
tokens. If all the row says is "this point belongs to this equipment and has this type",
direct point triples are clearer.

## Non-BMS inputs

Use structured fields directly when they already supply equipment ID,
point description, units and I/O type. Preserve the original values when
normalizing whitespace or abbreviations. Verify mappings against the chosen
vocabulary and retain any unresolved rows for reporting.

For table-like sources, normalize rows into the same internal fields you would have gotten
from a parser:

```python
def classify_row(row):
    token = row["point_type"].strip()
    point_class = SOURCE_TO_BRICK[token]  # values verified via brick_vocabulary.md
    return {
        "equipment": row["equipment"],
        "equipment_class": EQUIP_TO_BRICK.get(row.get("equip_type"), BRICK.Equipment),
        "point_label": row["point_id"] or row["object_name"],
        "point_class": point_class,
        "units": row.get("units"),
        "io_type": row.get("io_type"),
    }
```

Then feed those records to the same `add_point` helper or graph ingress. This keeps the
workflow uniform without pretending every source is a BMS label.

## Reporting

Report mapping decisions in building terms:

- "Mapped `RoomTmp` to `brick:Room_Temperature_Sensor` for 73 FCU rows."
- "Left `HighSpdFanOut` unresolved; it appears in 11 labels and needs command/status
  disambiguation."
- "Verified `brick:Run_Status` exists; `brick:Run_Status_Sensor` does not."

When the distinction affects the requested graph, flag an unresolved sensor versus
setpoint, command versus status, or physical versus software point.
