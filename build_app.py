"""Build a patched copy of a supported Cherry Studio app."""

import argparse
import hashlib
import os
import plistlib
from pathlib import Path
import re
import struct
import subprocess

from asar_patch import archive_paths, read_archive_assets, replace_archive
from coordination_backend import patch_coordination_backend, patch_native_coordination_trace
from coordination_ui import patch_coordination_ui, patch_native_coordination_card
from message_speed import patch_native_speed, patch_speed_details, patch_speed_projection, patch_stream_speed
from pi_approval import patch_pi_approval_main, patch_pi_approval_stream
from planner_tools import patch_planner_tools
from session_id import build_session_id_replacements
from settings import patch_settings
from speed_backend import patch_speed_backend
from speed_ui import patch_role_speed_controls, patch_speed_assets
from work_mode import (
    replace_once,
    patch_behavior,
    patch_deleted_session_profiles,
    patch_executor_binding,
    patch_main,
    patch_model_menu,
    patch_native_profile_read,
    patch_native_work_model_selection,
    patch_native_work_top_bar,
    patch_native_turn_configuration,
    patch_planner_routing,
    patch_session_profiles_main,
    patch_session_profiles_work,
    patch_work,
)

NATIVE_VERSIONS = ("2.2.5", "2.2.6")
SUPPORTED_VERSIONS = ("2.2.3", *NATIVE_VERSIONS)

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
        if reference == "reasoning-CynWLeRQ.js" and len(matches) > 1:
            assets = read_archive_assets(archive, [RENDERER_DIR + name for name in matches])
            matches = [Path(path).name for path, data in assets.items()
                       if b"deriveThinkingOptions as t" in data]
        if reference == "EditDialogShared-C_dFqPG5.js" and not matches:
            candidates = [RENDERER_DIR + name for name in names
                          if re.fullmatch(r"(?:create|usePromptProcessor)-[\w-]{8}\.js", name)]
            assets = read_archive_assets(archive, candidates)
            matches = [Path(path).name for path, data in assets.items()
                       if b"useAgentModelFilter as H" in data]
            prompt_processor = [name for name in matches if name.startswith("usePromptProcessor-")]
            if prompt_processor:
                matches = prompt_processor
        if len(matches) != 1:
            raise ValueError(f"Expected one renderer asset for {stem}, found {len(matches)}")
        resolved[reference] = matches[0]
    return resolved


def build_orchestrator_replacements(archive, main):
    native_226 = b"CherryStudio@2.2.6" in main
    native_durable = native_226 or b"CherryStudio@2.2.5" in main
    if native_durable and b"cherry-orchestrator/native-durable-225" in main:
        return build_session_id_replacements(archive)
    if native_durable and ORCHESTRATOR_MARKER in main:
        raise ValueError("Unrecognized patched native Pi Durable build")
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
        if native_durable and source == MAIN_ASSET:
            # Canonicalize only the original route anchors shared with 2.2.3.
            for route in ('ai.agent.create', 'ai.agent.child.message'):
                chunk = chunk.replace(f'	"{route}": require_streamManager.', f'	"{route}": require_apiGateway.')
            chunk = patch_main(chunk, native_durable=True)
            chunk = patch_session_profiles_main(chunk)
            chunk = patch_executor_binding(chunk, native_durable=True)
            chunk = patch_coordination_backend(chunk)
            modules = {
                "require_apiGateway": {
                    "defineRoute": "require_streamManager", "createAgent": "require_streamManager",
                    "agentService": "require_registry$1" if native_226 else "require_streamManager",
                    "providerService": "require_ModelService",
                    "modelService": "require_ModelService", "isPiCompatibleModel": "require_AgentSessionContextService",
                    "agentSessionService": "require_AgentSessionContextService",
                    "agentSessionContextService": "require_AgentSessionContextService",
                    "readAgentSessionPath": "require_AgentSessionContextService",
                },
            }
            for old, symbols in modules.items():
                for name, new in symbols.items():
                    chunk = re.sub(rf"{old}\.{name}\b", f"{new}.{name}", chunk)
            chunk = chunk.replace("require_FileEntryService.sql", "require_fileRelations.sql")
            start = chunk.index("\nfunction cherryOrchestratorPath(name) {")
            end = chunk.index("\nvar PiDurableRuntimeConnection", start)
            chunk = chunk[:start] + chunk[start:end].replace("node_fs.default.", "node_fs.") + chunk[end:]
            chunk = chunk.replace(".agentSessionContextService.findChild(sessionId, toolCallId)",
                                  ".agentSessionContextService.childArchive(sessionId, toolCallId)")
            replacements[target] = (chunk + "\n// cherry-orchestrator/native-durable-225\n").encode()
            continue
        patch = initial_patches.get(source)
        if patch is patch_behavior:
            chunk = patch_behavior(chunk, preserve_background=native_226)
        elif patch:
            chunk = patch(chunk)
        for upgrade in UPDATES.get(source, ()):
            chunk = upgrade(chunk)
        if is_renderer:
            for reference, name in resolved.items():
                chunk = chunk.replace(f'"./{reference}"', f'"./{name}"')
            if resolved["EditDialogShared-C_dFqPG5.js"].startswith(("create-", "usePromptProcessor-")):
                chunk = chunk.replace("{ D as orcUseAgentModelFilter }", "{ H as orcUseAgentModelFilter }")
        updated = chunk.encode()
        if updated != assets[target]:
            replacements[target] = updated
    if native_durable:
        replacements.update(build_session_id_replacements(archive))
    return replacements


def patch_turn_snapshot(source):
    """Record the models chosen for this reply when Pi actually applies the mode."""
    if "function cherryRecordTurnMode(" in source:
        return source
    source = replace_once(source, "await connection.send({\n\t\t\tmessage: turn.userMessage,",
                          "await connection.send({\n\t\t\treplyId: turn.runId,\n\t\t\tmessage: turn.userMessage,")
    anchor = "                    root.orchestratorMode = active;"
    source = replace_once(source, anchor, anchor + "\n                    if (active && input.replyId) cherryRecordTurnMode(this.input.sessionId, input.replyId, active);")
    anchor = "function cherryOrchestratorTrace("
    return replace_once(source, anchor, """function cherryRecordTurnMode(sessionId, replyId, { planner, executor }) {
    try {
        const sql = require_fileRelations.sql;
        require_Application.application.get("DbService").withWriteTx((tx) => tx.run(sql`UPDATE agent_session_message
            SET message_snapshot = json_set(coalesce(message_snapshot, '{}'), '$.cherryOrchestratorMode',
                json_object('planner', ${planner}, 'executor', ${executor}))
            WHERE id = ${replyId} AND session_id = ${sessionId} AND role = 'assistant'`));
    } catch (error) {
        console.warn("Cherry Orchestrator could not record turn settings", error);
    }
}
""" + anchor)


def build_replacements(archive, *, with_orchestrator=True):
    main = read_archive_assets(archive, [MAIN_ASSET])[MAIN_ASSET]
    native_durable = any(f"CherryStudio@{version}".encode() in main for version in NATIVE_VERSIONS)
    if with_orchestrator:
        replacements = build_orchestrator_replacements(archive, main)
    else:
        if not native_durable or ORCHESTRATOR_MARKER in main:
            raise ValueError("Use a supported official Cherry Studio app to remove Orchestrator")
        replacements = build_session_id_replacements(archive)
    if not native_durable:
        return replacements

    paths = tuple(archive_paths(archive))

    def read(path):
        if path in replacements:
            return replacements[path]
        if path == MAIN_ASSET:
            return main
        return read_archive_assets(archive, [path])[path]

    if b"CherryStudio@2.2.5" in main:
        stream, = (path for path in paths if re.fullmatch(r"out/main/streamManager-[\w-]{8}\.js", path))
        for path, marker, patch in (
            (MAIN_ASSET, b'rtkRewrite(command, mode === "bypassPermissions")', patch_pi_approval_main),
            (stream, b'async function rtkRewrite(command, delegateApproval = false)', patch_pi_approval_stream),
        ):
            data = read(path)
            if marker not in data:
                replacements[path] = patch(data.decode()).encode()
    replacements.update(patch_speed_backend(paths, read))
    replacements.update(patch_speed_assets(paths, read))

    def speed_asset(scope, stem):
        path, = (path for path in paths if re.fullmatch(rf"{scope}{stem}-[\w-]{{8}}\.js", path))
        return path

    message_path = speed_asset(RENDERER_DIR, "imageActionBus")
    speed_control = Path(speed_asset(RENDERER_DIR, "ModelSpeedControl")).name
    for path, patch in (
        (MAIN_ASSET, patch_native_speed),
        (speed_asset("out/main/", "streamManager"), patch_stream_speed),
        (speed_asset(RENDERER_DIR, "useAgentSessionParts"), lambda source: patch_speed_projection(source, "agent")),
        (speed_asset(RENDERER_DIR, "messageListItem"), lambda source: patch_speed_projection(source, "list")),
        (speed_asset(RENDERER_DIR, "messageProjection"), lambda source: patch_speed_projection(source, "chat")),
        (message_path, lambda source: patch_speed_details(source, speed_control)),
    ):
        data = read(path)
        updated = patch(data.decode()).encode()
        if updated != data:
            replacements[path] = updated
    if not with_orchestrator:
        return replacements
    for stem, patch in (
        ("useAgentChatRuntimeState", lambda chunk: patch_native_work_model_selection(patch_role_speed_controls(chunk))),
        ("useAgentConversationBootstrap", patch_native_work_top_bar),
    ):
        path, = (path for path in paths if re.fullmatch(rf"{RENDERER_DIR}{stem}-[\w-]{{8}}\.js", path))
        data = read(path)
        updated = patch(data.decode()).encode()
        if updated != data:
            replacements[path] = updated
    for path, patch in ((MAIN_ASSET, patch_planner_routing), (MAIN_ASSET, patch_deleted_session_profiles),
                        (MAIN_ASSET, patch_native_turn_configuration), (MAIN_ASSET, patch_native_profile_read),
                        (MAIN_ASSET, lambda chunk: patch_planner_tools(chunk, preserve_background=b"CherryStudio@2.2.6" in main)),
                        (MAIN_ASSET, patch_turn_snapshot),
                        (MAIN_ASSET, patch_native_coordination_trace),
                        (message_path, patch_native_coordination_card)):
        data = read(path)
        updated = patch(data.decode()).encode()
        if updated != data:
            replacements[path] = updated
    if with_orchestrator:
        data = read(message_path)
        updated = patch_speed_details(data.decode(), speed_control).encode()
        if updated != data:
            replacements[message_path] = updated
    return replacements


def build(source, staged_app, *, with_orchestrator=True):
    source, staged_app = source.resolve(), staged_app.resolve()
    if source == staged_app:
        raise ValueError("Supply a separate staging directory for the app")
    if staged_app.exists():
        raise ValueError("The staging path must be empty")
    info = plistlib.loads((source / "Contents/Info.plist").read_bytes())
    if info.get("CFBundleShortVersionString") not in SUPPORTED_VERSIONS:
        raise ValueError("This patch was built for Cherry Studio 2.2.3, 2.2.5, and 2.2.6")
    source_asar = source / "Contents/Resources/app.asar"
    replacements = build_replacements(source_asar, with_orchestrator=with_orchestrator)
    if not replacements:
        print("Cherry Studio 补丁已齐备。")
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
    signing_tool = os.environ.get("CHERRY_SIGNING_TOOL")
    if signing_tool:
        subprocess.run(["/bin/bash", signing_tool, "sign", str(staged_app)], check=True)
    else:
        subprocess.run([
            "/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none",
            "--preserve-metadata=identifier,entitlements,flags,runtime", str(staged_app),
        ], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(staged_app)], check=True)
    print(f"Signed and verified {staged_app}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-orchestrator", action="store_true",
                        help="Apply session ID, speed, and version-specific fixes to an official app")
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.source, args.destination, with_orchestrator=not args.without_orchestrator)
