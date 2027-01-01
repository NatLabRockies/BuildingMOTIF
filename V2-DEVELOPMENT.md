# BuildingMOTIF v2 development

Work on [NatLabRockies/BuildingMOTIF, v2-develop](https://github.com/NatLabRockies/BuildingMOTIF/tree/v2-develop). The starting commit `76c6514c` includes the work from #396, #398 and #399, with the API, skill and performance changes integrated on `gtf-buildingmotif`. [BRANCHES.md](BRANCHES.md) records how that base was assembled. Its instructions for maintaining individual PRs apply to the old integration branch.

Use small, tested commits on `v2-develop`. For separate review, use `v2-develop` as both the starting point and PR base. Leave the release branches, earlier PRs and personal fork independent of v2 development.

## First working example

Keep Model, Library, Manifest and Template familiar. A user should be able to load a local library, attach it to a model and call `model.validate()`. The same model should support trying several edits without publishing any of them.

Start with one offline fixture. A device must have a name of type `xsd:string`. Define separate shapes for minimum count and datatype so their findings can be distinguished. Keep the same device identifier and library across all cases.

| Input | Expected findings |
|---|---|
| No name | Minimum count fails |
| Add a string name | Minimum count resolves and no new issue appears |
| Instead add an integer name | Minimum count resolves and datatype fails |
| Recheck original | Same missing-name finding and unchanged assertions |

Run the cases on independent graphs through the existing API first. Then use the same expected results for preparation, forks and patches. Compare the actual findings, since the first and third cases have the same violation count.

## Implementation checklist

- [x] **0. Establish the baseline.** The original focused suite passed at `76c6514c`. The v2 lock selects pyshifty 0.7.0 and OntoEnv 0.7.0. The [offline fixture](tests/unit/dataclasses/test_device_validation.py) checks the public paths, inference, and reopening a local catalog and graph store with an imported ontology.
- [x] **1a. Reuse preparation.** [prepare](buildingmotif/prepared.py) accepts a shapes graph or manifest. It validates independent graphs without eager repair sessions. The prepared result supports template-guided proposals.
- [x] **1b. Separate reasoning from storage.** [In-memory models and libraries](docs/tutorials/pyshifty_validation_repair.md#work-without-a-store) support validation, independent templates and inference. Phase 3 makes storage explicit. Both paths can inspect asserted and derived facts separately. See [offline tests](tests/unit/dataclasses/test_in_memory.py).
- [ ] **1b follow-up.** Automate cross-vocabulary comparisons on pinned Brick, 223P and WaTr closures. Keep import metadata with the fixtures so an unresolved import can be distinguished from a flattened ontology. Track cold preparation, inference, warm validation and explanation costs separately.
- [x] **2. Explore changes.** [Fork, diff and evaluate edits](docs/tutorials/pyshifty_validation_repair.md#compare-edits-without-saving) against one pyshifty baseline. [Patch tests](tests/unit/dataclasses/test_patch.py) cover detached and stored graphs, sibling isolation and read-only access to the store. [Analysis tests](tests/unit/dataclasses/test_analysis.py) compare template and manual changes, target changes, retraction, redundant edits and misleading alternatives. Forks use RDFLib copies and trials run full validation.
- [x] **3. Separate storage.** [Explicit stores and portable templates](docs/guides/v2-migration.md) support independent catalogs, detached YAML and ontology libraries, dependency resolution and explicit saves. [Portability tests](tests/unit/dataclasses/test_portability.py) exercise reopen, copy, matching and repair. The catalog schema is unchanged.
- [x] **3b. Compose public operations.** [Create models, compose templates and try edits](docs/tutorials/composition.md) using the top-level imports. [Composition tests](tests/unit/dataclasses/test_composition.py) verify partial bindings, joins, recognition, ordered changes, effective inverses, lazy reasoning and detached Store reads. Continue a trial at `trial.after` with the same prepared manifest.
- [x] **4a. Explore vocabularies.** [Discover terms and paths](docs/tutorials/vocabulary.md) from loaded definitions. Inspect property shapes and native Shifty statements. [Tests](tests/unit/test_vocabulary.py) cover Brick, two QUDT releases, inheritance, inverse steps and multi-hop paths that run against instance data.
- [ ] **4a follow-up.** Explore paths between arbitrary shapes, including constraints on intermediate nodes. Consider indexing template definitions by the classes they instantiate.
- [x] **4b. Expose evidence.** [Cite source cells, page regions and passages](docs/tutorials/evidence.md) on individual edits. [Graph tests](tests/unit/test_evidence.py) run offline. [Index tests](tests/unit/knowledge/test_qdrant_index.py) detect stale citations after reindexing.
- [x] **5a. Verify the consumer.** The annotator compared conformance and detailed findings on 11 Brick, 223P and WaTr cases, including a stored revision. These checks use identical cached closures, including their import gaps. Use `prepare(turtle=closure_bytes)` to preserve a cached engine input verbatim. Compare validated results with `before.compare(after)` on one prepared validator. [Tests](tests/unit/dataclasses/test_device_validation.py) cover lazy RDF access and semantic differences.
- [ ] **5b. Adopt the verified commit in the annotator.** Keep revision approval, routing and model-specific agent strategies in the application. Recheck complete import catalogs separately from cached closure parity.

## Starting locally

From the v2 worktree, establish the existing test baseline before changing the lock.

~~~bash
git status -sb
git rev-parse HEAD
uv sync --locked --python 3.12
uv run --locked pytest -q tests/unit/dataclasses/test_{in_memory,device_validation,manifest,algebraic_validation,repair_proposal_session,template_substitute,template_parameters,validation_result}.py
~~~

Use Bash for brace expansion. These tests cover the starting point. Before adopting a new engine pair, check the [CI matrix](.github/workflows/ci.yml) and compare equivalent outputs and inference settings. A faster run that omits reasoning work does not establish parity.
