# WaTr (`watr:`) vocabulary and water-treatment modeling patterns

WaTr extends ASHRAE 223 with water-treatment equipment, mechanisms, objectives,
operating roles, media, constituents, and data-quality metadata. Read
`223p_vocabulary.md` alongside this reference for topology and property patterns.

## Contents

- [Release baseline and sources](#release-baseline-and-sources)
- [Namespaces, imports, and loading](#namespaces-imports-and-loading)
- [Build from SCADA or point tags](#build-from-scada-or-point-tags)
- [Equipment, process, objective, and role](#equipment-process-objective-and-role)
- [Topology and equipment constraints](#topology-and-equipment-constraints)
- [Regions and treatment systems](#regions-and-treatment-systems)
- [Media and composition](#media-and-composition)
- [Sensors and data quality](#sensors-and-data-quality)
- [Discover terms and migrate models](#discover-terms-and-migrate-models)
- [Validation and reporting](#validation-and-reporting)

## Release baseline and sources

Verified **2026-11-11** against the published `watr.ttl` and `watr-0.3.rc2.ttl`
(both `owl:versionInfo "0.3.rc2"`) and upstream main at
`9501c573e5a2749463f3c236ad373fe85110fbc9`. The latest tagged release is
**v0.3.0.rc2**, a prerelease published November 2; v0.2.0 is the latest stable tag.
Do not confuse the Git tag `v0.3.0.rc2` with the document version `0.3.rc2`.

Authoritative resources:

- Landing page and downloads: <https://watermetadata.org/>
- Moving compiled ontology: <https://watermetadata.org/watr.ttl>
- Pinned baseline: <https://watermetadata.org/watr-0.3.rc2.ttl>
- Documentation: <https://watermetadata.org/docs/>
- Source and examples: <https://github.com/DataDrivenCPS/water-ontology>
- Release notes: <https://github.com/DataDrivenCPS/water-ontology/releases/tag/v0.3.0.rc2>
  and <https://github.com/DataDrivenCPS/water-ontology/releases/tag/v0.3.0.rc1>

Merged changes relevant to existing models are the
[HTTPS namespace migration (#45)](https://github.com/DataDrivenCPS/water-ontology/pull/45),
[aqueous mixtures (#46)](https://github.com/DataDrivenCPS/water-ontology/pull/46),
[mechanism/objective/role separation (#39)](https://github.com/DataDrivenCPS/water-ontology/pull/39),
[223 inheritance and sludge corrections (#49)](https://github.com/DataDrivenCPS/water-ontology/pull/49),
[223 refresh and HeatExchanger (#50)](https://github.com/DataDrivenCPS/water-ontology/pull/50),
and [filter changes (#55)](https://github.com/DataDrivenCPS/water-ontology/pull/55)
including [reflection follow-ups (#56)](https://github.com/DataDrivenCPS/water-ontology/pull/56).
Earlier PR descriptions can describe intermediate designs; the selected compiled
artifact and current shapes take precedence.

As of this review, [#52](https://github.com/DataDrivenCPS/water-ontology/pull/52)
(overridable `sh:defaultValue` inference) and
[#58](https://github.com/DataDrivenCPS/water-ontology/pull/58) (QUDT 3.4.0 and
vendored 223 refresh) are **open proposals**, not released behavior. The baseline
already has `ClassDefaultsRule`, but it reads qualified class requirements, not
the proposed overridable defaults. Recheck release/merge status before upgrading.

For reproducibility, record the downloaded file, checksum, ontology IRI,
`owl:versionIRI`, `owl:versionInfo`, and resolved import versions in the durable
build script. A filename alone does not pin the moving download.

## Namespaces, imports, and loading

Use the permanent, unversioned **term namespace**:

```turtle
@prefix watr: <https://watermetadata.org/ontology/watr#> .
@prefix s223: <http://data.ashrae.org/standard223#> .
@prefix qudt: <http://qudt.org/schema/qudt/> .
@prefix quantitykind: <http://qudt.org/vocab/quantitykind/> .
@prefix unit: <http://qudt.org/vocab/unit/> .
```

The latest document's ontology IRI is `https://watermetadata.org/ontology/watr`;
the baseline versioned document uses
`https://watermetadata.org/ontology/0.3.rc2/watr`. **Both define the same unversioned
term IRIs.** Never insert a release version into `watr:Pump` or another term IRI.
The former `urn:nawi-water-ontology#` namespace and `water.ttl` download are legacy.

The baseline imports ASHRAE 223 `1.0/model/all`, QUDT **3.3.0** quantity kinds and
units, and SHACL. These external ontologies are not bundled into `watr.ttl`.
Query the resolved import closure before concluding that an external term is missing.

WaTr is not a BuildingMOTIF builtin. Download the selected compiled document and
223P from <https://open223.info/223p.ttl>. Load 223P before WaTr when its class
templates are needed, and WaTr before any dependent template library:

```python
from rdflib import Namespace
from buildingmotif import BuildingMOTIF
from buildingmotif.dataclasses import Library

WATR = Namespace("https://watermetadata.org/ontology/watr#")

# Keep subsequent construction/validation inside this context.
with BuildingMOTIF("sqlite:///water-model.db") as bm:
    s223 = Library.from_ontology("path/to/223p.ttl", run_shacl_inference=False, store=bm)
    watr = Library.from_ontology("path/to/watr-0.3.rc2.ttl", run_shacl_inference=False, store=bm)
    watr_graph = watr.get_shape_collection().graph
    # Resolve using the IRI declared by the selected document, not its download URL.
    closure, imported_names = bm.ontology_environment.closure_copy(
        "https://watermetadata.org/ontology/0.3.rc2/watr"
    )
```

`run_shacl_inference=False` here controls **library loading/template decompilation**.
It does not disable model compilation inference. Reuse loaded libraries and the
closure; do not restart Python for each term probe. For offline import resolution,
read `ontology_imports.md` and cache the actual import closure first.

The source repository's `libraries/templates/` and `libraries/nrel-223p-templates/`
are separate, repository-only BuildingMOTIF libraries, not part of the ontology
download. When using extensionless ontology URLs, specify Turtle explicitly in
RDFLib (`Graph().parse(url, format="turtle")`).

## Build from SCADA or point tags

For compact tags such as `UF-Feed_Pressure_psi`:

1. Inventory distinct equipment IDs, measurement/state/command suffixes and units.
2. Identify what the source proves. Tags seldom prove process order, inter-unit
   piping, treatment intent, or ambiguous abbreviations. Resolve material gaps
   with the user instead of deriving plant facts from vocabulary defaults.
3. Verify only terms needed by the mapping table, preserving their full IRIs.
4. Build and validate a representative equipment pattern, including numeric and
   enumerated properties and observable/actuatable behavior where present.
5. Expand the same mapping across the input; report unresolved tags and coverage.

Use direct triples for heterogeneous point leaves and templates for useful repeated
assemblies. Keep the source inventory, verified mappings, inference, validation,
and serialization in one durable build script.

## Equipment, process, objective, and role

These are separate facts; topology is a further concern supplied by 223:

| Question | Relation | Example |
|---|---|---|
| What is it? | `rdf:type` | `watr:Clarifier` |
| What mechanism does it perform? | `watr:hasProcess` | `watr:Process-Settling` |
| What is its intended treatment outcome? | `watr:hasTreatmentObjective` | `watr:TreatmentObjective-Clarification` |
| How is it commissioned in this plant? | `s223:hasRole` | `watr:Role-Primary` |

```turtle
:clarifier a watr:Clarifier ;
    watr:hasProcess watr:Process-Settling ;
    watr:hasTreatmentObjective watr:TreatmentObjective-Clarification ;
    s223:hasRole watr:Role-Primary .
```

This fragment shows function only; a complete clarifier also needs its ports.
Objectives express intent, not measured performance or regulatory compliance.
Both process and objective relations may occur only on equipment or `s223:System`.
An entity with an objective must also have a process after inference.

Controlled `Process-*` and `TreatmentObjective-*` terms can be relation values
directly. Local instances also work; give each exactly one `rdfs:label` and one
`rdfs:comment`. Do not mint a local process occurrence when a controlled term
already expresses the source's meaning.

### Inference and class obligations

`ClassDefaultsRule` supplies single-class qualified process/objective requirements
from an equipment class and its ancestors when no stated value meets them.
`ProcessObjectiveRule` adds objectives declared by a process or its ancestors via
`watr:achievesTreatmentObjective`. That relation belongs in process definitions;
plant equipment uses `watr:hasTreatmentObjective`.

- A `GravityThickener` gains settling and thickening intent through inference.
- A generic `Thickener` still needs an evidenced mechanism: its broad
  `UnitProcess` requirement cannot choose a process.
- A `MembraneBioreactor` needs the modeler to choose microfiltration or
  ultrafiltration; inference cannot choose an alternative.
- Roles, physical ports, piping, and plant-specific objectives are not supplied
  by these rules. Confirm them from evidence.

BuildingMOTIF compilation runs inference; inspect `model.compile(...).graph` when
queries need inferred statements. Parsing Turtle alone does not materialize them.
When inference is disabled in a direct SHACL call, class-required processes and
objectives must be explicit. A more specific process can meet both child and parent
requirements; additional processes such as cleaning are allowed.

Do not retain an obsolete equipment type when repurposing an asset: its class
requirements would infer the old function again.

### Mechanisms are not objectives

- UV equipment uses `Process-UVIrradiation` and, for disinfection equipment,
  `TreatmentObjective-Disinfection`; `Process-UVDisinfection` is deprecated.
- Clarifiers and gravity thickeners both use `Process-Settling`, with different
  objectives. Thickening is no longer a process term.
- RO implies broad constituent removal, not necessarily desalination. State
  desalination or a specific removal objective only when evidenced.
- Nitrification implies ammonia control, not nitrogen removal. Generic UV,
  ozonation, oxidation and thermal treatment do not by themselves imply disinfection
  or constituent removal.
- `Process-Filtration` and `Process-MembraneProcess` are separate branches of
  separation. MF, UF and RO are in both; membrane distillation and electrodialysis
  are membrane processes without a filtration parent. RO does not supply
  solid-liquid separation for activated-sludge coverage.

Roles describe commissioned use rather than instantaneous state. A swing zone may
carry both aerobic and anoxic roles; dissolved oxygen belongs on an observable
property. WaTr treatment-stage roles differ from similarly named 223 loop roles.

## Topology and equipment constraints

Use `s223:hasConnectionPoint`, concrete inlet/outlet/bidirectional connection-point
types, `s223:hasMedium`, connections such as `s223:Pipe`, and `s223:cnx`.
Do not instantiate abstract `s223:ConnectionPoint` or invent WaTr topology predicates.

| Class | Baseline obligations relevant to construction |
|---|---|
| `Tank` | At least one fluid port, including a single bidirectional storage port; drain/overflow ports must be fluid outlets |
| `Reactor` | Fluid inlet and non-drain fluid outlet; return/recirculation ports must be fluid outlets; a process |
| `SeparationTank` | At least two fluid outlets and a separation process |
| `Clarifier`, `GravityThickener` | Separate water and sludge outlets; settling and the class's respective objective |
| `SequencingBatchReactor` | Inherited reactor/separation ports plus a sludge outlet; bidirectional fill/draw does not replace the required inlet and outlet |
| `Filter` | Filtration process and liquid inlet/outlet (bidirectional permitted); compatible media excluding air and electrical ports |

Inspect the actual inherited shapes before specializing further. A storage tank
does not universally need both a separate inlet and outlet:

```turtle
:storage a watr:Tank ; s223:hasConnectionPoint :storage-port .
:storage-port a s223:BidirectionalConnectionPoint ;
    s223:hasMedium s223:Fluid-Water .
```

`watr:Pump` and `watr:Filter` sit beside their 223 counterparts to permit sludge
pumps and air-scoured/electrically powered filters that 223 constraints reject.
Do not automatically add `s223:Pump` or `s223:Filter`: reflection rules add these
types only when their 223 requirements are met. The released ontology also has
`s223:Pump rdfs:subClassOf watr:Pump` and
`s223:Filter rdfs:subClassOf watr:Filter`; a 223 filter therefore inherits WaTr's
filtration requirement when both ontologies are loaded. Report `sh:Info` workaround
markers separately from incompatibility violations. Water/oil filter ports remain
incompatible; excluding air does not relax every medium check.

For composite equipment, use `s223:contains` for hardware and `s223:mapsTo` from
internal ports to exposed container ports. `mapsTo` is one-to-one in both directions;
parallel child ports need a supported junction/manifold rather than many-to-one
mapping. Do not connect contained hardware directly to equipment outside its container.

## Regions and treatment systems

`watr:EquipmentRegion` represents a functional portion of equipment, even without a
partition. It needs exactly one direct equipment parent via inverse `s223:contains`,
a process, and at least one connection point. Containment must be acyclic and end
at equipment that is not a region. A region is not an `s223:PhysicalSpace`,
`DomainSpace`, or `Zone`. Locate sensors on the region or port they observe.

Use `s223:hasMember` for an `s223:System` and its members; use `s223:contains` for
equipment composition. State compound processes such as `Process-A2O` on the train
and constituent activities on the relevant performers. `watr:includesProcess`
describes process steps; it is not a subclass relation.

System coverage follows nested `hasMember*` and `contains*` paths, including regions
and component hardware. Missing steps produce warnings. Coverage does not infer
flow order, residence time, or recirculation from piping, and containment does not
copy a child's processes/objectives onto its parent. Equipment class defaults do
not supply a system's claimed process.

## Media and composition

Use the named, self-typed medium term directly as `s223:hasMedium`:

- `Water-Freshwater`, `Water-Seawater`, `Water-Brackish`, and `Water-Brine` are
  subclasses of `s223:Fluid-Water` with explicit constituent composition.
- `Fluid-Sludge` is an `s223:Mix-Fluid`, **not** an `s223:Fluid-Water`.
  `Sludge-MixedLiquor` specializes it. Preserve the sludge medium instead of
  substituting generic water to satisfy a pump shape.
- A flowing medium is distinct from the sand, carbon, resin, or membrane doing
  treatment; those materials are not the `hasMedium` of the pipe.

Shared constituents make aqueous media compatible under 223's mixture rules.
Sludge shares water's H2O constituent, but its port cannot satisfy a clarifier's
separate water-outlet requirement. Compatibility does not establish equal
composition, material balance, treatment efficiency, or equipment suitability.

Composition uses `s223:composedOf` properties with `s223:ofConstituent` and QUDT
quantity kind/unit. A reusable local medium must self-type, subclass the appropriate
medium, and state its constituents directly: composition triples are not inherited.

```turtle
:brine15 a watr:Class, sh:NodeShape, :brine15 ;
    rdfs:label "15 percent brine" ;
    rdfs:comment "Reusable brine designation with 15 percent salt by mass." ;
    rdfs:subClassOf watr:Water-Brine ;
    watr:hasCompleteComposition true ;
    s223:composedOf [
        a s223:QuantifiableProperty ; s223:ofConstituent watr:Salt-NaCl ;
        qudt:hasQuantityKind quantitykind:MassFraction ;
        qudt:hasUnit unit:PERCENT ; s223:hasValue 15
    ], [
        a s223:QuantifiableProperty ; s223:ofConstituent s223:Constituent-H2O ;
        qudt:hasQuantityKind quantitykind:MassFraction ;
        qudt:hasUnit unit:PERCENT ; s223:hasValue 85
    ] .
```

Partial composition is allowed. Percent fractions must lie in 0–100 with consistent
intervals; totals on a common basis cannot exceed 100. Only assert
`watr:hasCompleteComposition true` when the source supports completeness: its
fractions must permit a total of 100%. Complement inference needs a complete
composition, common percent basis, exactly one unquantified fraction, and eligible
exact other fractions; it cannot fill arbitrary missing concentrations or ranges.

For a measured concentration at one location, use a property with `s223:ofMedium`
and `s223:ofSubstance` instead of minting a reusable medium class.

## Sensors and data quality

Use `s223:observes` for the sensor's observable property and
`s223:hasObservationLocation` for its actual location. WaTr sensor types extend
verified 223 sensor classes; examples include `ConductivitySensor`, `OxygenMeter`,
`pHSensor`, and `TotalOrganicCompoundConcentrationSensor`.

```turtle
:toc-sensor a watr:TotalOrganicCompoundConcentrationSensor ;
    s223:observes :toc ; s223:hasObservationLocation :sample-port .
:toc a s223:QuantifiableObservableProperty ;
    s223:ofMedium s223:Fluid-Water ;
    s223:ofSubstance watr:Constituent-Organics ;
    qudt:hasQuantityKind quantitykind:MassConcentration ;
    qudt:hasUnit unit:MilliGM-PER-L .
```

Use QUDT's `qudt:hasQuantityKind` and `qudt:hasUnit`. Check the resolved version and
deprecations using `223p_vocabulary.md`. Preserve unit scale; `mW/cm²` cannot silently
become `mW/m²`. These starting mappings still require source-context and selected-closure
checks before scaling a mapper:

| Source suffix | Typical quantity kind | Typical QUDT unit |
|---|---|---|
| `mg/L` | `quantitykind:MassConcentration` | `unit:MilliGM-PER-L` |
| `GPM` | `quantitykind:VolumeFlowRate` | `unit:GAL_US-PER-MIN` |
| `mL/min` | `quantitykind:VolumeFlowRate` | `unit:MilliL-PER-MIN` |
| `psi` | `quantitykind:Pressure` | `unit:PSI` |
| `C` | `quantitykind:Temperature` | `unit:DEG_C` |
| `NTU` | `quantitykind:Turbidity` | `unit:NTU` |
| `%` | context-dependent, often `quantitykind:DimensionlessRatio` | `unit:PERCENT` |
| `ppm` / `ppb` | context-dependent concentration or ratio | `unit:PPM` / `unit:PPB` |
| `gal` | `quantitykind:Volume` | `unit:GAL_US` (confirm US gallon) |
| `s` / `min` / `hr` | `quantitykind:Time` | `unit:SEC` / `unit:MIN` / `unit:HR` |
| `V` / `A` | `quantitykind:Voltage` / `quantitykind:ElectricCurrent` | `unit:V` / `unit:A` |
| `count/mL` | `quantitykind:NumberDensity` | `unit:NUM-PER-MilliL` |

Measurement characterization relations (`hasAccuracy`, `hasPrecision`, `hasBias`,
`hasResponseTime`, `hasNumericResolution`, `hasNumericRange`, `hasVariableRange`,
`hasMeasurementRange`, `hasTemporalResolution`, `hasTemporalRange`,
`hasCalibrationCurve`, and `hasDropRate`) link a quantifiable property to another
`s223:QuantifiableProperty`, with value, kind, and unit on that metadata property.
`hasMeasurementRange` can also occur directly on a sensor. For example:

```turtle
:flow watr:hasMeasurementRange :upper-bound ;
    watr:hasProcessedData :hourly-mean .
:upper-bound a s223:QuantifiableProperty ;
    s223:hasAspect s223:Aspect-HighLimit ; s223:hasValue 100 ;
    qudt:hasQuantityKind quantitykind:VolumeFlowRate ; qudt:hasUnit unit:L-PER-SEC .
:hourly-mean a s223:QuantifiableProperty ;
    s223:hasAspect watr:Aggregate-Mean ;
    watr:hasAggregation watr:Aggregation-Mean ;
    qudt:hasQuantityKind quantitykind:VolumeFlowRate ; qudt:hasUnit unit:L-PER-SEC ;
    watr:hasTemporalResolution :one-hour .
:one-hour a s223:QuantifiableProperty ; s223:hasValue 1 ;
    qudt:hasQuantityKind quantitykind:Time ; qudt:hasUnit unit:HR .
```

`hasProcessedData` points to a separate quantifiable property. Its `s223:hasAspect`
records a processing method, such as `Aggregate-Mean` or `Interpolation-Linear`;
`hasAggregation` records interpretation, such as `Aggregation-Mean`. They are
distinct vocabularies. At most one aggregation value is permitted, and it must
conform to `EnumerationKind-Aggregation`. A percentile uses a local instance of
`Aggregation-Percentile`, not a bare numeric aggregation value. Shapes do not
prove that processing occurred or that methods, units and uncertainty agree.

## Discover terms and migrate models

Use `scripts/inspect_ontology.py` or equivalent queries in the durable build script.
Preserve full IRIs from discovery. An OWL-only or `watr:Class`-only search misses
terms: `UnitProcess`, for example, is declared `rdfs:Class` in the baseline.

```python
from rdflib import URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SH

def describe_term(iri):
    term = URIRef(iri)
    if not any(watr_graph.triples((term, None, None))):
        raise ValueError(f"No definition in the selected WaTr graph: {term}")
    return {
        "iri": term,
        "types": list(watr_graph.objects(term, RDF.type)),
        "parents": list(watr_graph.objects(term, RDFS.subClassOf)),
        "deprecated": list(watr_graph.objects(term, OWL.deprecated)),
        "replacements": list(watr_graph.objects(term, DCTERMS.isReplacedBy)),
        "property_shapes": list(watr_graph.objects(term, SH.property)),
    }

print(describe_term("https://watermetadata.org/ontology/watr#UnitProcess"))
```

Inspect inherited `sh:property`, `sh:node`, `sh:or`/`sh:xone`, qualified counts,
required roles and media before asserting a type. For treatment queries that must
handle controlled terms and local instances, use paths starting with
`rdf:type?/rdfs:subClassOf*`; resolve explicit `targetsConstituent` before inherited
targets. See the upstream
[query guide](https://watermetadata.org/docs/guides/querying_treatment_function.html).

For legacy models, migrate namespace IRIs throughout RDF and dependent templates,
SHACL/SPARQL and scripts, then follow `owl:deprecated` and `dcterms:isReplacedBy`:

| Deprecated term | Current expression |
|---|---|
| `Process-UVDisinfection` | `hasProcess Process-UVIrradiation`; disinfection intent belongs on `hasTreatmentObjective` |
| `Process-Sedimentation` | `hasProcess Process-Settling` |
| `Process-Thickening` | `hasTreatmentObjective TreatmentObjective-Thickening`, plus an evidenced mechanism |
| `Role-NitrogenRemoval` | `hasTreatmentObjective TreatmentObjective-NitrogenRemoval` |
| `Role-Backwash` | `hasProcess Process-Backwashing` |
| `TreatmentObjective-SolidsRemoval` | `TreatmentObjective-SuspendedSolidsRemoval`; dissolved-solids removal is separate |

A replacement can change the **predicate and meaning**, not just the object IRI.
Do not run a blanket local-name replacement. Deprecated published HTTPS terms remain
defined, but SHACL does not necessarily flag their use; inspect deprecations explicitly.
Revalidate after migration against the selected ontology and import closure.

## Validation and reporting

Follow `validation.md` with the resolved WaTr shape collection. Model compilation
materializes inference without turning inferred class defaults into source evidence:

```python
ctx = model.validate([watr.get_shape_collection()])
print("valid:", ctx.valid)
for focus, failures in ctx.diffset.items():
    for failure in failures:
        print(focus, failure.reason())
```

Check class-specific ports, process/objective requirements, explicit roles,
measurement context, composition bounds and system coverage on representative data
before scaling. Keep original source assertions and compiled results distinguishable.
Do not serialize only the raw model while claiming it contains materialized defaults.

Report violations, warnings and information separately and state the caller's severity
policy. Upstream conforming examples allow Info but reject Warning and Violation;
an application's policy may differ. An unconnected port can be an intentional boundary
or an error, and a workaround Info is not evidence of incompatible media.

Translate findings into domain terms, for example “the gravity thickener needs a
separate water outlet” or “the A2O train has no performer for recirculation,” and
retain the underlying report. A clean validation result establishes conformance to
the loaded shapes, not treatment effectiveness or correctness of unevidenced plant facts.
