import re

"""Patch the Work composer and its Pi Durable runtime in Cherry Studio 2.2.3."""

from hashlib import sha256

from profile_ui import IMPORTS as PROFILE_IMPORTS, PROFILE_EDITOR_SOURCE


def replace_once(source, needle, replacement):
    count = source.count(needle)
    if count != 1:
        raise ValueError(f"Expected one insertion point, found {count}: {needle[:90]!r}")
    return source.replace(needle, replacement, 1)


WORK_CONTROL = r'''
// Orchestrator for the current Work conversation.
function WorkPlannerSpeedControl({ sessionId, agentType, locked, ...native }) {
    if (!sessionId || agentType !== "pi-durable") return (0, import_jsx_runtime.jsx)(ModelSpeedControl, native);
    return (0, import_jsx_runtime.jsx)(WorkSessionSpeedControl, { sessionId, locked, native }, sessionId);
}
function WorkSessionSpeedControl({ sessionId, locked, native }) {
    const [mode, setMode] = (0, import_react.useState)(undefined);
    (0, import_react.useEffect)(() => {
        let version = 0;
        const refresh = async () => {
            const requested = ++version;
            try {
                const current = await ipcApi.request("ai.agent.orchestrator.get", { sessionId });
                if (requested === version) setMode(current);
            } catch (error) {
                if (requested === version) toast.errorFromException(error);
            }
        };
        refresh();
        window.addEventListener("cherry:orchestrator:change", refresh);
        return () => {
            ++version;
            window.removeEventListener("cherry:orchestrator:change", refresh);
        };
    }, [sessionId]);
    if (mode === undefined) return null;
    if (mode?.planner !== native.model.id) return (0, import_jsx_runtime.jsx)(ModelSpeedControl, native);
    return (0, import_jsx_runtime.jsx)(WorkRolePopup, { mode, sessionId, locked, nativeModel: native.model, onSaved: setMode });
}
const WORK_EFFORT_LABELS = { default: "模型默认", none: "关闭", auto: "自动", minimal: "极低", low: "低", medium: "中", high: "高", xhigh: "超高", max: "最高", ultra: "极深" };
const WORK_TIER_LABELS = { standard: "标准", auto: "自动", fast: "快速", ultrafast: "极速", flex: "弹性" };
function WorkRoleDepth({ model, selected, disabled, save }) {
    const jsx = import_jsx_runtime.jsx;
    const labels = WORK_EFFORT_LABELS;
    const available = orcThinkingOptions(model) ?? [];
    const levels = Object.keys(labels).filter((value) => available.includes(value) && !["default", "none", "auto"].includes(value));
    const [preview, setPreview] = (0, import_react.useState)(null);
    if (available.length <= 1) return null;
    const selectedEffort = available.includes(selected) ? selected : "default";
    const effort = preview ?? selectedEffort;
    const defaultLevel = levels.indexOf(model.reasoning?.defaultEffort);
    const currentIndex = levels.includes(effort) ? levels.indexOf(effort) : Math.max(0, defaultLevel);
    const choices = available.filter((value) => levels.length < 2 || !levels.includes(value));
    if (levels.length > 1) choices.push("manual");
    const manualLevel = levels.includes(effort) ? effort : levels[currentIndex];
    return jsx("section", { className: "space-y-2", children: [
        jsx("div", { className: "flex items-center justify-between gap-2", children: [
            jsx("span", { className: "font-medium", children: "思考深度" }),
            jsx("span", { className: "text-muted-foreground", children: labels[effort] ?? effort })
        ] }),
        levels.length > 1 && jsx("div", { children: [
            jsx(OrcDepthSlider, {
                value: [currentIndex], min: 0, max: levels.length - 1, step: 1, size: "lg", disabled,
                getThumbAriaLabel: () => "思考深度", getThumbAriaValueText: (index) => labels[levels[index]],
                onValueChange: ([index]) => setPreview(levels[index]),
                onValueCommit: ([index]) => { save("Reasoning", levels[index]); setPreview(null); },
                className: "h-7"
            }),
            jsx("div", { className: "flex items-center justify-between text-muted-foreground", children: [
                jsx("span", { children: "浅 · 较快作答" }), jsx("span", { children: "深 · 更多推理" })
            ] })
        ] }),
        jsx("div", { className: "flex flex-wrap gap-1", children: choices.map((value) => jsx(Button, {
            size: "sm", variant: (value === effort || value === "manual" && levels.includes(effort)) ? "secondary" : "ghost", type: "button", disabled,
            "aria-pressed": value === effort || value === "manual" && levels.includes(effort),
            onClick: () => save("Reasoning", value === "manual" ? manualLevel : value),
            className: "h-6 px-2 text-xs", children: value === "manual" ? "手动" : labels[value] ?? value
        }, value)) })
    ] });
}
function WorkRoleSettings({ role, mode, nativeModel, disabled, save }) {
    const jsx = import_jsx_runtime.jsx;
    const { models = [] } = orcUseModels({ enabled: true }, { fetchEnabled: true });
    const modelId = mode[role];
    const model = nativeModel.id === modelId ? nativeModel : models.find((item) => item.id === modelId);
    const tiers = model?.requestControls?.serviceTier?.options ?? [];
    const tierLabels = WORK_TIER_LABELS;
    const selectedTier = model && resolveSupportedServiceTier(model, mode[role + "Speed"] ?? "standard");
    return jsx("div", { className: "space-y-3", children: [
        jsx("div", { className: "font-semibold", style: { overflowWrap: "anywhere" }, children: model?.name || modelId }),
        model && jsx(WorkRoleDepth, { model, selected: mode[role + "Reasoning"], disabled, save }, modelId),
        model?.supportsFastMode === true && jsx("div", {
            className: "flex items-center justify-between border-t pt-3", children: [
                jsx("span", { className: "font-medium", children: "加速" }),
                jsx("div", { className: "flex items-center gap-2", children: [
                    jsx("span", { className: "text-muted-foreground", children: mode[role + "Fast"] ? "已开启" : "已关闭" }),
                    jsx(Switch, { size: "sm", checked: mode[role + "Fast"] === true, disabled,
                        "aria-label": "加速", onCheckedChange: (value) => save("Fast", value) })
                ] })
            ]
        }),
        tiers.length > 0 && jsx("div", { className: "space-y-2 border-t pt-3", children: [
            jsx("span", { className: "font-medium", children: "服务档位" }),
            jsx("div", { className: "flex flex-wrap gap-1", children: tiers.map((tier) => jsx(Button, {
                size: "sm", variant: tier === selectedTier ? "secondary" : "ghost", type: "button",
                disabled, "aria-pressed": tier === selectedTier, onClick: () => save("Speed", tier),
                className: "h-7 px-2 text-xs", children: tierLabels[tier] ?? tier
            }, tier)) })
        ] }),
        (!model || (!orcThinkingOptions(model)?.length && !tiers.length && !model.supportsFastMode)) &&
            jsx("span", { className: "text-muted-foreground", children: model ? "此模型使用固定档位。" : "暂时无法读取此模型的档位。" })
    ] });
}
function WorkRolePopup({ mode, sessionId, locked, nativeModel, onSaved }) {
    const jsx = import_jsx_runtime.jsx;
    const [role, setRole] = (0, import_react.useState)("planner");
    const [saving, setSaving] = (0, import_react.useState)(false);
    const pending = (0, import_react.useRef)(false);
    const save = async (key, value) => {
        if (locked || pending.current) return;
        pending.current = true;
        setSaving(true);
        try {
            const saved = await ipcApi.request("ai.agent.orchestrator.roleControl", { sessionId, role, modelId: mode[role], key, value });
            onSaved(saved);
        } catch (error) {
            toast.errorFromException(error);
        } finally {
            pending.current = false;
            setSaving(false);
            window.dispatchEvent(new Event("cherry:orchestrator:change"));
        }
    };
    const plannerEfforts = orcThinkingOptions(nativeModel) ?? [];
    const effectiveEffort = resolveSupportedReasoningEffort(nativeModel, mode.plannerReasoning);
    const plannerTiers = nativeModel.requestControls?.serviceTier?.options ?? [];
    const effectiveTier = resolveSupportedServiceTier(nativeModel, mode.plannerSpeed ?? "standard");
    const summary = ["规划"];
    if (plannerEfforts.length > 1) summary.push(effectiveEffort === "default" ? "默认" : WORK_EFFORT_LABELS[effectiveEffort]);
    if (plannerTiers.length && (effectiveTier !== "standard" || plannerEfforts.length <= 1)) summary.push(WORK_TIER_LABELS[effectiveTier]);
    if (nativeModel.supportsFastMode && mode.plannerFast) summary.push("加速");
    if (summary.length === 1) summary.push("档位");
    return jsx(Popover, { onOpenChange: (open) => { if (open) setRole("planner"); }, children: [
        jsx(PopoverTrigger, { asChild: true, children: jsx(Button, {
            variant: "ghost", size: "sm", type: "button", className: "h-7 gap-1 rounded-md px-1.5 text-muted-foreground text-xs",
            "aria-label": "角色档位", title: "调整规划或执行器的档位", children: [
                jsx(Gauge, { size: 14 }), jsx("span", { className: "truncate", children: summary.join(" · ") }), jsx(ChevronDown, { size: 13 })
            ]
        }) }),
        jsx(PopoverContent, { side: "top", align: "end", sideOffset: 8, "aria-label": "角色档位",
            className: "w-72 overflow-y-auto rounded-lg p-3 text-xs shadow-xl",
            collisionPadding: 8, style: { maxHeight: "var(--radix-popover-content-available-height)", maxWidth: "calc(100vw - 16px)" },
            children: jsx(OrcRoleTabs, { value: role, onValueChange: setRole, className: "space-y-3", children: [
                jsx(OrcRoleTabsList, { "aria-label": "模型角色", className: "w-full", children:
                    ["planner", "executor"].map((value) => jsx(OrcRoleTab, {
                        value, disabled: saving, className: "flex-1", children: value === "planner" ? "规划" : "执行器"
                    }, value)) }),
                jsx(OrcRoleTabContent, { value: role, children: jsx(WorkRoleSettings, {
                    role, mode, nativeModel, save, disabled: locked || saving
                }, role) }, role)
            ] })
        })
    ] });
}
function WorkOrchestratorControl(props) {
    if (props.agent?.type !== "pi-durable" || !props.sessionId) return (0, import_jsx_runtime.jsxs)(import_jsx_runtime.Fragment, { children: [(0, import_jsx_runtime.jsx)(ModelControl, props), props.plainTier] });
    return (0, import_jsx_runtime.jsx)(WorkOrchestratorSession, props);
}
function WorkOrchestratorSession(props) {
    const { sessionId, model, canChangeModel } = props;
    const [active, setActive] = (0, import_react.useState)(null);
    const [defaults, setDefaults] = (0, import_react.useState)({});
    const [draft, setDraft] = (0, import_react.useState)(null);
    const [loaded, setLoaded] = (0, import_react.useState)(false);
    const [changing, setChanging] = (0, import_react.useState)(false);
    const { updateSession } = useUpdateSession();
    const { models = [] } = orcUseModels({ enabled: true }, { fetchEnabled: true });
    (0, import_react.useEffect)(() => {
        let version = 0;
        const refresh = async () => {
            const requested = ++version;
            try {
                const [mode, defaultProfile] = await Promise.all([
                    ipcApi.request("ai.agent.orchestrator.get", { sessionId }),
                    ipcApi.request("ai.agent.orchestrator.defaults")
                ]);
                if (requested !== version) return;
                setActive(mode);
                setDefaults(defaultProfile);
                setLoaded(true);
            } catch (error) {
                if (requested === version) toast.errorFromException(error);
            }
        };
        refresh();
        window.addEventListener("cherry:orchestrator:change", refresh);
        return () => {
            ++version;
            window.removeEventListener("cherry:orchestrator:change", refresh);
        };
    }, [sessionId]);
    const enabled = Boolean(active && active.planner === model?.id);
    const clearMode = async () => {
        await ipcApi.request("ai.agent.orchestrator.set", { sessionId, mode: null });
        setActive(null);
        setDraft(null);
    };
    const selectPlainModel = async (nextModel) => {
        if (changing || !canChangeModel || !nextModel) return;
        setChanging(true);
        try {
            if (!await props.onModelSelect(nextModel)) return;
            if (active || await ipcApi.request("ai.agent.orchestrator.get", { sessionId })) {
                await clearMode();
                window.dispatchEvent(new Event("cherry:orchestrator:change"));
            }
        } catch (error) {
            toast.errorFromException(error);
        } finally {
            setChanging(false);
        }
    };
    const apply = async (profile) => {
        if (changing || !canChangeModel) return;
        setChanging(true);
        try {
            if (!profile) {
                if (active?.previous && active.previous !== model?.id) {
                    if (!await updateSession({ id: sessionId, model: active.previous }, { showSuccessToast: false })) return;
                }
                await clearMode();
            } else {
                if (!profile.planner || !profile.executor) {
                    setDraft(profile);
                    return;
                }
                const mode = { ...profile, previous: enabled ? active.previous : model?.id ?? null };
                await ipcApi.request("ai.agent.orchestrator.validate", { sessionId, mode });
                if (mode.planner !== model?.id) {
                    if (!await updateSession({ id: sessionId, model: mode.planner }, { showSuccessToast: false })) return;
                }
                await ipcApi.request("ai.agent.orchestrator.set", { sessionId, mode });
                setActive(mode);
                setDraft(null);
            }
            window.dispatchEvent(new Event("cherry:orchestrator:change"));
        } catch (error) {
            toast.errorFromException(error);
        } finally {
            setChanging(false);
        }
    };
    const modelName = (id) => models.find((item) => item.id === id)?.name;
    const effortLabels = { none: "关闭思考", auto: "自动思考", minimal: "极低思考", low: "低思考", medium: "中思考", high: "高思考", xhigh: "超高思考", max: "最高思考", ultra: "极深思考" };
    const tierLabels = { auto: "自动速度", fast: "快速", flex: "弹性", ultrafast: "极速" };
    const roleLabel = (profile, role) => {
        const name = modelName(profile[role]);
        if (!name) return "";
        const effort = effortLabels[profile[role + "Reasoning"]];
        const tier = tierLabels[profile[role + "Speed"]];
        const speed = profile[role + "Fast"] ? "加速" : "";
        return [name, effort, tier, speed].filter(Boolean).join(" · ");
    };
    const namePair = (profile) => [roleLabel(profile, "planner"), roleLabel(profile, "executor")].filter(Boolean).join(" + ");
    const defaultLabel = namePair(defaults);
    const activeLabel = enabled ? namePair(active) : "";
    const actions = [
        { label: defaultLabel ? "默认 · " + defaultLabel : "使用默认组合", onClick: () => apply(defaults) },
        { label: "自定义本次对话", onClick: () => setDraft({ ...(enabled ? active : defaults) }) },
        ...(enabled ? [{ label: "切回单模型", onClick: () => apply(null) }] : [])
    ];
    const selector = (0, import_jsx_runtime.jsx)(ModelControl, {
        ...props,
        onModelSelect: selectPlainModel,
        orchestratorActive: enabled,
        orchestratorAction: {
            label: activeLabel ? "Orchestrator · " + activeLabel : "Orchestrator",
            disabled: !loaded || changing || !canChangeModel,
            choices: actions
        }
    });
    return (0, import_jsx_runtime.jsxs)(import_jsx_runtime.Fragment, {
        children: [
            selector,
            loaded && !enabled && props.plainTier,
            draft && (0, import_jsx_runtime.jsx)(OrcDialog, {
                open: true,
                onOpenChange: (open) => { if (!open && !changing) setDraft(null); },
                children: (0, import_jsx_runtime.jsxs)(OrcDialogContent, {
                    className: "sm:max-w-lg",
                    children: [
                        (0, import_jsx_runtime.jsx)(OrcDialogTitle, { children: "本次对话的 Orchestrator" }),
                        (0, import_jsx_runtime.jsx)(OrcDialogDescription, { children: "为本次对话选择两个模型及各自的档位。" }),
                        (0, import_jsx_runtime.jsx)(OrchestratorProfileFields, {
                            profile: draft,
                            onChange: (key, value) => setDraft((current) => {
                                const next = { ...current, [key]: value };
                                if ((key === "planner" || key === "executor") && current[key] !== value) {
                                    delete next[key + "Speed"];
                                    delete next[key + "Reasoning"];
                                    delete next[key + "Fast"];
                                }
                                return next;
                            })
                        }),
                        (0, import_jsx_runtime.jsxs)("div", {
                            className: "flex justify-end gap-2",
                            children: [
                                (0, import_jsx_runtime.jsx)(Button, { variant: "ghost", onClick: () => setDraft(null), disabled: changing, children: "取消" }),
                                (0, import_jsx_runtime.jsx)(Button, { onClick: () => apply(draft), disabled: changing || !draft.planner || !draft.executor, children: "使用此组合" })
                            ]
                        })
                    ]
                })
            })
        ]
    });
}
'''


def _patch_model_select_result(source):
    start = '\tconst handleModelSelect = (0, import_react.useCallback)(async (nextModel) => {\n'
    end = '\n\t}, ['
    if source.count(start) != 1:
        raise ValueError("Expected one Work model selection callback")
    prefix, _, rest = source.partition(start)
    callback, closing, suffix = rest.partition(end)
    if not closing:
        raise ValueError("Cannot locate the end of the Work model selection callback")
    guard = '\t\tif (!agent || !canChangeModel || !nextModel || nextModel.id === model?.id) return;'
    new_guard = '\t\tif (!agent || !canChangeModel || !nextModel) return false;\n\t\tif (nextModel.id === model?.id) return true;'
    failure = '\t\t\treturn;\n\t\t}\n\t\tif (pendingReasoningEdit'
    new_failure = failure.replace('return;', 'return false;')
    success = '\t\tsetReasoningOverride((current) => current?.agentId === agent.id && current.version === version ? null : current);'
    new_success = success + '\n\t\treturn true;'
    if all(part in callback for part in (new_guard, new_failure, new_success)):
        return source
    callback = replace_once(callback, guard, new_guard)
    callback = replace_once(callback, failure, new_failure)
    callback = replace_once(callback, success, new_success)
    return prefix + start + callback + closing + suffix


def patch_work(source):
    import_anchor = 'import { t as ConfirmDialog } from "./confirm-dialog-j648D4mp.js";'
    source = replace_once(source, import_anchor, import_anchor + '\n' + PROFILE_IMPORTS + '\nimport { i as OrcDialogDescription, r as OrcDialogContent, s as OrcDialogTitle, t as OrcDialog } from "./dialog-DY3mU1sa.js";')
    source = replace_once(source, "function AgentConversationControls(props) {", PROFILE_EDITOR_SOURCE + "\n" + WORK_CONTROL + "\nfunction AgentConversationControls(props) {")
    needle = '(0, import_jsx_runtime.jsx)(ModelControl, { ...props }),'
    source = replace_once(source, needle, '(0, import_jsx_runtime.jsx)(WorkOrchestratorControl, { ...props, key: props.sessionId }),')
    source = replace_once(source, 'onModelSelect, modelFilter }) {', 'onModelSelect, modelFilter, orchestratorActive, orchestratorAction }) {')
    source = replace_once(source, 'const modelLabel = model ?', 'const modelLabel = orchestratorActive ? `Orchestrator · ${model.name}` : model ?')
    source = replace_once(source, 'onSelect: onModelSelect,', 'onSelect: onModelSelect,\n\t\tcherryOrchestratorAction: orchestratorAction,')
    return _patch_model_select_result(source)


def patch_model_menu(source):
    anchor = 'const listboxId = (0, import_react.useId)();'
    source = replace_once(source, anchor, anchor + '\n\tconst [orchestratorOpen, setOrchestratorOpen] = (0, import_react.useState)(false);')
    anchor = 'if (!open) setRecoveryProviderId(void 0);'
    source = replace_once(source, anchor, anchor + '\n\t\tif (!open) setOrchestratorOpen(false);')
    needle = 'bottomAction: bottomActions,'
    return replace_once(source, needle, r'''bottomAction: props.cherryOrchestratorAction ? [{
            label: props.cherryOrchestratorAction.label + (orchestratorOpen ? " ▾" : " ▸"),
            icon: (0, import_jsx_runtime.jsx)(Settings2, { className: "size-3.5" }),
            onClick: () => {
                if (props.cherryOrchestratorAction.disabled) return;
                setOrchestratorOpen((visible) => !visible);
            }
        }, ...(orchestratorOpen ? props.cherryOrchestratorAction.choices.map((choice) => ({
            ...choice,
            onClick: () => {
                if (props.cherryOrchestratorAction.disabled) return;
                setOpen(false);
                choice.onClick();
            }
        })) : []), ...bottomActions] : bottomActions,''')


def patch_native_work_model_selection(source):
    # Reapply these small upgrades to existing 2.2.5 installations as well.
    if 'children: "重新读取档位"' not in source:
        source = replace_once(source, '''if (requested === version) setMode(current);
            } catch (error) {
                if (requested === version) toast.errorFromException(error);''', '''if (requested === version) setMode(current);
            } catch (error) {
                if (requested !== version) return;
                setMode(false);
                toast.errorFromException(error);''')
        source = replace_once(source, '    if (mode === undefined) return null;', '''    if (mode === undefined) return null;
    if (mode === false) return (0, import_jsx_runtime.jsx)(Button, {
        type: "button", size: "sm", variant: "ghost",
        onClick: () => window.dispatchEvent(new Event("cherry:orchestrator:change")),
        children: "重新读取档位"
    });''')
    if 'label: "重新读取模型组合"' not in source:
        source = replace_once(source, '''setLoaded(true);
            } catch (error) {
                if (requested === version) toast.errorFromException(error);''', '''setLoaded(true);
            } catch (error) {
                if (requested !== version) return;
                setLoaded(null);
                toast.errorFromException(error);''')
        source = replace_once(source, '''disabled: !loaded || changing || !canChangeModel,
            choices: actions''', '''disabled: loaded === false || changing || !canChangeModel,
            choices: loaded === null ? [{
                label: "重新读取模型组合",
                onClick: () => window.dispatchEvent(new Event("cherry:orchestrator:change"))
            }] : actions''')
    if 'const canRestorePrevious =' not in source:
        selector = 'const { models = [] } = orcUseModels({ enabled: true }, { fetchEnabled: true });'
        source = replace_once(source, 'const { updateSession } = useUpdateSession();\n    ' + selector,
                              'const { updateSession } = useUpdateSession();\n    ' +
                              selector.replace('models = []', 'models = [], isLoading: modelsLoading, error: modelsError'))
        source = replace_once(source, 'if (active?.previous && active.previous !== model?.id) {',
                              '''const canRestorePrevious = modelsLoading || modelsError || models.some((item) => item.id === active?.previous);
                if (active?.previous && active.previous !== model?.id && canRestorePrevious) {''')
    if 'const afterModelChange = async () =>' in source:
        return source
    return replace_once(source, '''            if (!await props.onModelSelect(nextModel)) return;
            if (active || await ipcApi.request("ai.agent.orchestrator.get", { sessionId })) {
                await clearMode();
                window.dispatchEvent(new Event("cherry:orchestrator:change"));
            }''', '''            const afterModelChange = async () => {
                try {
                    if (active || await ipcApi.request("ai.agent.orchestrator.get", { sessionId })) {
                        await clearMode();
                        window.dispatchEvent(new Event("cherry:orchestrator:change"));
                    }
                } catch (error) {
                    toast.errorFromException(error);
                }
            };
            if (await props.onModelSelect(nextModel, afterModelChange) === true) await afterModelChange();''')


def patch_native_work_top_bar_226(source):
    signature = 'async (nextModel, updateAgentDefault = false, afterModelChange) => {'
    if signature in source:
        return source
    source = replace_once(source, '\t\t\t\tagent: activeAgent,\n\t\t\t\tlocalSessionId: sessionSnapshot.id,',
                          '\t\t\t\tagent: activeAgent,\n\t\t\t\tsessionId: sessionSnapshot.id,\n\t\t\t\tlocalSessionId: sessionSnapshot.id,')
    source = replace_once(source, 'async (nextModel, updateAgentDefault = false) => {', signature)
    source = replace_once(source, 'if (!sessionSnapshot || !activeAgent || !nextModel || nextModel.id === activeModel?.id) return;',
                          """if (!sessionSnapshot || !activeAgent || !nextModel) return;
		if (nextModel.id === activeModel?.id) {
			await afterModelChange?.();
			return;
		}""")
    source = replace_once(source, 'model: nextModel,\n\t\t\tupdateAgentDefault', 'model: nextModel,\n\t\t\tupdateAgentDefault,\n\t\t\tafterModelChange')
    source = replace_once(source, 'await applyModelSwitch(target);',
                          'if (await applyModelSwitch(target)) await target.afterModelChange?.();')
    source = replace_once(source,
                          'onModelSelect: (model) => handleAgentModelChange(model, true),',
                          'onModelSelect: (model, afterModelChange) => handleAgentModelChange(model, true, afterModelChange),')
    return replace_once(source,
                        'if (await applyModelSwitch(modelSwitchTarget) && skipModelSwitchConfirmation) setSkipModelSwitchConfirmationsForAppRun(true);',
                        """if (await applyModelSwitch(modelSwitchTarget)) {
					if (skipModelSwitchConfirmation) setSkipModelSwitchConfirmationsForAppRun(true);
					await modelSwitchTarget.afterModelChange?.();
				}""")


def patch_native_work_top_bar(source):
    if 'async (nextModel, updateAgentDefault = false' in source:
        return patch_native_work_top_bar_226(source)
    signature = 'const handleAgentModelChange = (0, import_react.useCallback)(async (nextModel, afterModelChange) => {'
    if signature in source:
        return source
    source = replace_once(source, '\t\t\t\tagent: activeAgent,\n\t\t\t\tlocalSessionId: sessionSnapshot.id,',
                          '\t\t\t\tagent: activeAgent,\n\t\t\t\tsessionId: sessionSnapshot.id,\n\t\t\t\tlocalSessionId: sessionSnapshot.id,')
    source = replace_once(source, '''const handleAgentModelChange = (0, import_react.useCallback)(async (nextModel) => {
		if (!sessionSnapshot || !nextModel || nextModel.id === activeModel?.id) return;''', signature + '''
		if (!sessionSnapshot || !nextModel) return;
		if (nextModel.id === activeModel?.id) {
			await afterModelChange?.();
			return;
		}''')
    source = replace_once(source, '\t\t\t\tmodel: nextModel\n\t\t\t});',
                          '\t\t\t\tmodel: nextModel,\n\t\t\t\tafterModelChange\n\t\t\t});')
    source = replace_once(source, '''		await updateSession({
			id: sessionSnapshot.id,
			model: nextModel.id
		}, { showSuccessToast: false });''', '''		if (await updateSession({
			id: sessionSnapshot.id,
			model: nextModel.id
		}, { showSuccessToast: false })) await afterModelChange?.();''')
    return replace_once(source, '''				}, { showSuccessToast: false }) && skipModelSwitchConfirmation) setSkipModelSwitchConfirmationsForAppRun(true);''', '''				}, { showSuccessToast: false })) {
					if (skipModelSwitchConfirmation) setSkipModelSwitchConfirmationsForAppRun(true);
					await modelSwitchTarget.afterModelChange?.();
				}''')


MODE_HELPERS = r'''
function cherryOrchestratorPath(name) {
    return require_Application.application.getPath("app.userdata", name);
}
function cherryOrchestratorState() {
    try {
        const state = JSON.parse(node_fs.default.readFileSync(cherryOrchestratorPath("orchestrator.json"), "utf8"));
        delete state.recent;
        return state;
    } catch (error) {
        if (error.code !== "ENOENT") throw error;
        const legacy = cherryOrchestratorPath("cache.json");
        const cache = node_fs.default.existsSync(legacy) ? JSON.parse(node_fs.default.readFileSync(legacy, "utf8")) : {};
        return { defaults: cache["agent.orchestrator.defaults"] ?? {}, sessions: cache["agent.orchestrator.sessions"] ?? {} };
    }
}
function cherryOrchestratorSave(state) {
    const destination = cherryOrchestratorPath("orchestrator.json");
    const staged = destination + ".tmp";
    node_fs.default.writeFileSync(staged, JSON.stringify(state, null, 2) + "\n", { mode: 0o600 });
    node_fs.default.renameSync(staged, destination);
}
function cherryOrchestratorMode(sessionId) {
    const { sessions } = cherryOrchestratorState();
    return Object.hasOwn(sessions, sessionId) ? sessions[sessionId] : null;
}
function cherryOrchestratorCheckModel(id) {
    const parsed = require_model.parseUniqueModelId(id);
    const provider = require_apiGateway.providerService.getByProviderId(parsed.providerId);
    const model = require_apiGateway.modelService.getByKey(parsed.providerId, parsed.modelId);
    if (!provider?.isEnabled || !model?.isEnabled || !require_apiGateway.isPiCompatibleModel(provider, model)
        || !model.capabilities.includes(require_model.MODEL_CAPABILITY.FUNCTION_CALL)) {
        throw new Error("Orchestrator 模型不可用或不支持工作页工具：" + id);
    }
}
function cherryOrchestratorValidate(sessionId, mode) {
    const session = require_apiGateway.agentSessionService.getById(sessionId);
    const agent = session?.agentId ? require_apiGateway.agentService.getAgent(session.agentId) : null;
    if (mode && (agent?.type !== "pi-durable" || agent.disabledTools?.some((id) => normalizePiDisabledToolId(id) === "subagent"))) {
        throw new Error("Orchestrator 需要支持原生子任务的 Pi Durable 会话。");
    }
    if (require_Application.application.get("AgentSessionRuntimeService").isSessionBusy(sessionId)) {
        throw new Error("请等当前任务结束后再切换 Orchestrator。");
    }
    if (mode) {
        cherryOrchestratorCheckModel(mode.planner);
        cherryOrchestratorCheckModel(mode.executor);
    }
}
function cherryOrchestratorSet({ sessionId, mode }) {
    cherryOrchestratorValidate(sessionId, mode);
    const state = cherryOrchestratorState();
    const { sessions } = state;
    if (mode) sessions[sessionId] = mode;
    else delete sessions[sessionId];
    cherryOrchestratorSave(state);
    return mode;
}
function cherryOrchestratorRequestControls(input, mode, role) {
    if (!mode) return input;
    return {
        ...input,
        reasoningEffort: mode[role + "Reasoning"] ?? "default",
        serviceTier: mode[role + "Speed"] ?? "standard",
        fastMode: mode[role + "Fast"] === true
    };
}
const CHERRY_ORCHESTRATOR_INSTRUCTIONS = [
    "You are the planner and final reviewer. Handle quick questions, small edits and work requiring tightly shared context yourself. Honor the user's delegation preference. Decide within your normal turn without a separate classification step.",
    "Delegate when a substantial piece has a clear handoff and a useful result you can verify, including a standalone implementation, an independent text draft, or evidence gathering. Skip duplicate reviews and trivial handoffs. If delegation is unavailable or fails, do what you can yourself.",
    "Use the native subagent tool. Pass the goal, relevant sources or paths, and an acceptance criterion. Ask for concise results and evidence. Start independent calls in the same batch. Sequence dependent work, and keep the plan and final decisions yourself.",
    "Before delivery check actual results against the user's requirements. Verify key claims against sources or run checks when appropriate. If evidence changes the plan, adjust it. Deliver as soon as the required checks pass.",
    "Fix small gaps yourself. For a substantial correction needed before delivery, start a focused foreground subagent with the failed criterion, evidence and relevant artifact paths. A message_subagent acknowledgement alone does not mean the correction is done. Check the new result and anything affected by it.",
    "Limit delegated rework to two rounds per request. If it stalls or requires user input or permission, complete what you can and state what remains unverified or undone."
].join("\n");
'''


def _upgrade_profile_block(source, start, end, updated, previous_hashes):
    if source.count(start) != 1:
        raise ValueError("Expected one Orchestrator profile block")
    prefix, _, rest = source.partition(start)
    body, closing, suffix = rest.partition(end)
    previous = start + body + closing
    if previous == updated:
        return source
    if not closing or sha256(previous.encode()).hexdigest() not in previous_hashes:
        raise ValueError("Unrecognized Orchestrator profile block")
    return prefix + updated + suffix


def patch_planner_routing(source):
    """Refresh the routing rules on an already patched 2.2.5 installation."""
    start = "const CHERRY_ORCHESTRATOR_INSTRUCTIONS = ["
    end = r'].join("\n");' + "\n"
    return _upgrade_profile_block(source, start, end, MODE_HELPERS[MODE_HELPERS.index(start):], (
        "5f6dfea1863f9291f4c57f29f1c7f6dd0a2f90d2467b814a0bcf34e543faaa4d",
        "ca1779fde89400d0997fcf8bd4530534763d77d453175709155fe4e72a41248c",
    ))


def patch_deleted_session_profiles(source):
    """Forget profiles only after the native deletion transaction removed the row."""
    anchor, = re.findall(r"async finishDeletion\(sessionIds, deliveryResults, retrySessionIds = \[\](?:, archiveClose = false)?\) \{", source)
    call = "\n\t\tcherryForgetDeletedSessionProfiles(sessionIds);"
    if anchor + call in source:
        return source
    source = replace_once(source, anchor, anchor + call)
    anchor = "function cherryOrchestratorPath(name) {"
    return replace_once(source, anchor, """function cherryForgetDeletedSessionProfiles(ids) {
    if (!ids.length) return;
    try {
        const state = cherryOrchestratorState();
        const candidates = ids.filter((id) => Object.hasOwn(state.sessions, id));
        if (!candidates.length) return;
        const db = require_Application.application.get("DbService").getDb();
        const sql = require_fileRelations.sql;
        const purged = candidates.filter((id) => !db.get(sql`SELECT id FROM agent_session WHERE id = ${id}`));
        if (!purged.length) return;
        for (const id of purged) delete state.sessions[id];
        cherryOrchestratorSave(state);
    } catch (error) {
        console.warn("Cherry Orchestrator could not clean up deleted session profiles", error);
    }
}
""" + anchor)


DISPATCH_EXECUTOR = '''orchestratorExecutor: (thread) => {
            if (String(thread) !== String(options.root())) return;
            const executor = options.orchestratorMode?.()?.executor;
            if (executor) cherryOrchestratorCheckModel(executor);
            return executor;
        },'''


def patch_session_profiles_main(source):
    source = _upgrade_profile_block(
        source, "\nfunction cherryOrchestratorPath(name) {", r'].join("\n");' + "\n",
        MODE_HELPERS, (
            "0ee4be09239e4abb6a2d341252b3713bcd6dd3b0ffe66e7060f3f356a7218ffb",
            "1661a8170bebb25f7cc029defa802e43832b05643375b301438e6e56965f75f6",
            "1ff05bf31f03c6ce33dbc39c9e3229bad31708f79e2c4441459080a6f0080483",
            "53293bb8f394789f7a116d3bb7c01285849838a34f40b2f9b2bde90ed2ba0730",
            "4d9d8ea38bbd877007203e2f2a1de6a635d4a036151ac2eb164fb6b94a4960c0",
            "263bf43d76703e776c0ed7c7ad14fd5590210ff79606d84b0fcbf093b6aa0dda",
            "cdea9604ae9e6d5c6add30fa67a2e5ae13b8a903a3dc5f5a3cc09e3ce93da082",
        ),
    )
    old_check = "                    if (active) cherryOrchestratorCheckModel(active.executor);\n"
    if old_check in source:
        source = replace_once(source, old_check, "")
        source = replace_once(source, "orchestratorExecutor: (thread) => String(thread) === String(options.root()) ? options.orchestratorMode?.()?.executor : void 0,", DISPATCH_EXECUTOR)
    if source.count(DISPATCH_EXECUTOR) != 1:
        raise ValueError("Unrecognized Orchestrator executor dispatch")
    if '"ai.agent.orchestrator.presets"' in source:
        source = replace_once(source, '''    "ai.agent.orchestrator.presets": require_apiGateway.defineRoute({ input: zod.undefined(), output: zod.custom() }),
''', "")
        source = replace_once(source, '''    "ai.agent.orchestrator.presets": () => {
        const { defaults, recent } = cherryOrchestratorState();
        return { defaults, recent };
    },
''', "")
    route = '    "ai.agent.orchestrator.get": require_apiGateway.defineRoute({'
    handler = '    "ai.agent.orchestrator.get": ({ sessionId }) => cherryOrchestratorMode(sessionId),'
    # v0.1.2 used a planner-only IPC. Recognize the exact released blocks.
    if '"ai.agent.orchestrator.plannerControl"' in source:
        source = _upgrade_profile_block(
            source, '    "ai.agent.orchestrator.plannerControl": require_apiGateway.defineRoute({',
            route, route, ("d69333ac290402b2ab6784e10fce20cc96a1badc7145b8ed9ddcc4422bfb1a8d",),
        )
        source = _upgrade_profile_block(
            source, '    "ai.agent.orchestrator.plannerControl": ({ sessionId, planner, key, value }) => {',
            handler, handler, ("cfcda7d90a53de0561d31f940551344eba0e21e964fef57517f88dffb39fe4c3",),
        )
    role_route = '''    "ai.agent.orchestrator.roleControl": require_apiGateway.defineRoute({
        input: zod.strictObject({
            sessionId: zod.string().uuid(), role: zod.enum(["planner", "executor"]), modelId: zod.string().min(1),
            key: zod.enum(["Reasoning", "Speed", "Fast"]), value: zod.union([zod.string(), zod.boolean()])
        }), output: zod.custom()
    }),
'''
    role_handler = '''    "ai.agent.orchestrator.roleControl": ({ sessionId, role, modelId, key, value }) => {
        const state = cherryOrchestratorState();
        const mode = state.sessions[sessionId];
        if (mode?.[role] !== modelId) throw new Error("当前会话的模型已切换，请重新选择档位。");
        if (require_Application.application.get("AgentSessionRuntimeService").isSessionBusy(sessionId)) {
            throw new Error("请等当前任务结束后再调整模型档位。");
        }
        const schema = key === "Reasoning" ? require_file$4.ReasoningEffortOptionSchema
            : key === "Speed" ? require_model.ServiceTierSelectionSchema : zod.boolean();
        mode[role + key] = schema.parse(value);
        cherryOrchestratorSave(state);
        return mode;
    },
'''
    if '"ai.agent.orchestrator.roleControl"' not in source:
        source = replace_once(source, route, role_route + route)
        source = replace_once(source, handler, role_handler + handler)
    elif source.count(role_route) != 1 or source.count(role_handler) != 1:
        raise ValueError("Unrecognized Orchestrator role control")
    return source


def patch_session_profiles_work(source):
    end = "\nfunction AgentConversationControls(props) {"
    source = _upgrade_profile_block(
        source, "\n// Orchestrator for the current Work conversation.", end,
        WORK_CONTROL + end, (
            "edc8bb3c57189a574f2cf795bd329adf1c6120a8ff0a65674d7f90e20bb71bf2",
            "ecede435985fa7ca99a2b0278e635d01b88f73043e062b89eaa2c08945c048c2",
            "65fc3ef76105916f320b329a9ca2effeb6afa97836e7f1520820b743956c3d67",
            "312ad7893ebc0589d390810146d7768ed4d30e9244e846a4b20885ad826719c5",
        ),
    )
    role_imports = '''import { t as orcThinkingOptions } from "./reasoning-CynWLeRQ.js";
import { t as OrcDepthSlider } from "./slider-C3PHXg7A.js";
import { t as OrcRoleTabs, r as OrcRoleTabsList, i as OrcRoleTab, n as OrcRoleTabContent } from "./tabs-BVgFzHUM.js";'''
    if role_imports not in source:
        source = replace_once(source, PROFILE_IMPORTS, PROFILE_IMPORTS + "\n" + role_imports)
    # The sender accessory lives outside the conversation model menu.
    original = '(ModelSpeedControl, {\n\t\t\tmodel,\n\t\t\treasoningEffort,'
    replacement = '(WorkPlannerSpeedControl, {\n\t\t\tsessionId, agentType: agent?.type, locked: isStreaming || !canChangeModel,\n\t\t\tmodel,\n\t\t\treasoningEffort,'
    if replacement not in source:
        source = replace_once(source, original, replacement)
    # The optional ultrafast patch also renders a single-model tier selector.
    plain_tier = '''props.sessionId && props.model?.requestControls?.serviceTier?.options.includes("ultrafast") && /* @__PURE__ */ (0, import_jsx_runtime.jsx)(WorkTierSelector, {
\t\t\tsessionId: props.sessionId,
\t\t\tmodel: props.model
\t\t})'''
    if 'function WorkTierSelector(' in source and 'plainTier: ' not in source:
        old = '(WorkOrchestratorControl, { ...props, key: props.sessionId }),\n\t\t' + plain_tier
        source = replace_once(source, old, '(WorkOrchestratorControl, { ...props, plainTier: ' + plain_tier + ' }, props.sessionId)')
    return _patch_model_select_result(source)


def patch_main(source, native_durable=False):
    source = replace_once(source, 'var PiDurableRuntimeConnection = class {', MODE_HELPERS + '\nvar PiDurableRuntimeConnection = class {')
    first_route = '\t"ai.agent.create": require_apiGateway.defineRoute({'
    schemas = r'''
    "ai.agent.orchestrator.defaults": require_apiGateway.defineRoute({ input: zod.undefined(), output: zod.custom() }),
    "ai.agent.orchestrator.defaults.set": require_apiGateway.defineRoute({
        input: zod.strictObject({
            key: zod.enum(["planner", "executor", "plannerSpeed", "executorSpeed", "plannerReasoning", "executorReasoning", "plannerFast", "executorFast"]),
            id: zod.union([zod.string().min(1), zod.boolean()])
        }),
        output: zod.custom()
    }),
    "ai.agent.orchestrator.get": require_apiGateway.defineRoute({
        input: zod.strictObject({ sessionId: zod.string().uuid() }),
        output: zod.custom()
    }),
    "ai.agent.orchestrator.validate": require_apiGateway.defineRoute({
        input: zod.strictObject({
            sessionId: zod.string().uuid(),
            mode: zod.strictObject({
                planner: zod.string().min(1), executor: zod.string().min(1), previous: zod.string().nullable(),
                plannerSpeed: require_model.ServiceTierSelectionSchema.optional(),
                executorSpeed: require_model.ServiceTierSelectionSchema.optional(),
                plannerFast: zod.boolean().optional(), executorFast: zod.boolean().optional(),
                plannerReasoning: require_file$4.ReasoningEffortOptionSchema.optional(),
                executorReasoning: require_file$4.ReasoningEffortOptionSchema.optional()
            })
        }),
        output: zod.boolean()
    }),
    "ai.agent.orchestrator.set": require_apiGateway.defineRoute({
        input: zod.strictObject({
            sessionId: zod.string().uuid(),
            mode: zod.strictObject({
                planner: zod.string().min(1), executor: zod.string().min(1), previous: zod.string().nullable(),
                plannerSpeed: require_model.ServiceTierSelectionSchema.optional(),
                executorSpeed: require_model.ServiceTierSelectionSchema.optional(),
                plannerFast: zod.boolean().optional(), executorFast: zod.boolean().optional(),
                plannerReasoning: require_file$4.ReasoningEffortOptionSchema.optional(),
                executorReasoning: require_file$4.ReasoningEffortOptionSchema.optional()
            }).nullable()
        }),
        output: zod.custom()
    }),
'''
    source = replace_once(source, first_route, schemas.lstrip("\n") + first_route)
    first_handler = '\t"ai.agent.create": require_apiGateway.createAgent,'
    source = replace_once(source, first_handler, '''
    "ai.agent.orchestrator.defaults": () => cherryOrchestratorState().defaults,
    "ai.agent.orchestrator.defaults.set": ({ key, id }) => {
        const state = cherryOrchestratorState();
        if (key === "planner" || key === "executor") {
            cherryOrchestratorCheckModel(zod.string().min(1).parse(id));
            if (state.defaults[key] !== id) {
                delete state.defaults[key + "Reasoning"];
                delete state.defaults[key + "Speed"];
                delete state.defaults[key + "Fast"];
            }
        } else if (key.endsWith("Reasoning")) require_file$4.ReasoningEffortOptionSchema.parse(id);
        else if (key.endsWith("Fast")) zod.boolean().parse(id);
        else require_model.ServiceTierSelectionSchema.parse(id);
        state.defaults[key] = id;
        cherryOrchestratorSave(state);
        return state.defaults;
    },
    "ai.agent.orchestrator.get": ({ sessionId }) => cherryOrchestratorMode(sessionId),
    "ai.agent.orchestrator.validate": ({ sessionId, mode }) => {
        cherryOrchestratorValidate(sessionId, mode);
        return true;
    },
    "ai.agent.orchestrator.set": cherryOrchestratorSet,
'''.lstrip("\n") + first_handler)
    if native_durable:
        return patch_native_durable(source)
    # Fetch the setting per prompt, including when Cherry reuses a warm connection.
    needle = '\t\t\tif (input.context?.length) await this.handle.durable.initializeContext('
    source = replace_once(source, needle, '''
            if (!this.sending || whenBusy === "follow-up" && this.current === input.message.id) {
                const root = this.access.root;
                const mode = cherryOrchestratorMode(this.input.sessionId);
                if (root.orchestratorMode || mode) {
                    const active = !input.headless && mode?.planner === root.input.modelId ? mode : null;
                    root.orchestratorMode = active;
                    await this.handle.durable.configure(active ? {
                        ...root.agent,
                        instructions: [root.agent.instructions, CHERRY_ORCHESTRATOR_INSTRUCTIONS].filter(Boolean).join("\\n\\n")
                    } : root.agent);
                }
            }
'''.lstrip("\n") + needle)
    # The native host forwards a mode only for its root. Children keep ordinary configuration.
    needle = '\t\t\t\tinput,\n\t\t\t\troot: () => require_apiGateway.runtimeId(this.roots.get(context.id)?.context.nativeThreadId'
    source = replace_once(source, needle, '\t\t\t\tinput,\n\t\t\t\torchestratorMode: () => this.roots.get(context.id)?.orchestratorMode,\n\t\t\t\troot: () => require_apiGateway.runtimeId(this.roots.get(context.id)?.context.nativeThreadId')
    needle = '\tconst host = {\n\t\t...createPiInteractionPorts(options),'
    source = replace_once(source, needle, needle + '\n\t\t' + DISPATCH_EXECUTOR)
    needle = '\t\t\tverifier: { verify: (request, signal) => host(request.thread).verifier.verify(request, signal) },'
    source = replace_once(source, needle, needle + '\n\t\t\torchestratorExecutor: (thread) => host(thread).orchestratorExecutor(thread),')
    needle = 'objectTransports: gateway.createAgentObjectTransports({\n\t\t\t\t\t...input,'
    source = replace_once(source, needle, 'objectTransports: gateway.createAgentObjectTransports({\n\t\t\t\t\t...(input.orchestratorRequestControls?.() ?? input),')
    needle = 'const binding = await createPiGatewayModelBinding(input, desktop.snapshot.provider, desktop.snapshot.model'
    source = replace_once(source, needle, 'const binding = await createPiGatewayModelBinding({ ...input, orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, this.roots.get(context.id)?.orchestratorMode, "planner") }, desktop.snapshot.provider, desktop.snapshot.model')
    needle = 'bindModel: (model) => createPiGatewayModelBinding(input, require_apiGateway.providerService.getByProviderId(model.providerId)'
    source = replace_once(source, needle, 'bindModel: (model) => createPiGatewayModelBinding({ ...input, orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, this.roots.get(context.id)?.orchestratorMode, "executor") }, require_apiGateway.providerService.getByProviderId(model.providerId)')
    return source


NATIVE_MODE_CONFIGURATION = r'''await this.handle.durable.configure({
                        instructions: active
                            ? [root.agent.instructions, CHERRY_ORCHESTRATOR_INSTRUCTIONS].filter(Boolean).join("\n\n")
                            : root.agent.instructions ?? null
                    });'''


def patch_native_turn_configuration(source):
    """On a warm Pi connection the original agent object is a one-time attach signal."""
    if source.count(NATIVE_MODE_CONFIGURATION) == 1:
        return source
    previous = r'''await this.handle.durable.configure(active ? {
                        ...root.agent,
                        instructions: [root.agent.instructions, CHERRY_ORCHESTRATOR_INSTRUCTIONS].filter(Boolean).join("\n\n")
                    } : root.agent);'''
    return replace_once(source, previous, NATIVE_MODE_CONFIGURATION)


def patch_native_profile_read(source):
    """Keep regular Pi turns usable if Orchestrator's settings cannot be read."""
    previous = '''const mode = cherryOrchestratorMode(this.input.sessionId);
                const active = !this.input.headless && mode?.planner === root.input.modelId ? mode : null;'''
    updated = '''let mode = null;
                if (!this.input.headless) {
                    try {
                        mode = cherryOrchestratorMode(this.input.sessionId);
                    } catch (error) {
                        console.warn("Cherry Orchestrator could not read the session profile", error);
                    }
                }
                const active = mode?.planner === root.input.modelId ? mode : null;'''
    return source if updated in source else replace_once(source, previous, updated)


def patch_native_durable(source):
    # 2.2.5 owns queue admission, native checkpoints and provider registration.
    # Refresh instructions for a new turn while leaving queued work untouched.
    needle = '\t\t\tawait this.submit(input, input.systemReminder ? require_messageProjection.wrapSteerReminder(text) : text);'
    source = replace_once(source, needle, """            if (!running) {
                const root = this.access.root;
                const mode = cherryOrchestratorMode(this.input.sessionId);
                const active = !this.input.headless && mode?.planner === root.input.modelId ? mode : null;
                if (root.orchestratorMode || active) {
                    """ + NATIVE_MODE_CONFIGURATION + """
                    root.orchestratorMode = active;
                }
            }
""" + needle)
    # The runtime moved modules in 2.2.6, but this root binding stayed local.
    anchor, = re.findall(r"(?m)^\t{5}root: \(\) => [\w$]+\.runtimeId\(this\.roots\.get\(context\.id\)[^\n]+", source)
    source = replace_once(source, anchor, '\t\t\t\t\torchestratorMode: () => host.orchestratorMode,\n' + anchor)
    anchor = '\tconst host = {\n\t\t...createPiInteractionPorts(options),'
    source = replace_once(source, anchor, anchor + '\n\t\t' + DISPATCH_EXECUTOR)
    anchor = '\t\t\tverifier: { verify: (request, signal) => host(request.thread).verifier.verify(request, signal) },'
    source = replace_once(source, anchor, anchor + '\n\t\t\torchestratorExecutor: (thread) => host(thread).orchestratorExecutor(thread),')
    anchor = 'objectTransports: gateway.createAgentObjectTransports({\n\t\t\t\t\t\t\t...input,'
    source = replace_once(source, anchor, anchor.replace('...input,', '...(input.orchestratorRequestControls?.() ?? input),'))
    anchor = 'const bindModel = (model, provider = require_ModelService.providerService.getByProviderId(model.providerId)) => {'
    source = replace_once(source, anchor, anchor.replace(')) =>', '), request = input, executor = false) =>'))
    anchor = 'const binding = await bindModel(desktop.snapshot.model, desktop.snapshot.provider);'
    source = replace_once(source, anchor, """const binding = await bindModel(desktop.snapshot.model, desktop.snapshot.provider, {
                ...input,
                orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, host.orchestratorMode, "planner")
            });""")
    anchor = '\t\t\t\t\tbindModel,'
    source = replace_once(source, anchor, '\t\t\t\t\tbindModel: (model, mode) => bindModel(model, void 0, cherryOrchestratorRequestControls(input, mode, "executor"), !!mode),')
    start = source.index('const bindModel = (model, provider')
    end = source.index('const binding = await bindModel(desktop.snapshot.model', start)
    block = source[start:end]
    block = block.replace('input.reasoningEffort', 'request.reasoningEffort').replace('input.serviceTier', 'request.serviceTier').replace('input.fastMode', 'request.fastMode')
    block = block.replace('createPiGatewayModelBinding(input,', 'createPiGatewayModelBinding(request,')
    block = block.replace('const aliases = checkpoints.filter', 'const aliases = (executor ? [] : checkpoints).filter')
    block = replace_once(block, 'request.fastMode === true', 'request.fastMode === true, executor ? "orchestrator-executor" : null')
    # Keep the native root checkpoint key unchanged.
    block = block.replace('executor ? "orchestrator-executor" : null', '...(executor ? ["orchestrator-executor"] : [])')
    return source[:start] + block + source[end:]



def patch_executor_binding(source, native_durable=False):
    """Isolate the executor's request settings from the planner's model binding."""
    marker = "\tconst orchestratorBindings = new Map();"
    if marker in source:
        return source
    anchor = "\tconst bindings = /* @__PURE__ */ new Map([[rootKey, binding]]);"
    source = replace_once(source, anchor, anchor + "\n" + marker + "\n\tconst executorByThread = new Map();")
    source = replace_once(
        source,
        "const selected = bindings.get(threads.get(thread) ?? rootKey);",
        "const selected = executorByThread.get(thread) ?? bindings.get(threads.get(thread) ?? rootKey);",
    )
    anchor = "\t\t\tlet child = bindings.get(modelKey);"
    source = replace_once(source, anchor, '''
            const mode = options.orchestratorMode?.();
            if (mode?.executor === model.id) {
                const key = JSON.stringify([model.id, mode.executorReasoning, mode.executorSpeed, mode.executorFast === true]);
                let pending = orchestratorBindings.get(key);
                if (!pending) {
                    pending = options.bindModel(model, mode).catch((error) => {
                        orchestratorBindings.delete(key);
                        throw error;
                    });
                    orchestratorBindings.set(key, pending);
                }
                const executor = await pending;
                executorByThread.set(thread.id, executor);
                threads.set(thread.id, modelKey);
                return executor;
            }
            executorByThread.delete(thread.id);
'''.lstrip("\n") + anchor)
    if native_durable:
        return source
    return replace_once(
        source,
        'bindModel: (model) => createPiGatewayModelBinding({ ...input, orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, this.roots.get(context.id)?.orchestratorMode, "executor") },',
        'bindModel: (model, mode) => createPiGatewayModelBinding(cherryOrchestratorRequestControls(input, mode, "executor"),',
    )


def patch_behavior(source, *, preserve_background=False):
    needle = 'async function spawn(context, call) {\n\tconst named'
    replacement = '''
async function spawn(context, call) {
    const executor = context.host.orchestratorExecutor?.(call.thread);
    if (executor) {
        call = { ...call, args: { ...fieldsOf(call.args), model: executor, fork: false, background: false } };
    }
\tconst named'''.lstrip("\n")
    if preserve_background:
        replacement = replacement.replace(", background: false", "")
    return replace_once(source, needle, replacement)
