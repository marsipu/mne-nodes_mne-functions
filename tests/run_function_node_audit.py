"""Generate the configuration of mne-functions and audit its nodes.

The configuration is generated from the API placeholders of
``mne_functions.py`` with the installed mne. Every node is added to a node viewer
and executed like in a generated pipeline: with the default parameters of its
configuration and inputs from the tiny_bids dataset of mne-nodes and its test
derivatives. Required values, and values replacing defaults that cannot work,
come from audit_data.py. Inputs missing from these data are produced by other
nodes, e.g. a fitted CSP for ``CSP.transform`` by ``CSP.fit``. Worker processes
run the nodes; a crashed or hanging worker is restarted with the next node.

Only nodes that render and execute without errors are kept in the
configuration. The results are written to ``AUDIT.md``::

    python tests/run_function_node_audit.py

With ``--functions``, only these nodes are audited and the configuration is
kept; the report is written to ``--report``::

    python tests/run_function_node_audit.py --functions Raw.filter apply_inverse
"""

from __future__ import annotations

import argparse
import inspect
import json
import os
import subprocess
import sys
import shutil
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from collections.abc import Sequence
from copy import deepcopy
from datetime import datetime
from importlib import import_module
from pathlib import Path
from queue import Empty, Queue
from shutil import copytree
from threading import Thread
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIR = REPO_ROOT / "src" / "mne_nodes_mne_functions"
SCRIPT_PATH = PACKAGE_DIR / "mne_functions.py"
CONFIG_PATH = PACKAGE_DIR / "mne_functions_config.json"
AUDIT_PATH = REPO_ROOT / "AUDIT.md"
DEFAULT_REPORT = Path(__file__).resolve().parent / "audit_selection.md"
MARKER = "@@audit@@ "
# Optional inputs that are supplied, otherwise their defaults are used
SUPPLIED_OPTIONAL = {"subject", "y"}
# Methods of estimators that do not need a fitted estimator
UNFITTED_METHODS = {
    "fit",
    "fit_transform",
    "get_params",
    "set_params",
    "get_metadata_routing",
}
MAX_DEPTH = 2
MAX_PRODUCERS = 3
STATUSES = (
    "passed",
    "external",
    "failed",
    "missing",
    "data",
    "skipped",
    "timeout",
    "crashed",
)
# Nodes with these statuses are kept in the configuration
KEPT = ("passed", "external")


class MissingInput(Exception):
    """No data for a required input."""


class DataError(Exception):
    """Computing test data failed."""


class OutputMismatch(Exception):
    """A node returned a different number of values than it has outputs."""


def _copy(value: Any) -> Any:
    """Copy data, so that nodes modifying their inputs do not affect others."""
    if value is None or isinstance(value, (str, Path, int, float, bool, type)):
        return value
    if type(value) in (list, tuple):
        return type(value)(_copy(item) for item in value)
    copy = getattr(value, "copy", None)
    # dict.copy() of subclasses like Projection returns a plain dict
    if callable(copy) and not isinstance(value, dict):
        try:
            return copy()
        except Exception:  # noqa: BLE001 - Fall back to deepcopy
            pass
    try:
        return deepcopy(value)
    except Exception:  # noqa: BLE001 - Not copyable, e.g. figures
        return value


def _summary(error: BaseException) -> str:
    """Return the error and the last frames of its traceback."""
    frames = traceback.extract_tb(error.__traceback__)[-3:]
    where = " <- ".join(
        f"{Path(frame.filename).name}:{frame.lineno} {frame.name}"
        for frame in reversed(frames)
    )
    message = str(error).strip().splitlines()[0][:300] if str(error).strip() else ""
    return f"{type(error).__name__}: {message} ({where})"


def _create_controller(
    tiny_bids: Path, workdir: Path, subjects_dir: Path, config_path: Path
):
    """Create a controller with the mne-functions plugin on a copy of tiny_bids."""
    import mne_nodes.backend.controller as controller_module
    from mne_nodes.backend.controller import Controller
    from mne_nodes.backend.settings import Settings

    for name in ("ask_user", "ask_user_custom"):
        setattr(controller_module, name, lambda *args, **kwargs: True)
    controller_module.raise_user_attention = lambda *args, **kwargs: None
    # Only the generated configuration, not installed plugins with the same nodes
    Controller.load_recent_plugins = lambda self, plugin_name=None: None
    settings = Settings()
    settings.set("first_start", False)
    bids_root = workdir / "bids"
    copytree(
        tiny_bids,
        bids_root,
        ignore=lambda folder, names: (
            ["test-data"] if Path(folder).name == "derivatives" else []
        ),
    )
    settings.set("bids_root", bids_root)
    controller = Controller(settings=settings)
    controller.config_path = workdir / "audit_config.json"
    controller.set("name", "function-node-audit")
    controller.ensure_ready(required=("config_path",), interactive=False)
    controller.subjects_dir = subjects_dir
    controller.load_plugin_path(config_path)
    return controller


class NodeAuditor:
    """Render and execute nodes of the mne-functions plugin."""

    def __init__(self, tiny_bids: Path, workdir: Path, plugin_dir: Path):
        from qtpy.QtWidgets import QApplication

        from audit_data import DataPool
        from mne_nodes.gui.node.node_viewer import NodeViewer

        self.app = QApplication.instance() or QApplication([])
        # Nodes may write to the subjects directory, e.g. labels or morph maps
        subjects_dir = workdir / "subjects"
        copytree(tiny_bids / "derivatives" / "test-data" / "subjects", subjects_dir)
        self.pool = DataPool(tiny_bids, subjects_dir)
        config_path = plugin_dir / CONFIG_PATH.name
        self.ct = _create_controller(tiny_bids, workdir, subjects_dir, config_path)
        self.functions = json.loads(config_path.read_text(encoding="utf-8"))
        plugin_name = self.ct.get_plugin_from_function(next(iter(self.functions)))
        self.plugin = self.ct.plugins[plugin_name]
        self.viewer = NodeViewer(self.ct)
        self.producers: dict[str, list[str]] = defaultdict(list)
        for name in self.functions:
            meta = self.ct.get_function_meta(name)
            for port, port_meta in meta["outputs"].items():
                for alias in dict.fromkeys([port, *port_meta["accepted_ports"]]):
                    self.producers[alias].append(name)
        self.produced: dict[str, Any] = {}
        self.failed_producers: set[str] = set()
        self.running: set[str] = set()

    def audit(self, name: str) -> dict[str, str]:
        """Render and execute a node and return the result."""
        from audit_data import EXTERNAL, SKIPPED

        record = {"name": name, "render": "ok", "status": "passed", "detail": ""}
        try:
            node = self.viewer.add_function_node(name)
            self.app.processEvents()
            self.viewer.remove_node(node, force=True)
        except Exception as error:  # noqa: BLE001 - Reported
            record["render"] = _summary(error)
        if name in SKIPPED:
            record.update(status="skipped", detail=SKIPPED[name])
            return record
        if name in EXTERNAL:
            record.update(status="external", detail=EXTERNAL[name])
            return record
        try:
            self.run(name)
        except MissingInput as error:
            record.update(status="missing", detail=f"No value for {error}.")
        except DataError as error:
            record.update(status="data", detail=str(error))
        except Exception as error:  # noqa: BLE001 - Reported
            record.update(status="failed", detail=_summary(error))
        finally:
            self._close_figures()
        return record

    def _close_figures(self) -> None:
        import matplotlib.pyplot as plt

        plt.close("all")
        renderer = sys.modules.get("mne.viz.backends.renderer")
        if renderer is not None and renderer.backend is not None:
            renderer.close_all_3d_figures()
        for widget in self.app.topLevelWidgets():
            if widget is not self.viewer and widget.isVisible():
                widget.close()
        self.app.processEvents()

    def run(self, name: str, depth: int = 0) -> dict[str, Any]:
        """Execute a node like a generated pipeline and return its outputs."""
        from audit_data import node_values
        from mne_nodes.backend.io_registry import resolve_function_object

        meta = self.ct.get_function_meta(name)
        class_name = meta.get("class_name")
        method = name.rsplit(".", 1)[-1] if "." in name else None
        receiver_port = class_name.lower() if class_name else None
        receiver = None
        self.running.add(name)
        try:
            if method is not None and receiver_port in meta["inputs"]:
                receiver = self.instance(
                    meta["module_name"], class_name, method, name, depth
                )
            values = node_values(name, self.pool, receiver)
            kwargs = {}
            for port, port_meta in meta["inputs"].items():
                if port == receiver_port and method is not None or port in values:
                    continue
                optional = port_meta.get("optional", False)
                if optional and port not in SUPPLIED_OPTIONAL:
                    continue
                try:
                    kwargs[port] = self.value(
                        [port, *port_meta["accepted_ports"]], depth
                    )
                except MissingInput:
                    if not optional:
                        raise
        finally:
            self.running.discard(name)
        params = self.ct.func_parameters(name)
        kwargs = {port: _copy(value) for port, value in kwargs.items()}
        for key, value in values.items():
            params.pop(key, None)
            kwargs[key] = value
        if receiver is not None:
            function = getattr(_copy(receiver), method)
        else:
            function = resolve_function_object(meta, name, self.plugin)
        # The configuration's value of a required parameter is a placeholder of
        # its type, e.g. 0 for decim, which users have to set
        for parameter in _missing_parameters(function, kwargs):
            if parameter not in self.pool:
                raise MissingInput(f"parameter {parameter}")
            params[parameter] = _copy(self._pool_value(parameter))
        result = function(**{**params, **kwargs})
        outputs = list(meta["outputs"])
        if len(outputs) > 1:
            if not isinstance(result, (tuple, list)) or len(result) != len(outputs):
                raise OutputMismatch(
                    f"Expected {len(outputs)} values for {outputs}, got "
                    f"{type(result).__name__}"
                    + (
                        f" of {len(result)}"
                        if isinstance(result, (tuple, list))
                        else ""
                    )
                )
            return dict(zip(outputs, result))
        return {outputs[0]: result} if outputs else {}

    def _pool_value(self, name: str) -> Any:
        try:
            return self.pool.get(name)
        except Exception as error:  # noqa: BLE001 - Reported as data error
            raise DataError(f"Test data {name!r}: {_summary(error)}") from error

    def value(self, names: Sequence[str], depth: int) -> Any:
        """Return data for one of the accepted port names."""
        for name in names:
            if name in self.pool:
                return self._pool_value(name)
        for name in names:
            if name in self.produced:
                return self.produced[name]
        values = self._produce(names, depth)
        for name in names:
            if name in values:
                return values[name]
        raise MissingInput(names[0])

    def _produce(self, names: Sequence[str], depth: int) -> dict[str, Any]:
        """Run nodes producing one of the names and return their outputs."""
        from audit_data import SKIPPED

        if depth >= MAX_DEPTH:
            return {}
        candidates = dict.fromkeys(
            producer for name in names for producer in self.producers.get(name, [])
        )
        candidates = sorted(
            (
                producer
                for producer in candidates
                if producer not in self.running
                and producer not in self.failed_producers
                and producer not in SKIPPED
            ),
            key=lambda producer: (
                sum(
                    not port_meta["optional"]
                    for port_meta in self.ct.get_function_meta(producer)[
                        "inputs"
                    ].values()
                ),
                producer,
            ),
        )
        for producer in candidates[:MAX_PRODUCERS]:
            try:
                outputs = self.run(producer, depth + 1)
            except Exception:  # noqa: BLE001 - Try the next producer
                self.failed_producers.add(producer)
                continue
            meta = self.ct.get_function_meta(producer)
            values = {}
            for port, value in outputs.items():
                for alias in [port, *meta["outputs"][port]["accepted_ports"]]:
                    values.setdefault(alias, value)
                    self.produced.setdefault(alias, value)
            if any(name in values for name in names):
                return values
        return {}

    def instance(
        self, module_name: str, class_name: str, method: str, node: str, depth: int
    ) -> Any:
        """Return an instance of a class as receiver of a method.

        Estimators are fitted by their ``fit`` node, unless the method does not
        need a fitted estimator.
        """
        from audit_data import receiver_key

        cls = getattr(import_module(module_name), class_name)
        key = receiver_key(node) or self.pool.class_names.get(class_name.lower())
        if key is not None:
            # e.g. EpochsFIF for Epochs, which share a base class
            value = self._pool_value(key)
            if isinstance(value, cls) or hasattr(value, method):
                return value
        producers = []
        fit = f"{class_name}.fit"
        if method not in UNFITTED_METHODS and fit in self.functions:
            producers.append(fit)
        elif class_name in self.functions:
            producers.append(class_name)
        for producer in producers:
            if producer in self.running or depth >= MAX_DEPTH:
                continue
            try:
                outputs = self.run(producer, depth + 1)
            except MissingInput:
                raise
            except Exception as error:
                raise DataError(f"{producer}: {_summary(error)}") from error
            for value in outputs.values():
                if isinstance(value, cls):
                    return value
        for value in self.produced.values():
            if type(value) is cls:
                return value
        raise MissingInput(f"{class_name.lower()} (instance of {class_name})")


def _missing_parameters(function: Any, kwargs: dict) -> list[str]:
    """Return the required parameters without a value."""
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return []
    missing = []
    for parameter in signature.parameters.values():
        if (
            parameter.default is inspect.Parameter.empty
            and parameter.kind
            in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY)
            # The configuration's value of a required parameter is a placeholder
            # of its type, e.g. 0 for decim, which users have to set
            and parameter.name not in kwargs
        ):
            missing.append(parameter.name)
    return missing


def _emit(message: dict[str, Any]) -> None:
    print(MARKER + json.dumps(message), flush=True)


def _worker(names_file: Path, tiny_bids: Path, plugin_dir: Path) -> int:
    """Audit the nodes listed in a file and print a result line for each."""
    names = json.loads(names_file.read_text(encoding="utf-8"))
    workdir = Path(tempfile.mkdtemp(prefix="mne-functions-audit-"))
    os.chdir(workdir)
    import mne_nodes

    mne_nodes.gui_mode = False
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    auditor = NodeAuditor(tiny_bids, workdir, plugin_dir)
    for name in names:
        _emit({"start": name})
        _emit({"result": auditor.audit(name)})
    return 0


def _worker_env(settings_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    # The 3D backend of mne needs the native Qt platform with OpenGL, on Linux
    # without a display e.g. with xvfb-run. 3D figures are shown, since their
    # interactive features need a window.
    env.pop("QT_QPA_PLATFORM", None)
    env.pop("PYVISTA_OFF_SCREEN", None)
    env.update(
        MPLBACKEND="Agg",
        MNE_3D_BACKEND="pyvistaqt",
        MNENODES_SETTINGS_DIR=str(settings_dir),
        PYTHONUNBUFFERED="1",
        PYTHONIOENCODING="utf-8",
    )
    return env


def _read_lines(stream, queue: Queue) -> None:
    for line in iter(stream.readline, ""):
        queue.put(line)
    queue.put(None)


class WorkerRun:
    """A worker process auditing a list of nodes, restarted after failures."""

    def __init__(
        self, names: list[str], tiny_bids: Path, plugin_dir: Path, timeout: float
    ):
        self.remaining = list(names)
        self.tiny_bids = tiny_bids
        self.plugin_dir = plugin_dir
        self.timeout = timeout
        self.results: list[dict[str, str]] = []
        self.process: subprocess.Popen | None = None
        self.current: str | None = None
        self.started = 0.0
        self.output: list[str] = []
        self.startup_timeout = 300.0

    def start(self) -> None:
        directory = Path(tempfile.mkdtemp(prefix="mne-functions-audit-run-"))
        names_file = directory / "names.json"
        names_file.write_text(json.dumps(self.remaining), encoding="utf-8")
        self.process = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                str(names_file),
                "--tiny-bids",
                str(self.tiny_bids),
                "--plugin-dir",
                str(self.plugin_dir),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_worker_env(directory / "settings"),
        )
        self.queue: Queue = Queue()
        Thread(
            target=_read_lines, args=(self.process.stdout, self.queue), daemon=True
        ).start()
        self.current = None
        self.started = time.monotonic()
        self.output = []

    @property
    def done(self) -> bool:
        return not self.remaining

    def _fail_current(self, status: str, detail: str) -> None:
        name = self.current or self.remaining[0]
        output = "".join(self.output[-15:]).strip()
        self.results.append(
            {
                "name": name,
                "render": "unknown",
                "status": status,
                "detail": f"{detail}\n{output}" if output else detail,
            }
        )
        self.remaining.remove(name)

    def _restart(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=30)
        if self.remaining:
            self.start()

    def poll(self) -> int:
        """Handle the worker's output and return the number of finished nodes."""
        finished = 0
        while True:
            try:
                line = self.queue.get_nowait()
            except Empty:
                break
            if line is None:
                # The worker exited
                if self.remaining:
                    code = self.process.wait()
                    self._fail_current("crashed", f"Worker exited with {code}.")
                    finished += 1
                    self._restart()
                return finished
            if not line.startswith(MARKER):
                self.output.append(line)
                continue
            message = json.loads(line[len(MARKER) :])
            if "start" in message:
                self.current = message["start"]
                self.started = time.monotonic()
                self.output = []
            else:
                self.results.append(message["result"])
                self.remaining.remove(message["result"]["name"])
                self.current = None
                finished += 1
        limit = self.timeout if self.current else self.startup_timeout
        if self.remaining and time.monotonic() - self.started > limit:
            self._fail_current("timeout", f"No result after {limit:.0f} s.")
            finished += 1
            self._restart()
        return finished


def _run(
    names: list[str], tiny_bids: Path, plugin_dir: Path, workers: int, timeout: float
) -> list:
    from tqdm import tqdm

    runs = [
        WorkerRun(names[index::workers], tiny_bids, plugin_dir, timeout)
        for index in range(workers)
        if names[index::workers]
    ]
    for run in runs:
        run.start()
    with tqdm(total=len(names), desc="Nodes", unit="node", mininterval=10) as bar:
        while not all(run.done for run in runs):
            for run in runs:
                if not run.done:
                    bar.update(run.poll())
            time.sleep(0.2)
    for run in runs:
        if run.process is not None and run.process.poll() is None:
            run.process.wait(timeout=60)
    order = {name: index for index, name in enumerate(names)}
    return sorted(
        (result for run in runs for result in run.results),
        key=lambda result: order[result["name"]],
    )


DESCRIPTIONS = {
    "passed": "Executed without errors",
    "external": "Kept, needs external software and was tested manually",
    "failed": "Failed",
    "missing": "Not executed, no value for a required input or parameter",
    "data": "Not executed, test data could not be computed",
    "skipped": "Not executed",
    "timeout": "Timed out",
    "crashed": "Crashed the process",
}


def _cell(text: str, limit: int = 400) -> str:
    text = " ".join(text.split()).replace("|", "\\|")
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _render_markdown(
    results: list[dict[str, str]], generation: dict | None, timeout: float
) -> str:
    """Return the audit report, with the generation report if given."""
    passed = [result for result in results if _passed(result)]
    executed = sum(result["status"] == "passed" for result in passed)
    counts = Counter(result["status"] for result in results)
    render_failures = [
        result for result in results if result["render"] not in ("ok", "unknown")
    ]
    lines = [
        "# Audit of the mne-functions nodes",
        "",
        f"Generated on {datetime.now().date().isoformat()} with mne "
        f"{import_module('mne').__version__} by `tests/run_function_node_audit.py`.",
        "",
        "Every node is rendered in a node viewer and executed with its default "
        "parameters and inputs from the tiny_bids dataset of mne-nodes and its test "
        "derivatives (see `tests/audit_data.py`), with a timeout of "
        f"{timeout:.0f} s. Only the {executed} nodes that pass, and those that need "
        "external software and were tested manually, are in the configuration; "
        "the others are listed below until they are fixed.",
        "",
        "## Summary",
        "",
        "| Result | Nodes |",
        "| --- | ---: |",
        f"| Audited | {len(results)} |",
        f"| Kept in the configuration | {len(passed)} |",
        f"| Failed to render | {len(render_failures)} |",
    ]
    lines += [
        f"| {DESCRIPTIONS[status]} | {counts[status]} |"
        for status in STATUSES
        if counts[status]
    ]
    if render_failures:
        lines += ["", "## Failed to render", "", "| Node | Error |", "| --- | --- |"]
        lines += [
            f"| `{result['name']}` | {_cell(result['render'])} |"
            for result in render_failures
        ]
    for status in STATUSES[1:]:
        selected = [result for result in results if result["status"] == status]
        if not selected:
            continue
        lines += ["", f"## {DESCRIPTIONS[status]}", "", "| Node | Reason |"]
        lines += ["| --- | --- |"]
        lines += [
            f"| `{result['name']}` | {_cell(result['detail'])} |" for result in selected
        ]
    if generation is not None:
        lines += _render_generation(generation)
    return "\n".join(lines) + "\n"


def _render_generation(generation: dict) -> list[str]:
    """Return the report of the configuration generation as markdown lines."""
    lines = []
    if generation["skipped"]:
        lines += [
            "",
            "## Selected but not generated",
            "",
            "These API objects of the placeholders cannot be nodes.",
            "",
            "| Object | Reason |",
            "| --- | --- |",
        ]
        lines += [
            f"| `{name}` | {_cell(reason)} |"
            for name, reason in generation["skipped"].items()
        ]
    if generation["missing_types"]:
        lines += [
            "",
            "## Parameter types without a widget",
            "",
            "These documented types are not recognized; their parameters use a "
            "generic widget.",
            "",
            "| Type | Parameters |",
            "| --- | --- |",
        ]
        lines += [
            f"| `{_cell(type_name, 80)}` | {_cell(', '.join(names), 200)} |"
            for type_name, names in generation["missing_types"].items()
        ]
    if generation["aliases"]:
        lines += [
            "",
            "## Port aliases",
            "",
            "Port names that accept the data of a class, derived from the API.",
            "",
            "<details><summary>Aliases</summary>",
            "",
            "| Port | Aliases |",
            "| --- | --- |",
        ]
        lines += [
            f"| `{port}` | {_cell(', '.join(sorted(aliases)), 300)} |"
            for port, aliases in generation["aliases"].items()
        ]
        lines += ["", "</details>"]
    return lines


def _passed(result: dict[str, str]) -> bool:
    return result["render"] == "ok" and result["status"] in KEPT


def main(argv: Sequence[str] | None = None) -> int:
    """Generate the configuration, audit its nodes and write the results."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--functions", nargs="+", help="Audit only these nodes.")
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT,
        help="Report of an audit with --functions.",
    )
    parser.add_argument("--timeout", type=float, default=120, help="Seconds per node.")
    parser.add_argument(
        "--workers", type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2))
    )
    parser.add_argument(
        "--tiny-bids",
        type=Path,
        help="tests/tiny_bids of mne-nodes, by default of the installed checkout.",
    )
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--plugin-dir", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from audit_data import find_tiny_bids

    tiny_bids = args.tiny_bids or find_tiny_bids()
    if args.worker is not None:
        return _worker(args.worker, tiny_bids, args.plugin_dir)

    import mne

    from mne_nodes.backend.function_meta import compact_plugin_config
    from mne_nodes.backend.io import TypedJSONEncoder
    from mne_nodes.backend.mne_config import generate

    config, _, generation = generate(SCRIPT_PATH)
    config = compact_plugin_config(config)
    # Workers load the plugin with the complete configuration
    plugin_dir = Path(tempfile.mkdtemp(prefix="mne-functions-audit-plugin-"))
    shutil.copy(SCRIPT_PATH, plugin_dir / SCRIPT_PATH.name)
    (plugin_dir / CONFIG_PATH.name).write_text(
        json.dumps(config, indent=1, cls=TypedJSONEncoder), encoding="utf-8"
    )
    names = args.functions or sorted(config)
    unknown = sorted(set(names) - set(config))
    if unknown:
        parser.error(f"Not in the configuration: {', '.join(unknown)}")
    results = _run(names, tiny_bids, plugin_dir, args.workers, args.timeout)
    counts = Counter(result["status"] for result in results)
    print(", ".join(f"{status}: {counts[status]}" for status in STATUSES))
    if args.functions:
        args.report.write_text(
            _render_markdown(results, None, args.timeout), encoding="utf-8"
        )
        print(f"Wrote {args.report}")
        return 0 if all(_passed(result) for result in results) else 1
    passed = {result["name"] for result in results if _passed(result)}
    CONFIG_PATH.write_text(
        json.dumps(
            {name: meta for name, meta in config.items() if name in passed},
            indent=1,
            cls=TypedJSONEncoder,
        )
        + "\n",
        encoding="utf-8",
    )
    # The update workflow compares this with new mne releases
    (PACKAGE_DIR / "mne_version.txt").write_text(
        f"{mne.__version__}\n", encoding="utf-8"
    )
    AUDIT_PATH.write_text(
        _render_markdown(results, generation, args.timeout), encoding="utf-8"
    )
    print(f"Kept {len(passed)} of {len(results)} nodes, wrote {AUDIT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
