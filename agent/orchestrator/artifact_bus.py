"""
ArtifactBus  -  cross-subgoal artifact store for Step 10.

After each subgoal completes, its result can deposit named artifacts
(paths, URLs, data blobs, entity lists) into the bus.
Subsequent subgoals retrieve these artifacts by name and inject them
into their execution params.

Design:
- Per-task artifact store keyed by artifact name.
- Producers declare artifacts via deposit(); consumers via retrieve().
- No persistence: artifacts live in-process for the task lifetime.
- Thread-safe for asyncio (single-thread event loop, no locks needed).
"""

from typing import Any, Dict, Optional


class ArtifactBus:
    """
    Stores named artifacts produced by subgoals, available for consumption by later subgoals.

    Artifact names follow a simple convention:
        <subgoal_index>.<key>     e.g. "0.path", "0.found_files", "1.url"

    But callers can use any string key they want.
    """

    def __init__(self) -> None:
        self._store: Dict[str, Any] = {}

    def deposit(self, key: str, value: Any) -> None:
        """Store an artifact under the given key."""
        self._store[key] = value

    def retrieve(self, key: str, default: Any = None) -> Any:
        """Retrieve an artifact by key. Returns default if not found."""
        return self._store.get(key, default)

    def retrieve_all(self) -> Dict[str, Any]:
        """Return a snapshot of all stored artifacts."""
        return dict(self._store)

    def has(self, key: str) -> bool:
        return key in self._store

    def clear(self) -> None:
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)

    def __repr__(self) -> str:
        return f"ArtifactBus(keys={list(self._store.keys())})"


def extract_artifacts_from_result(
    result: Dict[str, Any],
    subgoal_index: int,
    bus: ArtifactBus,
) -> None:
    """
    Extract useful artifacts from a subgoal result dict and deposit them
    into the artifact bus using namespaced keys.

    Recognized artifact patterns:
        result["path"]          → "N.path" and "last.path"
        result["paths"]         → "N.paths" and "last.paths"
        result["url"]           → "N.url" and "last.url"
        result["content"]       → "N.content" and "last.content"
        result["files"]         → "N.files" and "last.files"
        result["output"]        → "N.output" and "last.output"
        result["found_files"]   → "N.found_files" and "last.found_files"
        result["entities"]      → "N.entities" and "last.entities"
    """
    n = str(subgoal_index)
    known_keys = (
        "path", "paths", "url", "content", "files",
        "output", "found_files", "entities", "data",
        "filename", "downloaded_file", "source_url", "artifact_type", "size", "sha256",
    )
    for key in known_keys:
        if key in result and result[key] is not None:
            bus.deposit(f"{n}.{key}", result[key])
            bus.deposit(f"last.{key}", result[key])

    # If result is a download operation artifact
    if result.get("type") == "download" or result.get("artifact_type") == "downloaded_file":
        dl_path = result.get("path")
        if dl_path:
            bus.deposit(f"{n}.downloaded_file", dl_path)
            bus.deposit("last.downloaded_file", dl_path)
            bus.deposit(f"{n}.path", dl_path)
            bus.deposit("last.path", dl_path)
            bus.deposit(f"{n}.source", dl_path)
            bus.deposit("last.source", dl_path)

    # If result is a directory creation artifact
    if result.get("operation") in ("create_dir", "mkdir") or result.get("type") == "directory":
        dir_path = result.get("path")
        if dir_path:
            bus.deposit(f"{n}.directory", dir_path)
            bus.deposit("last.directory", dir_path)
            bus.deposit(f"{n}.path", dir_path)
            bus.deposit("last.path", dir_path)

    # If result contains a list of matches (e.g. from Filesystem search)
    if "matches" in result and isinstance(result["matches"], list) and result["matches"]:
        first = result["matches"][0]
        if isinstance(first, dict) and "path" in first:
            bus.deposit(f"{n}.path", first["path"])
            bus.deposit("last.path", first["path"])
            match_paths = [m["path"] for m in result["matches"] if isinstance(m, dict) and "path" in m]
            bus.deposit(f"{n}.paths", match_paths)
            bus.deposit("last.paths", match_paths)
            bus.deposit(f"{n}.found_files", match_paths)
            bus.deposit("last.found_files", match_paths)
        elif isinstance(first, str):
            bus.deposit(f"{n}.path", first)
            bus.deposit("last.path", first)


def inject_artifacts_into_params(
    params: Dict[str, Any],
    bus: ArtifactBus,
    subgoal_index: int,
) -> Dict[str, Any]:
    """
    Inject relevant artifacts from prior subgoals into the params of the current subgoal.

    Rules:
    - If params already has a non-None value for a key, do not overwrite unless resolving deictic reference.
    - Resolve references like 'file tadi' and 'folder tersebut'.
    """
    enriched = dict(params)

    # Resolve contextual string references
    file_reference_markers = {
        "file tadi", "yang tadi", "download tadi", "file barusan", "file-nya", "file",
        "file tersebut", "file itu", "dokumen tersebut", "dokumen tadi",
    }
    for k in ("path", "source", "src", "target", "file", "application"):
        if enriched.get(k) in file_reference_markers:
            if bus.has("last.path") and bus.retrieve("last.path"):
                enriched[k] = bus.retrieve("last.path")
            elif bus.has("last.downloaded_file") and bus.retrieve("last.downloaded_file"):
                enriched[k] = bus.retrieve("last.downloaded_file")

    folder_reference_markers = {"folder tersebut", "folder tadi", "ke situ", "di situ", "ke sana"}
    for k in ("destination", "dst", "target_dir", "path"):
        if enriched.get(k) in folder_reference_markers:
            if bus.has("last.directory"):
                enriched[k] = bus.retrieve("last.directory")
            elif bus.has("last.path"):
                enriched[k] = bus.retrieve("last.path")

    has_path = bool(enriched.get("path") or enriched.get("source") or enriched.get("src"))
    inject_map = {
        "downloaded_file": "last.downloaded_file",
        "files": "last.files",
        "found_files": "last.found_files",
        "url": "last.url",
        "content": "last.content",
        "output": "last.output",
        "entities": "last.entities",
    }
    if not has_path:
        inject_map["path"] = "last.path"
        inject_map["source"] = "last.source" if bus.has("last.source") else "last.path"
        inject_map["src"] = "last.source" if bus.has("last.source") else "last.path"

    for param_key, artifact_key in inject_map.items():
        if not enriched.get(param_key) and bus.has(artifact_key):
            enriched[param_key] = bus.retrieve(artifact_key)

    # If command argument list contains placeholders (e.g. '{path}') or is a bare python runner,
    # inject the last path artifact from bus
    if "command" in enriched and isinstance(enriched["command"], list) and bus.has("last.path"):
        last_path = str(bus.retrieve("last.path"))
        cmd = []
        replaced = False
        for token in enriched["command"]:
            if token in ("{path}", "{file}", "$path", "{source}", "{downloaded_file}"):
                cmd.append(last_path)
                replaced = True
            else:
                cmd.append(token)
        if not replaced and len(cmd) == 1 and cmd[0] in ("python", "python.exe", "python3", "python3.exe"):
            cmd.append(last_path)
        enriched["command"] = cmd

    return enriched
