from typing import TYPE_CHECKING

from buildingmotif.ingresses.base import Record  # noqa
from buildingmotif.ingresses.csvingress import CSVIngress  # noqa
from buildingmotif.ingresses.naming_convention import NamingConventionIngress  # noqa
from buildingmotif.ingresses.template import (  # noqa
    TemplateIngress,
    TemplateIngressWithChooser,
)

if TYPE_CHECKING:
    from buildingmotif.ingresses.brick import (  # noqa
        BACnetNetwork,
        BACnetToBrickIngress,
    )


def __getattr__(name: str):
    """Keep optional BACnet drivers out of unrelated CSV and spreadsheet imports."""
    if name in {"BACnetNetwork", "BACnetToBrickIngress"}:
        from buildingmotif.ingresses import brick

        return getattr(brick, name)
    raise AttributeError(name)
