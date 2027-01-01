import csv
import logging
import warnings
from collections import Counter
from collections.abc import Mapping as ParameterMap
from copy import copy
from dataclasses import dataclass, field
from io import BytesIO, StringIO
from itertools import chain
from os import PathLike
from secrets import token_hex
from typing import (
    TYPE_CHECKING,
    Dict,
    Generator,
    Iterable,
    List,
    NamedTuple,
    Optional,
    Set,
    Tuple,
    overload,
)

import rdflib
from rdflib.term import Node

from buildingmotif.building_motif.building_motif import require_store
from buildingmotif.database.errors import TemplateDependencyNotFound, TemplateNotFound
from buildingmotif.dataclasses.model import Model
from buildingmotif.namespaces import bind_prefixes
from buildingmotif.template_matcher import Mapping, TemplateMatcher
from buildingmotif.utils import (
    PARAM,
    _strip_param,
    combine_graphs,
    copy_graph,
    remove_triples_with_node,
    replace_nodes,
)

if TYPE_CHECKING:
    from buildingmotif import BuildingMOTIF
    from buildingmotif.dataclasses.library import Library


class IncompleteTemplateError(ValueError):
    """Raised by :py:meth:`Template.to_graph` when parameters are still unbound.

    Subclasses ``ValueError`` so existing ``except ValueError`` handlers around
    template evaluation keep working.
    """

    def __init__(self, template_name: str, missing: Set[str]):
        self.template_name = template_name
        self.missing = set(missing)
        super().__init__(
            f"Template '{template_name}' cannot be turned into a graph: "
            f"unbound parameter(s) {', '.join(sorted(self.missing))}"
        )


class TemplateMatch(NamedTuple):
    """Existing bindings, the matching subgraph and any partially bound template."""

    bindings: Dict[str, Node]
    graph: rdflib.Graph
    remaining: Optional["Template"]


@dataclass
class Template:
    """This class mirrors :py:class`database.tables.DBTemplate`."""

    _id: Optional[int]
    _name: str
    body: rdflib.Graph = field(compare=False)
    optional_args: List[str]
    _bm: Optional["BuildingMOTIF"] = field(compare=False)
    _library: Optional["Library"] = field(default=None, compare=False, repr=False)

    _dependencies: List["Dependency"] = field(
        default_factory=list, compare=False, repr=False
    )

    @classmethod
    def load(cls, id: int, *, store: "BuildingMOTIF") -> "Template":
        """Load template from database.

        :param id: id of template
        :type id: int
        :return: loaded template
        :rtype: Template
        """
        bm = require_store(store)
        db_template = bm.table_connection.get_db_template(id)
        body = bm.graph_connection.get_graph(db_template.body_id)

        return cls(
            _id=db_template.id,
            _name=db_template.name,
            optional_args=db_template.optional_args,
            body=body,
            _bm=bm,
        )

    def in_memory_copy(self) -> "Template":
        """Copy this template.

        :return: copy of this template
        :rtype: Template
        """
        return Template(
            _id=-1,
            _name=self._name,
            body=copy_graph(self.body, preserve_blank_nodes=False),
            optional_args=self.optional_args[:],
            _bm=self._bm,
            _library=self._library,
        )

    @property
    def id(self):
        return self._id

    @id.setter
    def id(self, new_id):
        raise AttributeError("Cannot modify db id")

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, new_name: str) -> None:
        if self._bm is None:
            raise ValueError("An in-memory template has a fixed name")
        assert self._id is not None
        self._bm.table_connection.update_db_template_name(self._id, new_name)
        self._name = new_name

    def get_dependencies(self) -> Tuple["Dependency", ...]:
        """Get the template's dependencies.

        :return: a tuple of dependencies
        :rtype: Tuple
        """
        if self._bm is None:
            return tuple(self._dependencies)
        assert self._id is not None
        return tuple(
            [
                Dependency.load(dep.id, store=self._bm)
                for dep in self._bm.table_connection.get_db_template_dependencies(
                    self._id
                )
            ]
        )

    @overload
    def add_dependency(self, dependency: "Template", args: Dict[str, str]) -> None:
        """Add dependency to template.

        :param dependency: dependency to add
        :type dependency: Template
        :param args: dictionary of dependency arguments
        :type args: Dict[str, str]
        """

    @overload
    def add_dependency(
        self, dependency_library: str, dependency_template: str, args: Dict[str, str]
    ) -> None:
        """Add dependency to template.

        :param dependency_library: name of library containing depdency
        :type dependency_library: str
        :param dependency_template: name of template depedency
        :type dependency_template: str
        :param args: dictionary of dependency arguments
        :type args: Dict[str, str]
        """

    def add_dependency(self, *args, **kwargs) -> None:
        """Add a dependency on another template.

        ``add_dependency(dependency: Template, args: Dict[str, str])``

        The three-argument form
        ``add_dependency(dependency_library, dependency_template, args)`` still
        works but is deprecated; use :py:meth:`add_dependency_by_name`.

        This used to dispatch on ``len(args) + len(kwargs)`` being exactly 2 or
        3, with no ``else``, so a call with any other number of arguments
        **silently did nothing** and the dependency was simply never created.
        The keyword form its own overloads documented -- ``add_dependency(
        dependency=t, args={...})`` -- raised ``IndexError`` instead, because
        the default in ``kwargs.get("dependency", args[0])`` is evaluated
        eagerly and ``args`` is empty. Both now raise ``TypeError``, or work.

        :raises TypeError: on an unknown keyword, a duplicate value, a missing
            argument, or too many positional arguments
        """
        allowed = {"dependency", "dependency_library", "dependency_template", "args"}
        unexpected = set(kwargs) - allowed
        if unexpected:
            raise TypeError(
                "add_dependency() got an unexpected keyword argument "
                f"{sorted(unexpected)}"
            )

        by_name = (
            "dependency_library" in kwargs
            or "dependency_template" in kwargs
            or len(args) == 3
        )
        names = (
            ("dependency_library", "dependency_template", "args")
            if by_name
            else ("dependency", "args")
        )

        if len(args) > len(names):
            raise TypeError(
                f"add_dependency() takes at most {len(names)} positional "
                f"arguments but {len(args)} were given"
            )
        bound: Dict[str, object] = {}
        for index, name in enumerate(names):
            if index < len(args):
                if name in kwargs:
                    raise TypeError(
                        f"add_dependency() got multiple values for argument '{name}'"
                    )
                bound[name] = args[index]
            elif name in kwargs:
                bound[name] = kwargs[name]
            else:
                raise TypeError(f"add_dependency() missing required argument '{name}'")

        dep_args: Dict[str, str] = bound["args"]  # type: ignore[assignment]
        if by_name:
            warnings.warn(
                "add_dependency(dependency_library, dependency_template, args) "
                "is deprecated; use add_dependency_by_name(...).",
                DeprecationWarning,
                stacklevel=2,
            )
            self.add_dependency_by_name(
                bound["dependency_library"],  # type: ignore[arg-type]
                bound["dependency_template"],  # type: ignore[arg-type]
                dep_args,
            )
            return

        dependency: "Template" = bound["dependency"]  # type: ignore[assignment]
        if self._bm is not dependency._bm:
            raise ValueError("Template dependencies must use the same store")
        if (
            self._bm is None
            and self.defining_library is not dependency.defining_library
        ):
            self.defining_library.link(dependency.defining_library)
        self.add_dependency_by_name(
            dependency.defining_library.name, dependency.name, dep_args
        )

    def add_dependency_by_name(
        self,
        dependency_library: str,
        dependency_template: str,
        args: Dict[str, str],
    ) -> None:
        """Add a dependency on a template named in another library.

        Use this when the dependency is not loaded (or not loadable) as a
        :class:`Template` object; otherwise prefer
        :py:meth:`add_dependency`, which reads the names off the template.

        :param dependency_library: name of the library containing the dependency
        :type dependency_library: str
        :param dependency_template: name of the dependency template
        :type dependency_template: str
        :param args: maps the *dependency's* parameter names to this template's
        :type args: Dict[str, str]
        """
        if "name" not in args:
            raise ValueError(
                f"Missing name binding for dependency {dependency_template} of {self.name}"
            )
        if self._bm is None:
            dep = Dependency(
                None,
                None,
                dependency_library,
                dependency_template,
                dict(args),
                self.defining_library,
            )
            if dep in self._dependencies:
                raise ValueError("Duplicate template dependency")
            self._dependencies.append(dep)
            return
        self._bm.table_connection.add_template_dependency_preliminary(
            self.id, dependency_library, dependency_template, args
        )

    def check_dependencies(self):
        """
        Verifies that all dependencies have valid references to the parameters
        in the dependency or (recursively) its dependencies. Raises an exception if any
        issues are found.

        It is recommended to call this after *all* templates in a library have been
        loaded in to the DB, else this might falsely raise an error.
        """
        if self._bm is None:
            self.resolve()
            return
        for dep in self._bm.table_connection.get_db_template_dependencies(self.id):
            self._bm.table_connection.check_template_dependency_relationship(dep)

    def remove_dependency(self, dependency: "Template") -> None:
        """Remove dependency from template.

        :param dependency: dependency to remove
        :type dependency: Template
        """
        if self._bm is not dependency._bm:
            raise ValueError("Template dependencies must use the same store")
        if self._bm is None:
            self._dependencies[:] = [
                dep for dep in self._dependencies if dep.template is not dependency
            ]
            return
        self._bm.table_connection.delete_template_dependency(self.id, dependency.id)

    @property
    def parameters(self) -> Set[str]:
        """The set of all parameters used in this template *excluding* its
        dependencies. Includes optional parameters.

        For the parameters a template's dependencies contribute, see
        :py:meth:`parameters_with_dependencies`.

        :return: set of parameters *without* dependencies
        :rtype: Set[str]
        """
        # handle local parameters first
        nodes = chain.from_iterable(self.body.triples((None, None, None)))
        params = {str(p)[len(PARAM) :] for p in nodes if str(p).startswith(PARAM)}
        return params

    def parameters_with_dependencies(
        self,
        transitive: bool = True,
        renamed: bool = True,
        include_self: bool = True,
        error_on_missing_dependency: bool = True,
        *,
        _path: tuple = (),
    ) -> Set[str]:
        """The parameters of this template and its dependencies.

        This is the single entry point for every "parameters including
        dependencies" question. The template's *own* parameters are
        :py:attr:`parameters`; everything below is about how far down the
        dependency chain to look and which names to report.

        The three combinations that had their own names before:

        - ``transitive=False, renamed=False`` -- the old ``all_parameters``
        - ``transitive=False, renamed=False, include_self=False`` -- the old
          ``dependency_parameters``
        - the defaults -- the old ``transitive_parameters``

        :param transitive: if True (default), recurse through the whole
            dependency chain; if False, look only at direct dependencies
        :type transitive: bool
        :param renamed: if True (default), report the names each parameter will
            have *after inlining* -- a dependency's parameter is reported under
            the name this template's ``args`` bind it to, or prefixed with the
            dependency's ``name`` binding when ``args`` does not mention it. If
            False, report dependencies' parameters under their own local names.
            ``renamed=True`` is what you want to know "what will I have to bind
            after :py:meth:`inline_dependencies`"; ``renamed=False`` tells you
            what the dependency templates call things.
        :type renamed: bool
        :param include_self: if True (default), include this template's own
            parameters; if False, report only what the dependencies contribute.
            Note this is *not* the same as subtracting :py:attr:`parameters`,
            because a dependency may legitimately use a parameter name this
            template also uses.
        :type include_self: bool
        :param error_on_missing_dependency: if True (default), raise when a
            dependency cannot be resolved; if False, skip it
        :type error_on_missing_dependency: bool
        :raises TemplateNotFound: if a dependency is unresolvable and
            ``error_on_missing_dependency`` is True
        :return: the set of parameter names
        :rtype: Set[str]
        """
        path = self._dependency_path(_path)
        params: Set[str] = set(self.parameters) if include_self else set()

        for dep in self.get_dependencies():
            child = dep.template
            if child is None:
                if error_on_missing_dependency:
                    raise TemplateNotFound(name=dep.dependency_template_name)
                continue
            if transitive:
                dep_params = child.parameters_with_dependencies(
                    transitive=True,
                    _path=path,
                    renamed=renamed,
                    include_self=True,
                    error_on_missing_dependency=error_on_missing_dependency,
                )
            else:
                dep_params = set(child.parameters)

            if not renamed:
                params.update(dep_params)
                continue

            # Report each dependency parameter under the name it will carry once
            # inlined: the name `args` binds it to, or -- for parameters `args`
            # does not mention -- the dependency's `name` binding as a prefix.
            # This mirrors the renaming inline_dependencies() performs.
            rename: Dict[str, str] = dict(dep.args)
            name_prefix = dep.args.get("name")
            for param in dep_params:
                if param not in dep.args and param != "name":
                    rename[param] = f"{name_prefix}-{param}"
            params.update(rename.values())
        return params

    @property
    def all_parameters(self) -> Set[str]:
        """This template's parameters plus those of its *direct* dependencies,
        under the dependencies' own names.

        .. deprecated::
            Use ``parameters_with_dependencies(transitive=False, renamed=False)``,
            which says which of the three axes it means. See
            :py:meth:`parameters_with_dependencies`.

        :return: set of parameters *with* dependencies
        :rtype: Set[str]
        """
        warnings.warn(
            "Template.all_parameters is deprecated; use "
            "Template.parameters_with_dependencies(transitive=False, renamed=False).",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.parameters_with_dependencies(transitive=False, renamed=False)

    @property
    def dependency_parameters(self) -> Set[str]:
        """The parameters of this template's *direct* dependencies, under the
        dependencies' own names, excluding this template's own.

        .. deprecated::
            Use
            ``parameters_with_dependencies(transitive=False, renamed=False, include_self=False)``.
            See :py:meth:`parameters_with_dependencies`.

        :return: set of parameters used in dependencies
        :rtype: Set[str]
        """
        warnings.warn(
            "Template.dependency_parameters is deprecated; use "
            "Template.parameters_with_dependencies(transitive=False, renamed=False, "
            "include_self=False).",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.parameters_with_dependencies(
            transitive=False, renamed=False, include_self=False
        )

    @property
    def parameter_counts(self) -> Counter:
        """An addressable histogram of the parameter name counts in this
        template and all of its transitive dependencies, under the
        dependencies' own names.

        Counts how often each name is *used* across the chain, which
        :py:meth:`parameters_with_dependencies` cannot tell you because it
        returns a set. Raises :py:class:`TemplateNotFound` on an unresolvable
        dependency.

        :return: count of parameters
        :rtype: Counter
        """
        counts: Counter = Counter()
        counts.update(self.parameters)
        for dep in self.get_dependencies():
            if dep.template is None:
                raise TemplateNotFound(name=dep.dependency_template_name)
            counts.update(dep.template.parameter_counts)
        return counts

    # TODO: method to get the 'types' of the parameters

    def dependency_for_parameter(self, param: str) -> Optional["Template"]:
        """Returns the dependency that uses the given parameter if one exists.

        :param param: parameter to search for
        :type param: str
        :return: dependency that uses the given parameter
        :rtype: Optional[Template]
        """
        for dep in self.get_dependencies():
            if param in dep.args.values():
                return dep.template
        return None

    def to_inline(self, preserve_args: Optional[List[str]] = None) -> "Template":
        """Return an inline-able copy of this template.

        Suffixes all parameters with a unique identifier that will avoid
        parameter name collisions when templates are combined with one another.
        Any argument names in the `preserve_args` list will not be adjusted.

        :param preserve_args: parameters whose names will be preserved,
            defaults to None
        :type preserve_args: Optional[List[str]], optional
        :return: a template with globally unique parameters
        :rtype: Template
        """
        templ = self.in_memory_copy()
        suffix = f"{token_hex(4)}-inlined"
        # the lookup table of old to new parameter names
        to_replace = {}
        for param in templ.parameters:
            # skip if (a) we want to preserve the param or (b) it is already inlined
            if (preserve_args and param in preserve_args) or (
                param.endswith("-inlined")
            ):
                continue
            param = PARAM[param]
            to_replace[param] = rdflib.URIRef(f"{param}-{suffix}")
        replace_nodes(templ.body, to_replace)
        return templ

    @property
    def transitive_parameters(self) -> Set[str]:
        """Every parameter in this template and its whole dependency chain,
        under the names they will carry after inlining.

        .. deprecated::
            Use ``parameters_with_dependencies()`` -- these are its defaults.
            See :py:meth:`parameters_with_dependencies`.

        :return: set of all parameters
        :rtype: Set[str]
        """
        warnings.warn(
            "Template.transitive_parameters is deprecated; use "
            "Template.parameters_with_dependencies() (these are its defaults).",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.parameters_with_dependencies()

    def _dependency_path(self, path: tuple) -> tuple:
        key = (id(self._bm), self._id if self._bm else id(self), self.name)
        if key in path:
            raise ValueError(
                "Template dependency cycle: "
                + " -> ".join(item[2] for item in (*path, key))
            )
        return (*path, key)

    def resolve(self) -> "Template":
        """Expand dependencies and detach the definition from the owning store."""
        from buildingmotif.dataclasses.library import Library

        lib = self.defining_library
        detached = Library.in_memory(lib.name, lib.get_shape_collection().graph)
        flat = self.inline_dependencies()
        return detached.create_template(flat.name, flat.body, flat.optional_args)

    def inline_dependencies(self, *, _path: tuple = ()) -> "Template":
        """Copies this template with all dependencies recursively inlined.

        Parameters of dependencies will be renamed to avoid confusion.

        :return: copy of this template with all dependencies inlined
        :rtype: Template
        """
        templ = self.in_memory_copy()
        path = self._dependency_path(_path)
        for dep in self.get_dependencies():
            child = dep.template
            if child is None:
                raise TemplateNotFound(name=dep.dependency_template_name)
            if "name" not in dep.args:
                raise ValueError(
                    f"Missing name binding for dependency {child.name} of {self.name}"
                )
            deptempl = child.inline_dependencies(_path=path)

            # replace dependency parameters with the names they inherit
            # through the provided bindings
            rename_params: Dict[str, str] = {
                ours: _strip_param(theirs) for ours, theirs in dep.args.items()
            }
            # replace all parameters *not* mentioned in the args by prefixing
            # them with the 'name' parameter binding; this is guaranteed
            # to exist
            name_prefix = _strip_param(dep.args["name"])
            # for each parameter in the dependency...
            for param in deptempl.parameters:
                # if it does *not* have a mapping in the dependency, then
                # prefix the parameter with the value of the 'name' binding
                # to scope it properly
                param = _strip_param(param)
                if param not in dep.args and param != "name":
                    rename_params[param] = f"{name_prefix}-{param}"

            # replace the parameters in the dependency template
            replace_nodes(
                deptempl.body, {PARAM[k]: PARAM[v] for k, v in rename_params.items()}
            )
            # rename the optional_args in the dependency template too
            deptempl.optional_args = [
                rename_params.get(arg, arg) for arg in deptempl.optional_args
            ]

            # at this point, deptempl's parameters are all unique with respect to
            # the parent template. They are either renamed explicitly via the dependency's
            # args or implicitly via prefixing with the 'name' parameter.

            # Next, we need to determine which of deptempl's parameters are optional
            # and add these to the parent template's optional_args list.

            # get the parent template's optional args
            templ_optional_args = set(templ.optional_args)

            # represents the optional parameters of the dependency template
            deptempl_opt_args: Set[str] = set()

            # these optional parameters come from two places.
            # 1. the dependency template itself (its optional_args)
            deptempl_opt_args.update(deptempl.optional_args)
            # 1a. remove any parameters that have the same name as a parameter in the
            #     parent but are not optional in the parent
            deptempl_opt_args.difference_update(templ.parameters)
            # 2. having the same name as an optional parameter in the parent template
            #    (templ_optional_args)
            deptempl_opt_args.update(
                templ_optional_args.intersection(deptempl.parameters)
            )
            # 2a. if the 'name' of the deptempl is optional (given by the parent template),
            #   then all the arguments inside deptempl become optional
            #   (deptempl.parameters)
            if rename_params["name"] in deptempl_opt_args:
                # mark all of deptempl's parameters as optional
                deptempl_opt_args.update(deptempl.parameters)

            # convert our set of optional params to a list and assign to the parent template
            # 1. get required parameters from the original template
            # 2. calculate all optional requirements from the dependency template and the original template
            # 3. remove required parameters from the optional requirements
            # This avoids a bug where an optional dependency makes reference to a required parameter, and then
            # subsequent inlining of the dependency without optional args would remove the required parameter
            required = templ.parameters - templ_optional_args
            templ.optional_args = list(
                templ_optional_args.union(deptempl_opt_args) - required
            )

            # append the inlined template into the parent's body
            templ.body += deptempl.body

        return templ

    @property
    def required(self) -> Set[str]:
        """Parameters still needed to produce a concrete graph."""
        return self.missing_parameters

    def _expanded(self) -> "Template":
        if self._bm is not None:
            return self.resolve()
        return (
            self.inline_dependencies() if self._dependencies else self.in_memory_copy()
        )

    def bind(
        self, bindings: Optional[ParameterMap[str, Node]] = None, /, **kwargs: Node
    ) -> "Template":
        """Return a reusable partial template. Use a mapping for non-identifier keys."""
        values = dict(bindings or {})
        if values.keys() & kwargs.keys():
            raise ValueError("Duplicate parameter binding")
        values.update(kwargs)
        result = self._expanded()
        unknown = values.keys() - result.parameters
        if unknown:
            raise ValueError(f"Unknown parameters: {sorted(unknown)}")
        if not all(isinstance(v, Node) for v in values.values()):
            raise TypeError("Bindings must be RDF terms")
        replace_nodes(result.body, {PARAM[k]: v for k, v in values.items()})
        result.optional_args = [
            arg for arg in result.optional_args if arg not in values
        ]
        return result

    def __call__(
        self, bindings: Optional[ParameterMap[str, Node]] = None, /, **kwargs: Node
    ) -> rdflib.Graph:
        """Instantiate a graph, rejecting unbound required parameters."""
        return self.bind(bindings, **kwargs)._finish_graph()

    def rename(self, names: ParameterMap[str, str]) -> "Template":
        """Simultaneously rename parameters, rejecting accidental merges."""
        result = self._expanded()
        params = result.parameters
        if unknown := names.keys() - params:
            raise ValueError(f"Unknown parameters: {sorted(unknown)}")
        if any(not isinstance(n, str) or not n for n in names.values()):
            raise ValueError("Expected nonempty parameter names")
        if len({names.get(n, n) for n in params}) != len(params):
            raise ValueError("Parameter name collision")
        replace_nodes(result.body, {PARAM[k]: PARAM[v] for k, v in names.items()})
        result.optional_args = [names.get(arg, arg) for arg in result.optional_args]
        return result

    def join(
        self, other: "Template", *, on: ParameterMap[str, str], prefix: str = ""
    ) -> "Template":
        """Identify left parameters with right ones. Prefix all other right names."""
        left = self._expanded()
        right = other._expanded()
        if not on.keys() <= left.parameters or not set(on.values()) <= right.parameters:
            raise ValueError("Unknown join parameter")
        names = {v: k for k, v in on.items()}
        if len(names) != len(on):
            raise ValueError(
                "A right parameter cannot join to multiple left parameters"
            )
        for param in right.parameters - names.keys():
            target = f"{prefix}_{param}" if prefix else param
            if target in left.parameters:
                raise ValueError(
                    f"Parameter name collision: {target}. Specify on or prefix"
                )
            names[param] = target
        right = right.rename(names)
        required = left.required | right.required
        left.body += right.body
        left.optional_args = sorted(left.parameters - required)
        return left

    def match(
        self, model: Model, *ontologies: rdflib.Graph
    ) -> Generator[TemplateMatch, None, None]:
        """Recognize full and partial matches, keyed like bind and __call__."""
        template = self._expanded()
        if not ontologies:
            ontologies = (
                model.manifest.shapes_graph(),
                template.defining_library.get_shape_collection().graph,
            )
        for mapping, graph, remaining in template.find_subgraphs(model, *ontologies):
            bindings = {
                _strip_param(param): node
                for node, param in mapping.items()
                if str(param).startswith(PARAM)
            }
            yield TemplateMatch(bindings, graph, remaining)

    def substitute(
        self,
        bindings: Dict[str, Node],
        warn_unused: bool = False,
    ) -> "Template":
        """Substitute the given bindings into this template.

        **Always returns a Template**, whether or not the bindings covered every
        parameter. Ask :py:attr:`is_complete` whether the result is ready to
        become a graph, and call :py:meth:`to_graph` to make one::

            graph = template.substitute({"name": BLDG["ahu1"]}).to_graph()

        :param bindings: map of parameter {name: RDF term} to substitute
        :type bindings: Dict[str, Node]
        :param warn_unused: if True, warn when the result still has unbound
            parameters. Off by default -- with a single return type, an
            incomplete result is an ordinary partial evaluation rather than
            something that silently changed the return type. Defaults to False
        :type warn_unused: bool
        :return: a new template with the bindings applied
        :rtype: Template
        """
        templ = self.in_memory_copy()
        # put all of the parameter names into the PARAM namespace so they can be
        # directly subsituted in the template body
        uri_bindings: Dict[Node, Node] = {PARAM[k]: v for k, v in bindings.items()}
        # replace the param:<name> URIs in the template body with the bindings
        replace_nodes(templ.body, uri_bindings)
        if warn_unused and not templ.is_complete:
            warnings.warn(
                f"Parameters \"{', '.join(templ.parameters)}\" were not provided"
                " during substitution",
                UserWarning,
            )
        return templ

    @property
    def is_complete(self) -> bool:
        """True iff every *required* parameter is bound.

        Unbound optional parameters do not make a template incomplete -- they
        are dropped by :py:meth:`to_graph`. Use
        ``to_graph(require_optional_args=True)`` when optional parameters must
        be bound too.

        :return: whether this template can be turned into a graph
        :rtype: bool
        """
        return self.parameters.issubset(set(self.optional_args))

    @property
    def missing_parameters(self) -> Set[str]:
        """The required parameters that are still unbound. Empty iff
        :py:attr:`is_complete`.

        :return: set of unbound required parameters
        :rtype: Set[str]
        """
        return self.parameters - set(self.optional_args)

    def to_graph(
        self,
        namespaces: Optional[Dict[str, rdflib.Namespace]] = None,
        require_optional_args: bool = False,
    ) -> rdflib.Graph:
        """Turn this template into a concrete graph.

        Triples touching any *unbound optional* parameter are dropped, and
        BuildingMOTIF's standard prefixes are bound on the result.

        :param namespaces: additional namespace bindings to add to the graph,
            defaults to None
        :type namespaces: Optional[Dict[str, rdflib.Namespace]], optional
        :param require_optional_args: if True, unbound *optional* parameters
            also make the template incomplete, rather than being dropped;
            defaults to False
        :type require_optional_args: bool
        :raises IncompleteTemplateError: if any parameter that must be bound is
            not
        :return: the graph this template evaluates to
        :rtype: rdflib.Graph
        """
        return self.in_memory_copy()._finish_graph(namespaces, require_optional_args)

    def _finish_graph(
        self,
        namespaces: Optional[Dict[str, rdflib.Namespace]] = None,
        require_optional_args: bool = False,
    ) -> rdflib.Graph:
        """Finish a private instance, preserving any caller-supplied blank nodes."""
        if require_optional_args:
            unbound = self.parameters
        else:
            unbound = self.missing_parameters
        if unbound:
            raise IncompleteTemplateError(self.name, unbound)

        bind_prefixes(self.body)
        if namespaces:
            for prefix, namespace in namespaces.items():
                self.body.bind(prefix, namespace)
        if not require_optional_args:
            # remove all triples that touch optional args that are still unbound;
            # bound ones are no longer parameters, so intersecting with
            # `parameters` is exactly "optional and still unbound"
            for arg in set(self.optional_args) & self.parameters:
                remove_triples_with_node(self.body, PARAM[arg])
        return self.body

    def instantiate_rows(
        self, rows: Iterable[Tuple[object, Dict[str, Node]]]
    ) -> Generator[Tuple[object, rdflib.Graph | IncompleteTemplateError], None, None]:
        """Yield each input coordinate and its graph or missing-parameter error.

        Call on a resolved definition. The caller decides whether to stop on
        failure and how many graphs to combine in a single patch.
        """
        for coordinate, bindings in rows:
            try:
                graph = self.substitute(bindings).to_graph()
            except IncompleteTemplateError as error:
                yield coordinate, error
            else:
                yield coordinate, graph

    def fill(
        self, ns: rdflib.Namespace, include_optional: bool = False
    ) -> Tuple[Dict[str, Node], rdflib.Graph]:
        """Evaluates the template with autogenerated bindings within the given
        namespace.

        :param ns: namespace to contain the autogenerated entities
        :type ns: rdflib.Namespace
        :param include_optional: if True, invent URIs for optional parameters; ignore if False
        :type include_optional: bool
        :return: a tuple of the bindings used and the resulting graph
        :rtype: Tuple[Dict[str, Node], rdflib.Graph]
        """
        bindings: Dict[str, Node] = {
            param: ns[f"{param}_{token_hex(4)}"]
            for param in self.parameters
            if include_optional or param not in self.optional_args
        }
        graph = self.substitute(bindings).to_graph(
            require_optional_args=include_optional
        )
        return bindings, graph

    @property
    def defining_library(self) -> "Library":
        """The library defining this template.

        :return: library
        :rtype: Library
        """
        from buildingmotif.dataclasses.library import Library

        if self._library is not None:
            return self._library
        assert self._bm is not None
        return Library.load(
            self._bm.table_connection.get_library_defining_db_template(self.id).id,
            store=self._bm,
        )

    def library_dependencies(
        self, error_on_missing_dependency: bool = True
    ) -> List["Library"]:
        """Get library dependencies for this template.

        :param error_on_missing_dependency: Raise an erorr if a template has a missing depedency
        :type error_on_missing_dependency: bool
        :return: list of libraries
        :rtype: List[Library]
        """
        from buildingmotif.dataclasses.library import Library

        if self._library is not None:
            members = {self._library.name: self._library}
            for dependency in self.get_dependencies():
                t = dependency.template
                if t is None:
                    if error_on_missing_dependency:
                        raise TemplateNotFound(name=dependency.dependency_template_name)
                    continue
                members[t.defining_library.name] = t.defining_library
            return list(members.values())
        libs = {self.defining_library.id}
        for dep in self.get_dependencies():
            if dep.template is None:
                if error_on_missing_dependency:
                    raise TemplateNotFound(name=dep.dependency_template_name)
                continue
            libs.add(dep.template.defining_library.id)
        assert self._bm is not None
        return [Library.load(id, store=self._bm) for id in libs]

    def find_subgraphs(
        self, model: Model, *ontologies: rdflib.Graph
    ) -> Generator[Tuple[Mapping, rdflib.Graph, Optional["Template"]], None, None]:
        """Produces an iterable of subgraphs in the model that are partially or
        entirely covered by the provided template.

        :yield: iterable of subgraphs in the model
        :rtype: Generator[Tuple[Mapping, rdflib.Graph, Optional[Template]], None, None]
        """
        # TODO: can we figure out what ontology to use automatically?
        # if ontology is not specified, pull in all shapes related to this template's library
        # and all of its dependencies
        if len(ontologies) == 0:
            ontology = rdflib.Graph()
            for lib in self.library_dependencies(False):
                ontology += lib.get_shape_collection().graph
        else:
            ontology = combine_graphs(*ontologies)

        matcher = TemplateMatcher(model.graph, self, ontology)
        for mapping, sg in matcher.building_mapping_subgraphs_iter():
            yield mapping, sg, matcher.remaining_template(mapping)

    def generate_csv(self, path: Optional[PathLike] = None) -> Optional[StringIO]:
        """
        Generate a CSV for this template which contains a column for each template parameter.
        Once filled out, the resulting CSV file can be passed to a Template Ingress to populate a model.
        Returns a 'io.BytesIO' object which can be written to a file or sent to another program/function.

        :param path: if not None, writes the CSV to the indicated file
        :type path: PathLike, optional
        :return: String buffer containing the resulting CSV file
        :rtype: StringIO
        """
        all_parameters = copy(self.parameters)
        mandatory_parameters = all_parameters - set(self.optional_args)
        row_data = list(mandatory_parameters) + list(self.optional_args)

        if path is not None:
            # write directly to file
            with open(path, "w") as f:
                writer = csv.writer(f)
                writer.writerow(row_data)
            return None

        # write to in-memory file
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(row_data)
        return output

    def generate_spreadsheet(
        self, path: Optional[PathLike] = None
    ) -> Optional[BytesIO]:
        """
        Generate a spreadsheet for this template which contains a column for each template parameter.
        Once filled out, the resulting spreadsheet can be passed to a Template Ingress to populate a model.
        Returns a 'io.BytesIO' object which can be written to a file or sent to another program/function.

        :param path: if not None, writes the CSV to the indicated file
        :type path: PathLike, optional
        :return: Byte buffer containing the resulting spreadsheet file
        :rtype: BytesIO
        """
        try:
            from openpyxl import Workbook
            from openpyxl.utils import get_column_letter
            from openpyxl.worksheet.table import Table, TableStyleInfo
        except ImportError:
            logging.critical(
                "Install the 'xlsx-ingress' module, e.g. 'pip install buildingmotif[xlsx-ingress]'"
            )
            return None
        all_parameters = copy(self.parameters)
        mandatory_parameters = all_parameters - set(self.optional_args)

        workbook = Workbook()
        sheet = workbook.active
        if sheet is None:
            raise RuntimeError("openpyxl returned a Workbook with no active sheet")

        row_data = list(mandatory_parameters) + list(self.optional_args)
        for column_index, cell_value in enumerate(row_data, 1):
            column_letter = get_column_letter(column_index)
            sheet[f"{column_letter}1"] = cell_value  # type: ignore
            # Adjust column width based on cell content
            column_dimensions = sheet.column_dimensions[column_letter]  # type: ignore
            column_dimensions.width = max(column_dimensions.width, len(str(cell_value)))

        tab = Table(
            displayName="Table1", ref=f"A1:{get_column_letter(len(row_data))}10"
        )
        style = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
        tab.tableStyleInfo = style
        sheet.add_table(tab)

        if path is not None:
            # write directly to file
            workbook.save(path)
            return None

        # save the file in-memory and return the resulting buffer
        f = BytesIO()
        workbook.save(f)
        return f


@dataclass
class Dependency:
    """Dependency"""

    _id: Optional[int]
    _bm: Optional["BuildingMOTIF"]

    _dependency_library_name: str
    _dependency_template_name: str
    _args: Dict[str, str]
    _owner: Optional["Library"] = field(default=None, compare=False, repr=False)

    @classmethod
    def load(cls, id: int, *, store: "BuildingMOTIF") -> "Dependency":
        bm = require_store(store)
        dep = bm.table_connection.get_db_template_dependency(id)
        if dep is None:
            raise TemplateDependencyNotFound(id)

        return cls(
            _id=id,
            _bm=bm,
            _dependency_library_name=dep.dependency_library_name,
            _dependency_template_name=dep.dependency_template_name,
            _args=dep.args,
        )

    @property
    def dependency_template_name(self) -> str:
        return self._dependency_template_name

    @property
    def dependency_library_name(self) -> str:
        return self._dependency_library_name

    @property
    def args(self) -> Dict[str, str]:
        return self._args

    @property
    def template(self) -> Optional[Template]:
        if self._bm is None:
            assert self._owner is not None
            owner = self._owner
            lib = (
                owner
                if owner.name == self.dependency_library_name
                else owner._references.get(self.dependency_library_name)
            )
            return lib._templates.get(self.dependency_template_name) if lib else None
        assert self._id is not None
        db_dependency = self._bm.table_connection.get_db_template_dependency(self._id)
        if db_dependency is None:
            return None
        db_template = db_dependency.dependency_template
        if db_template is None:
            return None

        return Template.load(db_template.id, store=self._bm)
