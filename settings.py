"""Patch the extracted Cherry Model Settings chunk with Orchestrator defaults.

This only transforms source text in memory. It never writes the app bundle or
the Cherry profile. Callers choose the output location.
"""

from hashlib import sha256

from profile_ui import IMPORTS as PROFILE_IMPORTS, PROFILE_EDITOR_SOURCE

IMPORT_ANCHOR = 'import { t as useDefaultModel } from "./useModel-Ct57KwE2.js";'
COMPONENT_ANCHOR = "var ModelSettings = ({"
GROUP_ANCHOR = 'children: [\n\t\t\t\t\t!compact &&'
COMPONENT_MARKER = "var OrchestratorModelSettings = () => {"
PREVIOUS_COMPONENT_HASH = "2f25140c870dec414811f9621c6b7dc2d2cf12a5ca43726d6ea9a50c0cccd96a"

COMPONENT = r'''var OrchestratorModelSettings = () => {
	const [selection, setSelection] = (0, import_react.useState)({});
	const [error, setError] = (0, import_react.useState)("");
	const [status, setStatus] = (0, import_react.useState)("loading");
	const pending = (0, import_react.useRef)(null);
	(0, import_react.useEffect)(() => {
		let current = true;
		ipcApi.request("ai.agent.orchestrator.defaults").then((value) => {
			if (current) setSelection(value);
		}).catch((cause) => {
			if (current) setError(String(cause.message || cause));
		}).finally(() => {
			if (current) setStatus("ready");
		});
		return () => { current = false; };
	}, []);
	const save = async (key, value) => {
		if (status === "loading") return;
		setSelection((current) => {
			const next = { ...current, [key]: value };
			if ((key === "planner" || key === "executor") && current[key] !== value) {
				delete next[key + "Reasoning"];
				delete next[key + "Speed"];
				delete next[key + "Fast"];
			}
			return next;
		});
		const change = { key, value };
		if (pending.current) {
			const latest = pending.current.at(-1);
			if (latest?.key === key) latest.value = value;
			else pending.current.push(change);
			return;
		}
		const queue = [change];
		pending.current = queue;
		let saved;
		setStatus("saving");
		setError("");
		try {
			while (queue.length) {
				const { key, value } = queue.shift();
				saved = await ipcApi.request("ai.agent.orchestrator.defaults.set", { key, id: value });
			}
		} catch (cause) {
			setError(String(cause.message || cause));
		} finally {
			pending.current = null;
			setSelection(saved ?? selection);
			setStatus("ready");
			if (saved) window.dispatchEvent(new Event("cherry:orchestrator:change"));
		}
	};
	return (0, import_jsx_runtime.jsxs)(SettingGroup, {
		className: "mb-5",
		children: [
			(0, import_jsx_runtime.jsx)(SettingTitle, { children: "Orchestrator 设置" }),
			(0, import_jsx_runtime.jsx)("p", { className: "text-sm text-muted-foreground", children: "设置工作页的默认组合。Orchestrator 负责规划与复核，执行器负责完成委派的任务。" }),
			error && (0, import_jsx_runtime.jsx)("p", { role: "alert", className: "text-sm text-destructive", children: error }),
			status !== "ready" && (0, import_jsx_runtime.jsx)("p", {
				role: "status", className: "text-sm text-muted-foreground",
				children: status === "loading" ? "正在读取配置…" : "正在保存配置…"
			}),
			(0, import_jsx_runtime.jsx)("fieldset", {
				className: "min-w-0", disabled: status === "loading",
				children: (0, import_jsx_runtime.jsx)(OrchestratorProfileFields, { profile: selection, onChange: save })
			})
		]
	});
};
'''


def patch_settings(source: str) -> str:
    """Return patched ModelSettings chunk source; safe to call repeatedly."""
    if COMPONENT_MARKER in source:
        if source.count(COMPONENT_MARKER) != 1:
            raise ValueError("Expected one Orchestrator settings component")
        prefix, _, rest = source.partition(COMPONENT_MARKER)
        body, anchor, suffix = rest.partition(COMPONENT_ANCHOR)
        previous = COMPONENT_MARKER + body
        updated = COMPONENT + "\n"
        if previous == updated:
            return source
        if not anchor or sha256(previous.encode()).hexdigest() != PREVIOUS_COMPONENT_HASH:
            raise ValueError("Unrecognized Orchestrator settings component")
        return prefix + updated + anchor + suffix
    if IMPORT_ANCHOR not in source or COMPONENT_ANCHOR not in source or GROUP_ANCHOR not in source:
        raise ValueError("Cherry ModelSettings anchors changed; source left unchanged")
    source = source.replace(
        IMPORT_ANCHOR,
        IMPORT_ANCHOR + '\n' + PROFILE_IMPORTS + '\nimport { n as ipcApi } from "./ipc-CO2BHiDX.js";',
        1,
    )
    source = source.replace(COMPONENT_ANCHOR, PROFILE_EDITOR_SOURCE + "\n" + COMPONENT + "\n" + COMPONENT_ANCHOR, 1)
    return source.replace(GROUP_ANCHOR, GROUP_ANCHOR.replace("!compact &&", "(0, import_jsx_runtime.jsx)(OrchestratorModelSettings, {}),\n\t\t\t\t\t!compact &&"), 1)
