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
function WorkOrchestratorControl(props) {
    if (props.agent?.type !== "pi-durable" || !props.sessionId) return (0, import_jsx_runtime.jsx)(ModelControl, props);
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
        let current = true;
        const refresh = () => Promise.all([
            ipcApi.request("ai.agent.orchestrator.get", { sessionId }),
            ipcApi.request("ai.agent.orchestrator.defaults")
        ]).then(([mode, defaultProfile]) => {
            if (current) {
                setActive(mode);
                setDefaults(defaultProfile);
                setLoaded(true);
            }
        }).catch((error) => {
            if (current) toast.errorFromException(error);
        });
        refresh();
        window.addEventListener("cherry:orchestrator:change", refresh);
        return () => {
            current = false;
            window.removeEventListener("cherry:orchestrator:change", refresh);
        };
    }, [sessionId]);
    const enabled = Boolean(active && active.planner === model?.id);
    const apply = async (profile) => {
        if (changing || !canChangeModel) return;
        setChanging(true);
        try {
            if (!profile) {
                if (active?.previous && active.previous !== model?.id) {
                    if (!await updateSession({ id: sessionId, model: active.previous }, { showSuccessToast: false })) return;
                }
                await ipcApi.request("ai.agent.orchestrator.set", { sessionId, mode: null });
                setActive(null);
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


def patch_work(source):
    import_anchor = 'import { t as ConfirmDialog } from "./confirm-dialog-j648D4mp.js";'
    source = replace_once(source, import_anchor, import_anchor + '\n' + PROFILE_IMPORTS + '\nimport { i as OrcDialogDescription, r as OrcDialogContent, s as OrcDialogTitle, t as OrcDialog } from "./dialog-DY3mU1sa.js";')
    source = replace_once(source, "function AgentConversationControls(props) {", PROFILE_EDITOR_SOURCE + "\n" + WORK_CONTROL + "\nfunction AgentConversationControls(props) {")
    needle = '(0, import_jsx_runtime.jsx)(ModelControl, { ...props }),'
    source = replace_once(source, needle, '(0, import_jsx_runtime.jsx)(WorkOrchestratorControl, { ...props, key: props.sessionId }),')
    source = replace_once(source, 'onModelSelect, modelFilter }) {', 'onModelSelect, modelFilter, orchestratorActive, orchestratorAction }) {')
    source = replace_once(source, 'const modelLabel = model ?', 'const modelLabel = orchestratorActive ? `Orchestrator · ${model.name}` : model ?')
    return replace_once(source, 'onSelect: onModelSelect,', 'onSelect: onModelSelect,\n\t\tcherryOrchestratorAction: orchestratorAction,')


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
    if (agent?.type !== "pi-durable" || agent.disabledTools?.some((id) => normalizePiDisabledToolId(id) === "subagent")) {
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
    "For actionable tasks, first decide scope, plan and acceptance criteria. Then use the native subagent tool for execution. The host routes it to the configured executor as a fresh foreground child and returns the result to you.",
    "Do not perform edits, builds, or other implementation yourself. After the executor returns, independently assess its evidence and use read-only verification or run existing tests when appropriate. Give the final answer after review.",
    "For simple questions, answer directly. If the executor fails, explain the failure and existing changes. Do not substitute a model or claim completion."
].join("\n");
'''


def patch_planner_prompt(source):
    start = "const CHERRY_ORCHESTRATOR_INSTRUCTIONS = [\n"
    end = r'].join("\n");'
    previous = '    "For actionable tasks, first decide scope, plan and acceptance criteria. Then use the native subagent tool for execution. The host routes it to the configured executor as a fresh foreground child and returns the result to you.",'
    parallel = '''    "For actionable tasks, first decide scope, plan and acceptance criteria. Delegate implementation with the native subagent tool. The host runs each direct assignment in a fresh context on the configured executor and waits for its result.",
    "When multiple assignments are independent, send their subagent calls together in the same message so Cherry runs them in parallel. Give each executor a self-contained assignment. Use separate batches only when a later assignment needs an earlier result.",'''
    if source.count(start) != 1:
        raise ValueError("Expected one Orchestrator planner prompt")
    prefix, rest = source.split(start, 1)
    prompt, separator, suffix = rest.partition(end)
    if not separator:
        raise ValueError("Cannot locate the end of the Orchestrator planner prompt")
    if parallel in prompt:
        return source
    return prefix + start + replace_once(prompt, previous, parallel) + separator + suffix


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


def patch_session_profiles_main(source):
    # These are the two published variants of the injected helpers, before and
    # after the planner's parallel-assignment prompt update.
    source = _upgrade_profile_block(
        source, "\nfunction cherryOrchestratorPath(name) {", r'].join("\n");' + "\n",
        patch_planner_prompt(MODE_HELPERS), (
            "0ee4be09239e4abb6a2d341252b3713bcd6dd3b0ffe66e7060f3f356a7218ffb",
            "1661a8170bebb25f7cc029defa802e43832b05643375b301438e6e56965f75f6",
        ),
    )
    if '"ai.agent.orchestrator.presets"' in source:
        source = replace_once(source, '''    "ai.agent.orchestrator.presets": require_apiGateway.defineRoute({ input: zod.undefined(), output: zod.custom() }),
''', "")
        source = replace_once(source, '''    "ai.agent.orchestrator.presets": () => {
        const { defaults, recent } = cherryOrchestratorState();
        return { defaults, recent };
    },
''', "")
    return source


def patch_session_profiles_work(source):
    end = "\nfunction AgentConversationControls(props) {"
    return _upgrade_profile_block(
        source, "\n// Orchestrator for the current Work conversation.", end,
        WORK_CONTROL + end, ("65fc3ef76105916f320b329a9ca2effeb6afa97836e7f1520820b743956c3d67",),
    )


def patch_main(source):
    source = replace_once(source, 'var PiDurableRuntimeConnection = class {', patch_planner_prompt(MODE_HELPERS) + '\nvar PiDurableRuntimeConnection = class {')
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
                    if (active) cherryOrchestratorCheckModel(active.executor);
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
    source = replace_once(source, needle, needle + '\n\t\torchestratorExecutor: (thread) => String(thread) === String(options.root()) ? options.orchestratorMode?.()?.executor : void 0,')
    needle = '\t\t\tverifier: { verify: (request, signal) => host(request.thread).verifier.verify(request, signal) },'
    source = replace_once(source, needle, needle + '\n\t\t\torchestratorExecutor: (thread) => host(thread).orchestratorExecutor(thread),')
    needle = 'objectTransports: gateway.createAgentObjectTransports({\n\t\t\t\t\t...input,'
    source = replace_once(source, needle, 'objectTransports: gateway.createAgentObjectTransports({\n\t\t\t\t\t...(input.orchestratorRequestControls?.() ?? input),')
    needle = 'const binding = await createPiGatewayModelBinding(input, desktop.snapshot.provider, desktop.snapshot.model'
    source = replace_once(source, needle, 'const binding = await createPiGatewayModelBinding({ ...input, orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, this.roots.get(context.id)?.orchestratorMode, "planner") }, desktop.snapshot.provider, desktop.snapshot.model')
    needle = 'bindModel: (model) => createPiGatewayModelBinding(input, require_apiGateway.providerService.getByProviderId(model.providerId)'
    source = replace_once(source, needle, 'bindModel: (model) => createPiGatewayModelBinding({ ...input, orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, this.roots.get(context.id)?.orchestratorMode, "executor") }, require_apiGateway.providerService.getByProviderId(model.providerId)')
    return source


def patch_behavior(source):
    needle = 'async function spawn(context, call) {\n\tconst named'
    return replace_once(source, needle, '''
async function spawn(context, call) {
    const executor = context.host.orchestratorExecutor?.(call.thread);
    if (executor) {
        call = { ...call, args: { ...fieldsOf(call.args), model: executor, fork: false, background: false } };
    }
\tconst named'''.lstrip("\n"))
