"""Build a patched copy of the currently installed Cherry Studio 2.2.3 app."""

import hashlib
import plistlib
from pathlib import Path
import re
import struct
import subprocess
import sys

from asar_patch import archive_paths, read_archive_assets, replace_archive
from coordination_backend import patch_coordination_backend
from coordination_ui import patch_coordination_ui
from settings import patch_settings
from work_mode import (
    patch_behavior,
    patch_executor_binding,
    patch_main,
    patch_model_menu,
    patch_session_profiles_main,
    patch_session_profiles_work,
    patch_work,
)

MAIN_ASSET = "out/main/main.js"
WORK_ASSET = "out/renderer/assets/useAgentChatRuntimeState-Bg-TNdFt.js"
MESSAGE_ASSET = "out/renderer/assets/imageActionBus-BZfNn9cr.js"
ORCHESTRATOR_MARKER = b"ai.agent.orchestrator.validate"
PATCHES = {
    MAIN_ASSET: patch_main,
    "node_modules/@cherrystudio/agent-behavior/dist/index.mjs": patch_behavior,
    "out/renderer/assets/ModelSelector-BoOOzhJJ.js": patch_model_menu,
    WORK_ASSET: patch_work,
}
UPDATES = {
    MAIN_ASSET: (patch_session_profiles_main, patch_executor_binding, patch_coordination_backend),
    WORK_ASSET: (patch_session_profiles_work,),
    "out/renderer/assets/ModelSettings-BQbDUQL7.js": (patch_settings,),
    MESSAGE_ASSET: (patch_coordination_ui,),
}
RENDERER_DIR = "out/renderer/assets/"
RENDERER_REFERENCES = (
    "reasoning-CynWLeRQ.js",
    "slider-C3PHXg7A.js",
    "tabs-BVgFzHUM.js",
    "DefaultModelSelector-DcAT7H8T.js",
    "EditDialogShared-C_dFqPG5.js",
    "ModelSpeedControl-tZ4-d5HT.js",
    "confirm-dialog-j648D4mp.js",
    "dialog-DY3mU1sa.js",
    "ipc-CO2BHiDX.js",
    "useModel-Ct57KwE2.js",
    "useProvider-DOxg3EoA.js",
)


def resolve_renderer_assets(archive):
    """Resolve the hashed names for the Work and Settings modules."""
    names = [name.removeprefix(RENDERER_DIR) for name in archive_paths(archive)
             if name.startswith(RENDERER_DIR)]
    references = (*RENDERER_REFERENCES, *(Path(name).name for name in PATCHES.keys() | UPDATES.keys()
                                         if name.startswith(RENDERER_DIR)))
    resolved = {}
    for reference in references:
        # Rollup appends an eight-character content hash to the module stem.
        stem = reference[:-11]
        pattern = re.compile(re.escape(stem) + r"[\w-]{8}\.js")
        matches = [name for name in names if pattern.fullmatch(name)]
        if len(matches) != 1:
            raise ValueError(f"Expected one renderer asset for {stem}, found {len(matches)}")
        resolved[reference] = matches[0]
    return resolved


def build_replacements(archive):
    main = read_archive_assets(archive, [MAIN_ASSET])[MAIN_ASSET]
    initial_patches = {} if ORCHESTRATOR_MARKER in main else PATCHES
    targets = dict.fromkeys((*initial_patches, *UPDATES))

    resolved = resolve_renderer_assets(archive)
    destination = {path: RENDERER_DIR + resolved[Path(path).name]
                   if path.startswith(RENDERER_DIR) else path for path in targets}
    assets = read_archive_assets(archive, (path for path in destination.values() if path != MAIN_ASSET))
    assets[MAIN_ASSET] = main
    replacements = {}
    for source, target in destination.items():
        chunk = assets[target].decode()
        is_renderer = source.startswith(RENDERER_DIR)
        if is_renderer:
            # Use canonical import names for stable anchors, then restore the
            # target build's actual import paths in the patched chunk.
            for reference, name in resolved.items():
                chunk = chunk.replace(f'"./{name}"', f'"./{reference}"')
        if source in initial_patches:
            chunk = initial_patches[source](chunk)
        for upgrade in UPDATES.get(source, ()):
            chunk = upgrade(chunk)
        if is_renderer:
            for reference, name in resolved.items():
                chunk = chunk.replace(f'"./{reference}"', f'"./{name}"')
        updated = chunk.encode()
        if updated != assets[target]:
            replacements[target] = updated
    return replacements


def build(source, staged_app):
    source, staged_app = source.resolve(), staged_app.resolve()
    if source == staged_app:
        raise ValueError("Supply a separate staging directory for the app")
    if staged_app.exists():
        raise ValueError("The staging path must be empty")
    info = plistlib.loads((source / "Contents/Info.plist").read_bytes())
    if info.get("CFBundleShortVersionString") != "2.2.3":
        raise ValueError("This patch was built for Cherry Studio 2.2.3")
    source_asar = source / "Contents/Resources/app.asar"
    replacements = build_replacements(source_asar)
    if not replacements:
        print("Orchestrator 已是最新，本机应用未改动。")
        return
    staged_app.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ditto", str(source), str(staged_app)], check=True)
    staged_asar = staged_app / "Contents/Resources/app.asar"
    replace_archive(source_asar, staged_asar, replacements)
    if read_archive_assets(staged_asar, replacements.keys()) != replacements:
        raise ValueError("Packaged assets differ from candidate patches")
    with staged_asar.open("rb") as handle:
        _, _, _, length = struct.unpack("<IIII", handle.read(16))
        header_digest = hashlib.sha256(handle.read(length)).hexdigest()
    info["ElectronAsarIntegrity"]["Resources/app.asar"]["hash"] = header_digest
    with (staged_app / "Contents/Info.plist").open("wb") as handle:
        plistlib.dump(info, handle)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(staged_app)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(staged_app)], check=True)
    print(f"Signed and verified {staged_app}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_app.py ORIGINAL_APP STAGED_APP")
    build(Path(sys.argv[1]), Path(sys.argv[2]))
