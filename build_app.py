"""Build a patched copy of the currently installed Cherry Studio 2.2.3 app."""

import hashlib
import plistlib
from pathlib import Path
import re
import struct
import subprocess
import sys

from asar_patch import archive_paths, read_archive_assets, replace_archive
from settings import patch_settings
from work_mode import patch_main, patch_behavior, patch_work, patch_model_menu, patch_planner_prompt

MAIN_ASSET = "out/main/main.js"
PATCHES = {
    MAIN_ASSET: patch_main,
    "node_modules/@cherrystudio/agent-behavior/dist/index.mjs": patch_behavior,
    "out/renderer/assets/ModelSettings-BQbDUQL7.js": patch_settings,
    "out/renderer/assets/ModelSelector-BoOOzhJJ.js": patch_model_menu,
    "out/renderer/assets/useAgentChatRuntimeState-Bg-TNdFt.js": patch_work,
}
RENDERER_DIR = "out/renderer/assets/"
RENDERER_REFERENCES = (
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
    references = (*RENDERER_REFERENCES, *(Path(name).name for name in PATCHES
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
    if b"ai.agent.orchestrator.presets" in main:
        updated = patch_planner_prompt(main.decode()).encode()
        return {} if updated == main else {MAIN_ASSET: updated}

    resolved = resolve_renderer_assets(archive)
    destination = {path: RENDERER_DIR + resolved[Path(path).name]
                   if path.startswith(RENDERER_DIR) else path for path in PATCHES}
    assets = read_archive_assets(archive, (path for path in destination.values() if path != MAIN_ASSET))
    assets[MAIN_ASSET] = main
    replacements = {}
    for source, patch in PATCHES.items():
        target = destination[source]
        chunk = assets[target].decode()
        if source.startswith(RENDERER_DIR):
            # Use canonical import names for stable anchors, then restore the
            # target build's actual import paths in the patched chunk.
            for reference, name in resolved.items():
                chunk = chunk.replace(f'"./{name}"', f'"./{reference}"')
            chunk = patch(chunk)
            for reference, name in resolved.items():
                chunk = chunk.replace(f'"./{reference}"', f'"./{name}"')
        else:
            chunk = patch(chunk)
        replacements[target] = chunk.encode()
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
