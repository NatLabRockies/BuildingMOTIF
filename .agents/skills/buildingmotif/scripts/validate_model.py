"""Validate a Turtle model against its declared imports using BuildingMOTIF."""

import argparse
from pathlib import Path

from rdflib import OWL, RDF, RDFS, SH, Graph, URIRef

from buildingmotif import Store, prepare


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument(
        "--ontology",
        action="append",
        type=Path,
        default=[],
        help="Register a local ontology by its declared IRI. Repeat for dependencies.",
    )
    parser.add_argument(
        "--fetch-imports",
        action="store_true",
        help="Allow OntoEnv to retrieve trusted imports, including transitive ones.",
    )
    args = parser.parse_args()
    data = Graph().parse(args.model, format="turtle")
    roots = list(data.subjects(RDF.type, OWL.Ontology))
    if len(roots) != 1 or not isinstance(roots[0], URIRef):
        parser.error("Expected one named owl:Ontology in the model.")
    root = roots[0]
    imports = set(data.objects(root, OWL.imports))
    if not imports or not all(isinstance(iri, URIRef) for iri in imports):
        parser.error(
            f"Declare owl:imports on <{root}> using the project's ontology IRIs."
        )
    print("Model", root)
    print("Declared imports", *sorted(imports))
    header = Graph()
    for iri in imports:
        header.add((root, OWL.imports, iri))

    with Store("sqlite://", ontology_offline=not args.fetch_imports) as store:
        env = store.ontology_environment
        for path in args.ontology:
            env.add(path, fetch_imports=False)
        shapes, names = env.dependencies_copy(header, fetch_missing=args.fetch_imports)
        print("Loaded ontologies", *sorted(set(names)))
        missing = env.missing_imports(header)
        if missing:
            parser.error(
                "Validation incomplete. Unresolved imports "
                + ", ".join(sorted(missing))
            )

    targets = (
        SH.targetClass,
        SH.targetNode,
        SH.targetSubjectsOf,
        SH.targetObjectsOf,
        SH.target,
    )
    if not any((None, p, None) in shapes for p in targets) and not any(
        (s, RDF.type, RDFS.Class) in shapes
        for kind in (SH.NodeShape, SH.PropertyShape)
        for s in shapes.subjects(RDF.type, kind)
    ):
        parser.error("No SHACL targets found in the imported definitions.")
    # An unrelated vocabulary can pass by leaving the intended shapes untargeted.
    types = set(data.objects(None, RDF.type)) - {OWL.Ontology}
    for term in sorted(types):
        if (term, None, None) not in shapes and (None, None, term) not in shapes:
            print("Check vocabulary. Imported definitions do not mention", term)
    result = prepare(shapes=shapes).validate(data)
    print("SHACL conforms", result.conforms)
    for issue in result.findings:
        print(
            issue.severity,
            issue.focus,
            issue.path_expression or issue.path,
            issue.message,
        )
    print(
        "Check target coverage separately, especially when no findings were reported."
    )
    return 0 if result.conforms else 1


if __name__ == "__main__":
    raise SystemExit(main())
