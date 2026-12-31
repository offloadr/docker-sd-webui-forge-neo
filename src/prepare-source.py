"""Exclude the OpenPose and PiDiNet implementations before copying Forge into the image."""

import ast
from pathlib import Path
import shutil
import sys


def remove_nodes(path, select):
    # Keep upstream formatting and comments outside the removed definitions.
    source = path.read_text()
    lines = source.splitlines(keepends=True)
    for first, last in reversed(list(select(ast.parse(source)))):
        del lines[first.lineno - 1:last.end_lineno]
    updated = "".join(lines)
    compile(updated, str(path), "exec")
    path.write_text(updated)


def wrappers(tree):
    names = {
        "OpenposeModel", "g_openpose_model", "model_pidinet", "pidinet",
        "pidinet_ts", "pidinet_safe", "scribble_pidinet", "unload_pidinet",
    }
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            name = node.name
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
        else:
            continue
        if name in names:
            names.remove(name)
            yield node, node
    if names:
        raise ValueError(f"Upstream preprocessor definitions changed: {sorted(names)}")


def registrations(tree):
    # Filter by implementation. DensePose shares the OpenPose category but
    # uses its own annotator and should remain available.
    (registry,) = [
        node.value for node in tree.body
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "legacy_preprocessors"
    ]
    excluded = set()
    for key, entry in zip(registry.keys, registry.values):
        fields = {k.value: v for k, v in zip(entry.keys, entry.values)}
        if fields["managed_model"].value in {"g_openpose_model", "model_pidinet"}:
            excluded.add(key.value)
            yield key, entry
    if excluded != {
        "animal_openpose", "dw_openpose_full", "openpose", "openpose_face",
        "openpose_faceonly", "openpose_full", "openpose_hand", "scribble_pidinet",
        "softedge_pidinet", "softedge_pidisafe", "t2ia_sketch_pidi",
    }:
        raise ValueError(f"Upstream preprocessor registrations changed: {sorted(excluded)}")


def prepare(root):
    builtin = root / "extensions-builtin"
    legacy = builtin / "forge_legacy_preprocessors"
    controlnet = builtin / "sd_forge_controlnet"
    for name in ("openpose", "pidinet"):
        shutil.rmtree(legacy / "annotator" / name)
    remove_nodes(legacy / "legacy_preprocessors/preprocessor.py", wrappers)
    remove_nodes(legacy / "legacy_preprocessors/preprocessor_compiled.py", registrations)

    # controlnet.patch removes the corresponding editor callbacks before warmup.
    (controlnet / "javascript/openpose_editor.js").unlink()
    (controlnet / "lib_controlnet/controlnet_ui/openpose_editor.py").unlink()


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
