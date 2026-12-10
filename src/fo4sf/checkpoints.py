"""Per-model checkpoints with content-verified generated dependencies.

Archive identity uses resolved path, size and nanosecond modification time.
Archives must be immutable during a run; replace/touch edited archives before
resuming. Small tools/templates and converter sources use content hashes.
"""
import hashlib
import json
import os
import struct
from pathlib import Path
import tempfile

from . import nif, sfnif


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def code_key(path, root):
    """A file's key in a checkpoint signature: its path inside the repository root (forward slashes) when it is in
    there, else its resolved absolute path. 2026-12-06 (owner: "Is it redoing things we don't need it to"): the key was
    the absolute path, so the same code built from another checkout or worktree (C:\\Users\\elija\\s2s-containers vs
    the main checkout) threw away every model checkpoint ("reused": 0, Riverwood's 400 models converted again)."""
    path, root = Path(path).resolve(), Path(root).resolve()
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def archive_identity(path):
    path = Path(path).resolve()
    stat = path.stat()
    return [str(path), stat.st_size, stat.st_mtime_ns]


def local_path(staging, relative):
    root = Path(staging).resolve()
    path = (root / relative.replace("\\", "/")).resolve()
    if not path.is_relative_to(root):
        raise ValueError("checkpoint output escapes staging")
    return path


def output_inventory(staging, result, prefix="fo4port"):
    """Follow generated NIF -> mesh/material -> texture dependencies."""
    models = ["meshes/" + result["out_name"] + ".nif"]
    if isinstance(result.get("spin"), dict):           # a turning part's own model (skyrimconvert._spin_model)
        models.append("meshes/" + result["spin"]["model"].replace("\\", "/"))
    paths, materials = set(models), set()
    for model_path in models:
        model = nif.parse(local_path(staging, model_path).read_bytes())
        for i, block in enumerate(model.blocks):
            if model.type_of(i) == "BSGeometry":
                for mesh in sfnif.parse_bsgeometry(block).meshes:
                    if mesh is not None:
                        paths.add("geometries/" + mesh.path.decode("latin-1").replace("\\", "/") + ".mesh")
        for value in model.strings:
            name = value.decode("latin-1").replace("\\", "/")
            if name.lower().startswith(f"materials/{prefix}/") and name.lower().endswith(".mat"):
                materials.add(name)
    paths.update(materials)

    def textures(value):
        if isinstance(value, dict):
            for child in value.values():
                textures(child)
        elif isinstance(value, list):
            for child in value:
                textures(child)
        elif isinstance(value, str):
            name = value.replace("\\", "/")
            if name.lower().startswith("data/"):
                name = name[5:]
            if name.lower().startswith(f"textures/{prefix}/") and name.lower().endswith(".dds"):
                paths.add(name)

    for name in materials:
        with local_path(staging, name).open(encoding="utf-8-sig") as f:
            textures(json.load(f))
    return {name: digest(local_path(staging, name)) for name in sorted(paths)}


def signature_matches(cached, current, migrations=()):
    """A checkpoint's signature still holds: equal to the current one, or equal but for the code files a migration
    names. A migration ({"dropped": [key], "changed": {key: [old digest, new digest]}}) says those files changed with no
    effect on what the conversion writes (code moved out of the signature, e.g. stairramp.py to a per-model key): a
    "changed" file must be at its old digest in the checkpoint and at its new one now, a "dropped" key gone from the
    current signature, and everything else equal (2026-12-10, owner: "I don't want to get stuck in a hours long
    process": the stair code leaving the signature threw away every model checkpoint once more)."""
    if cached == current:
        return True
    if not isinstance(cached, dict) or not isinstance(current, dict) or set(cached) != set(current):
        return False
    if any(cached[k] != current[k] for k in current if k != "content"):
        return False
    old, new = cached.get("content"), current.get("content")
    if not isinstance(old, dict) or not isinstance(new, dict):
        return False
    for m in migrations:
        dropped, changed = set(m.get("dropped", ())), m.get("changed", {})
        ok = True
        for k in set(old) | set(new):
            if k in dropped:
                ok = k not in new
            elif k in changed:
                ok = old.get(k) == changed[k][0] and new.get(k) == changed[k][1]
            else:
                ok = old.get(k) == new.get(k)
            if not ok:
                break
        if ok:
            return True
    return False


class Checkpoints:
    def __init__(self, staging, signature, prefix="fo4port", migrations=()):
        self.staging = Path(staging)
        self.signature = signature
        self.migrations = list(migrations)   # signature_matches: earlier signatures that still hold
        self.prefix = prefix                 # converter output folder (materials/<prefix>, textures/<prefix>)
        self.directory = self.staging / ".checkpoints"
        self.expected = {}

    def path(self, source):
        key = source.replace("\\", "/").lower()
        return self.directory / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def load(self, source):
        try:
            with self.path(source).open(encoding="utf-8") as f:
                cached = json.load(f)
            if not isinstance(cached, dict) or not isinstance(cached.get("outputs"), dict) or not isinstance(cached.get("result"), dict):
                return None
            if not signature_matches(cached["signature"], self.signature, self.migrations) or not cached["outputs"]:
                return None
            result = cached["result"]
            if not isinstance(result.get("out_name"), str) or not result["out_name"]:
                return None
            if any(type(result.get(field)) is not int or result[field] < 0
                   for field in ("shapes", "fallback_materials")):
                return None
            if output_inventory(self.staging, result, self.prefix) != cached["outputs"]:
                return None
            if result.get("ok") is not True:
                return None
            self.expected[source] = cached["outputs"]
            return cached["result"]
        except (OSError, ValueError, KeyError, TypeError, struct.error):
            return None

    def save(self, source, result):
        if result.get("ok") is not True or result.get("fallback_materials") or result.get("door_error"):
            self.path(source).unlink(missing_ok=True)
            return False  # Retry degraded/failing conversions rather than freezing a placeholder.
        try:
            outputs = output_inventory(self.staging, result, self.prefix)
        except (OSError, ValueError, KeyError, TypeError, struct.error):
            # The batch runner may continue after checkpoint I/O errors. Keep an
            # explicit failed expectation so it cannot publish an unverified build.
            self.expected[source] = None
            raise
        self.expected[source] = outputs
        self._write(source, result, outputs)
        return True

    def update(self, source, result):
        """Rewrite a checkpoint load() returned with this result and the current signature, keeping the outputs load()
        verified (no second pass over the model's files): a per-model key brought up to date."""
        outputs = self.expected.get(source)
        if not outputs or result.get("ok") is not True:
            return self.save(source, result)
        self._write(source, result, outputs)
        return True

    def _write(self, source, result, outputs):
        self.directory.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=self.directory, prefix=".pending-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"signature": self.signature, "result": result, "outputs": outputs}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, self.path(source))
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)
        return True

    def verify_batch(self):
        """Recheck expectations after all writes, including dependencies shared by models."""
        actual, errors = {}, []
        for source, outputs in self.expected.items():
            if not isinstance(outputs, dict):
                errors.append({"source": source, "output": "<dependency inventory unavailable>"})
                continue
            for relative, expected in outputs.items():
                path = local_path(self.staging, relative)
                if path not in actual:
                    try:
                        actual[path] = digest(path)
                    except OSError:
                        actual[path] = None
                if actual[path] != expected:
                    errors.append({"source": source, "output": relative})
        return errors
