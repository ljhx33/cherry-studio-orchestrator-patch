"""Add copy-ID actions to the existing Work and Chat menus."""

from pathlib import Path
import re

from asar_patch import archive_paths, read_archive_assets
from work_mode import replace_once


def add_copy_id(source, kind, argument, copy_body):
    registry = f"{kind}ActionRegistry"
    command = f"{kind}.copy.id"
    if f'id: "{command}"' in source:
        return source
    command_anchor = f'{registry}.registerCommand({{\n\tid: "{kind}.copy.image",'
    source = replace_once(source, command_anchor, f'''{registry}.registerCommand({{
	id: "{command}",
	availability: (context) => ({{ visible: !!({argument}) }}),
	run: async (context) => {{
		const id = {argument};
		if (!id) return;
{copy_body}
	}}
}});
''' + command_anchor)
    item_anchor = f'\t\t{{\n\t\t\tid: "{kind}.copy.image",'
    return replace_once(source, item_anchor, f'''		{{
			id: "{command}",
			commandId: "{command}",
			label: ({{ t }}) => t("chat.topics.copy.id", {{ defaultValue: "Session ID" }}),
			icon: () => /* @__PURE__ */ (0, import_jsx_runtime.jsx)(Copy, {{ size: 14 }}),
			order: 5,
			surface: "menu"
		}},
''' + item_anchor)


def build_session_id_replacements(archive):
    stems = ("useSessionMenuActions", "agents", "topicsHelpers", "zh-cn")
    paths = {}
    for path in archive_paths(archive):
        if not path.startswith("out/renderer/assets/"):
            continue
        for stem in stems:
            if re.fullmatch(re.escape(stem) + r"-[\w-]{8}\.js", Path(path).name):
                if stem in paths:
                    raise ValueError(f"Ambiguous session menu asset: {stem}")
                paths[stem] = path
    if paths.keys() != set(stems):
        raise ValueError("Missing session menu assets")
    original = read_archive_assets(archive, paths.values())
    chunks = {stem: original[path].decode() for stem, path in paths.items()}
    menu = add_copy_id(chunks["useSessionMenuActions"], "session",
                       "context.sessionId", "\t\tawait context.onCopySessionId(id);")
    chunks["useSessionMenuActions"] = menu.replace(
        "visible: hasCopyOption(context)", "visible: !!context.sessionId || hasCopyOption(context)")
    if "onCopySessionId: async" not in chunks["agents"]:
        anchor = "\t\tonCopyImage: () => sessionMenuActions.onCopyImage(session),"
        chunks["agents"] = replace_once(chunks["agents"], anchor, '''		sessionId: session.id,
		onCopySessionId: async (id) => {
			try {
				await navigator.clipboard.writeText(id);
				toast.success(t("message.copy.success"));
			} catch {
				toast.error(t("common.copy_failed"));
			}
		},
''' + anchor)
    chunks["topicsHelpers"] = add_copy_id(
        chunks["topicsHelpers"], "topic", "context.topic?.id", '''		try {
			await navigator.clipboard.writeText(id);
			toast.success(context.t("message.copy.success"));
		} catch {
			toast.error(context.t("common.copy_failed"));
		}''')
    if '"chat.topics.copy.id"' not in chunks["zh-cn"]:
        anchor = '\t"chat.topics.copy.title":'
        chunks["zh-cn"] = replace_once(chunks["zh-cn"], anchor,
                                      '\t"chat.topics.copy.id": "会话 ID",\n' + anchor)
    return {path: chunks[stem].encode() for stem, path in paths.items()
            if chunks[stem].encode() != original[path]}
