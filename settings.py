"""Patch the extracted Cherry Model Settings chunk with Orchestrator defaults.

This only transforms source text in memory. It never writes the app bundle or
the Cherry profile. Callers choose the output location.
"""

from profile_ui import IMPORTS as PROFILE_IMPORTS, PROFILE_EDITOR_SOURCE

IMPORT_ANCHOR = 'import { t as useDefaultModel } from "./useModel-Ct57KwE2.js";'
COMPONENT_ANCHOR = "var ModelSettings = ({"
GROUP_ANCHOR = 'children: [\n\t\t\t\t\t!compact &&'

COMPONENT = r'''var OrchestratorModelSettings = () => {
	const [selection, setSelection] = (0, import_react.useState)({});
	const [error, setError] = (0, import_react.useState)("");
	const [saving, setSaving] = (0, import_react.useState)(false);
	(0, import_react.useEffect)(() => {
		let current = true;
		ipcApi.request("ai.agent.orchestrator.defaults").then((value) => {
			if (current) setSelection(value);
		}).catch((cause) => { if (current) setError(String(cause.message || cause)); });
		return () => { current = false; };
	}, []);
	const save = async (key, value) => {
		if (saving) return;
		setSaving(true);
		try {
			const next = await ipcApi.request("ai.agent.orchestrator.defaults.set", { key, id: value });
			setSelection(next);
			setError("");
			window.dispatchEvent(new Event("cherry:orchestrator:change"));
		} catch (cause) { setError(String(cause.message || cause)); }
		finally { setSaving(false); }
	};
	return (0, import_jsx_runtime.jsxs)(SettingGroup, {
		className: "mb-5",
		children: [
			(0, import_jsx_runtime.jsx)(SettingTitle, { children: "Orchestrator 设置" }),
			(0, import_jsx_runtime.jsx)("p", { className: "text-sm text-muted-foreground", children: "设置工作页的默认组合。Orchestrator 负责规划与复核，执行器负责完成委派的任务。" }),
			error && (0, import_jsx_runtime.jsx)("p", { role: "alert", className: "text-sm text-destructive", children: error }),
			(0, import_jsx_runtime.jsx)(OrchestratorProfileFields, { profile: selection, onChange: save })
		]
	});
};
'''


def patch_settings(source: str) -> str:
    """Return patched ModelSettings chunk source; safe to call repeatedly."""
    if "OrchestratorModelSettings" in source:
        return source
    if IMPORT_ANCHOR not in source or COMPONENT_ANCHOR not in source or GROUP_ANCHOR not in source:
        raise ValueError("Cherry ModelSettings anchors changed; source left unchanged")
    source = source.replace(
        IMPORT_ANCHOR,
        IMPORT_ANCHOR + '\n' + PROFILE_IMPORTS + '\nimport { n as ipcApi } from "./ipc-CO2BHiDX.js";',
        1,
    )
    source = source.replace(COMPONENT_ANCHOR, PROFILE_EDITOR_SOURCE + "\n" + COMPONENT + "\n" + COMPONENT_ANCHOR, 1)
    return source.replace(GROUP_ANCHOR, GROUP_ANCHOR.replace("!compact &&", "(0, import_jsx_runtime.jsx)(OrchestratorModelSettings, {}),\n\t\t\t\t\t!compact &&"), 1)
