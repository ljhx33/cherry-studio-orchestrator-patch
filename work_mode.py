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
    const save = async (key, value) => {
        if (locked) return;
        try {
            await ipcApi.request("ai.agent.orchestrator.plannerControl", { sessionId, planner: native.model.id, key, value });
        } catch (error) {
            toast.errorFromException(error);
        } finally {
            window.dispatchEvent(new Event("cherry:orchestrator:change"));
        }
    };
    const label = "规划模型 · " + native.model.name;
    return (0, import_jsx_runtime.jsxs)("fieldset", {
        disabled: locked, title: label, "aria-label": label,
        className: "inline-flex items-center gap-0.5 border-0 p-0 disabled:opacity-60",
        children: [
            (0, import_jsx_runtime.jsx)("span", { className: "text-xs text-muted-foreground", children: "规划" }),
            (0, import_jsx_runtime.jsx)(ModelSpeedControl, {
                model: native.model,
                reasoningEffort: mode.plannerReasoning ?? "default",
                serviceTier: mode.plannerSpeed ?? "standard",
                fastMode: mode.plannerFast === true,
                onReasoningEffortChange: (value) => save("plannerReasoning", value ?? "default"),
                onServiceTierChange: (value) => save("plannerSpeed", value ?? "standard"),
                onFastModeChange: (value) => save("plannerFast", Boolean(value))
            }, locked ? "locked" : "editable")
        ]
    });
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
    "Orchestrator mode is active for this Work conversation. You are its planning and review model.",
    "Answer questions that require no changes directly. For implementation, inspect the current state without changing it. Make a plan with observable acceptance criteria and conditions that would require revising it. Use a short plan for straightforward follow-ups.",
    "Delegate implementation with the native subagent tool. Each executor starts with a fresh context, so include the scope, relevant paths, checks, and conditions for returning control. Submit independent assignments together for parallel execution and separate assignments that depend on each other or edit the same files.",
    "Ask executors to run the cheapest useful checks first and return changed artifacts, check results, and any blockers. They should return to you when a check fails repeatedly, the environment contradicts the plan, or a decision falls outside their assignment.",
    "Review the evidence at each handoff. Independently check the acceptance criteria against the actual artifacts, using focused tests when warranted. Inspect unexpected results and revise the remaining plan if necessary. On longer tasks use meaningful milestones to check progress and incorporate user steering.",
    "For a fixable failure, send only the unmet criterion, evidence, and relevant paths back to the executor. Recheck the failed and affected criteria. Deliver as soon as the criteria pass.",
    "Allow at most two correction rounds per request. Stop earlier when a correction makes no progress or further work depends on user input or permission. Report remaining issues and the evidence you have."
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
    if '"ai.agent.orchestrator.plannerControl"' not in source:
        route = '    "ai.agent.orchestrator.get": require_apiGateway.defineRoute({'
        source = replace_once(source, route, '''    "ai.agent.orchestrator.plannerControl": require_apiGateway.defineRoute({
        input: zod.strictObject({
            sessionId: zod.string().uuid(), planner: zod.string().min(1),
            key: zod.enum(["plannerReasoning", "plannerSpeed", "plannerFast"]),
            value: zod.union([zod.string(), zod.boolean()])
        }), output: zod.custom()
    }),
''' + route)
        handler = '    "ai.agent.orchestrator.get": ({ sessionId }) => cherryOrchestratorMode(sessionId),'
        source = replace_once(source, handler, '''    "ai.agent.orchestrator.plannerControl": ({ sessionId, planner, key, value }) => {
        const state = cherryOrchestratorState();
        const mode = state.sessions[sessionId];
        if (mode?.planner !== planner) throw new Error("当前会话的规划模型已切换，请重新选择档位。");
        if (require_Application.application.get("AgentSessionRuntimeService").isSessionBusy(sessionId)) {
            throw new Error("请等当前任务结束后再调整规划模型档位。");
        }
        const schema = key === "plannerReasoning" ? require_file$4.ReasoningEffortOptionSchema
            : key === "plannerSpeed" ? require_model.ServiceTierSelectionSchema : zod.boolean();
        mode[key] = schema.parse(value);
        cherryOrchestratorSave(state);
        return mode;
    },
''' + handler)
    return source


def patch_session_profiles_work(source):
    end = "\nfunction AgentConversationControls(props) {"
    source = _upgrade_profile_block(
        source, "\n// Orchestrator for the current Work conversation.", end,
        WORK_CONTROL + end, (
            "ecede435985fa7ca99a2b0278e635d01b88f73043e062b89eaa2c08945c048c2",
            "65fc3ef76105916f320b329a9ca2effeb6afa97836e7f1520820b743956c3d67",
            "312ad7893ebc0589d390810146d7768ed4d30e9244e846a4b20885ad826719c5",
        ),
    )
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


def patch_main(source):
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


def patch_executor_binding(source):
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
    return replace_once(
        source,
        'bindModel: (model) => createPiGatewayModelBinding({ ...input, orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, this.roots.get(context.id)?.orchestratorMode, "executor") },',
        'bindModel: (model, mode) => createPiGatewayModelBinding(cherryOrchestratorRequestControls(input, mode, "executor"),',
    )


def patch_behavior(source):
    needle = 'async function spawn(context, call) {\n\tconst named'
    return replace_once(source, needle, '''
async function spawn(context, call) {
    const executor = context.host.orchestratorExecutor?.(call.thread);
    if (executor) {
        call = { ...call, args: { ...fieldsOf(call.args), model: executor, fork: false, background: false } };
    }
\tconst named'''.lstrip("\n"))
