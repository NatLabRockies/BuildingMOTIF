Python API
==========

Import the public v2 types from the package root. The reference links below
open the modules where the types are defined.

.. code-block:: python

   from buildingmotif import (
       Analysis, BuildingMOTIF, EvidenceRef, Library, Manifest, Model,
       Patch, Store, Template, Trial, Vocabulary, prepare,
   )

* Build a :class:`~buildingmotif.dataclasses.model.Model` with a
  :class:`~buildingmotif.dataclasses.library.Library` and its
  :class:`~buildingmotif.dataclasses.template.Template` objects.
* Inspect terms and relationship paths with
  :class:`~buildingmotif.vocabulary.Vocabulary`.
* Use :meth:`~buildingmotif.dataclasses.model.Model.analyze` to inspect
  findings and :meth:`~buildingmotif.analysis.Analysis.evaluate` to try a
  :class:`~buildingmotif.dataclasses.patch.Patch`. Cite source cells and
  passages with :class:`~buildingmotif.evidence.EvidenceRef`.
* For repeated checks against fixed requirements, see
  :func:`~buildingmotif.prepared.prepare`.
* Open a persistent store with
  :class:`~buildingmotif.building_motif.building_motif.BuildingMOTIF`.

Module index
------------

.. autosummary::
   :toctree: _autosummary
   :recursive:

   buildingmotif
