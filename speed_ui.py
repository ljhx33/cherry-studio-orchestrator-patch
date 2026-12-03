"""Restore endpoint-specific speed controls to Cherry Studio 2.2.5."""

import json
import re

from speed_toggle import patch_binary_speed_control, patch_role_speed_toggle
from work_mode import replace_once


def patch_tier_schema(source):
    anchor = 'var ServiceTierSelectionSchema = _enum([\n\t"standard",\n\t"auto",\n\t"fast",'
    replacement = anchor + '\n\t"ultrafast",'
    return source if replacement in source else replace_once(source, anchor, replacement)


def patch_cache(source):
    anchor = '\t"ui.chat.last_used_topic_id": null,'
    for key in ("ui.chat.service_tiers", "ui.work.service_tiers", "ui.work.fast_modes"):
        if f'"{key}": {{}}' not in source:
            source = replace_once(source, anchor, anchor + f'\n\t"{key}": {{}},')
    return source


def patch_role_speed_controls(source):
    if 'const acceleratedTier = supportedAccelerationTier(tiers);' in source:
        return source
    if '!tiers.includes("ultrafast") && model?.supportsFastMode' not in source:
        source = replace_once(source, 'model?.supportsFastMode === true && jsx("div", {',
                              '!tiers.includes("ultrafast") && model?.supportsFastMode === true && jsx("div", {')
        source = replace_once(source, 'if (nativeModel.supportsFastMode && mode.plannerFast)',
                              'if (!plannerTiers.includes("ultrafast") && nativeModel.supportsFastMode && mode.plannerFast)')
        source = replace_once(source, 'const speed = profile[role + "Fast"] ? "加速" : "";',
                              'const roleModel = models.find((item) => item.id === profile[role]);\n'
                              '        const speed = roleModel?.supportsFastMode && !roleModel.requestControls?.serviceTier?.options?.includes("ultrafast")'
                              ' && profile[role + "Fast"] ? "加速" : "";')
    if 'jsx(ServiceTierBolt, { tier, active: tier === selectedTier })' in source:
        return patch_role_speed_toggle(source)
    imports, = re.findall(r'import \{ [^\n]+ as ModelSpeedControl \} from "\./ModelSpeedControl-[\w-]+\.js";', source)
    source = replace_once(source, imports, imports.replace(' as ModelSpeedControl }', ' as ModelSpeedControl, ServiceTierBolt }'))
    source = replace_once(source, 'className: "h-7 px-2 text-xs", children: tierLabels[tier] ?? tier',
                          'className: "h-7 gap-1 px-2 text-xs", children: [jsx(ServiceTierBolt, { tier, active: tier === selectedTier }), tierLabels[tier] ?? tier]')
    source = replace_once(source, 'if (plannerTiers.length && (effectiveTier !== "standard" || plannerEfforts.length <= 1))',
                          'if (plannerTiers.length)')
    source = replace_once(source, 'jsx(Gauge, { size: 14 }), jsx("span", { className: "truncate", children: summary.join(" · ") })',
                        'jsx(Gauge, { size: 14 }), jsx(ServiceTierBolt, { tier: effectiveTier }), jsx("span", { className: "truncate", children: summary.join(" · ") })')

    return patch_role_speed_toggle(source)


def patch_work_fast_mode(source):
    if 'const [workFastModes, setWorkFastModes]' in source:
        return source
    source = replace_once(source, '\tconst [fastMode, setFastMode] = (0, import_react.useState)(false);', """\tconst [workFastModes, setWorkFastModes] = usePersistCache("ui.work.fast_modes");
\tconst fastModeKey = model?.supportsFastMode === true && !workTierOptions?.includes("ultrafast")
\t\t? JSON.stringify([agent?.type, model.id])
\t\t: void 0;
\tconst fastMode = fastModeKey !== void 0 && workFastModes?.[fastModeKey] === true;
\tconst setFastMode = (enabled) => {
\t\tif (fastModeKey !== void 0) {
\t\t\tsetWorkFastModes((current) => ({ ...current, [fastModeKey]: enabled === true }));
\t\t}
\t};""")
    source = replace_once(source, '\t(0, import_react.useEffect)(() => {\n'
                          '\t\tif (model?.supportsFastMode !== true) setFastMode(false);\n'
                          '\t}, [model?.supportsFastMode]);\n', "")
    return replace_once(source, '\t\tsetFastMode(item.payload.fastMode === true);\n', "")


def patch_work(source):
    return patch_work_fast_mode(patch_work_service_tier(source))


def patch_work_service_tier(source):
    if 'const workServiceTierKey =' in source:
        return source
    anchor = ('\tconst serviceTier = (serviceTierOverride?.agentId === agent?.id ? serviceTierOverride : null)'
              '?.value ?? canonicalServiceTier;')
    source = replace_once(source, anchor, '''\tconst [workServiceTiers, setWorkServiceTiers] = usePersistCache("ui.work.service_tiers");
\tconst workTierOptions = model?.requestControls?.serviceTier?.options;
\tconst workServiceTierKey = sessionId && workTierOptions?.includes("ultrafast")
\t\t? JSON.stringify([sessionId, model.id])
\t\t: void 0;
\tconst storedWorkTier = workServiceTierKey ? workServiceTiers?.[workServiceTierKey] : void 0;
''' + anchor.replace(' = ', ' = workServiceTierKey ? (workTierOptions.includes(storedWorkTier) ? storedWorkTier : "standard") : ', 1))
    anchor = '\tconst handleServiceTierChange = (0, import_react.useCallback)((tier) => {'
    source = replace_once(source, anchor, anchor + '''
\t\tif (workServiceTierKey) {
\t\t\tif (workTierOptions.includes(tier)) setWorkServiceTiers((current) => ({ ...current, [workServiceTierKey]: tier }));
\t\t\treturn;
\t\t}
\t\tif (tier === "ultrafast") return;''')
    anchor = '\t}, [agent, updateAgent]);\n\tconst reconcileTokens'
    source = replace_once(source, anchor,
                          '\t}, [agent, updateAgent, setWorkServiceTiers, workServiceTierKey, workTierOptions]);\n\tconst reconcileTokens')
    return patch_restore_draft(source, "workServiceTierKey")


def patch_restore_draft(source, preference_key):
    # An old draft can contain a tier from another model. Leave the active
    # direct model's preference intact and never save ultrafast globally.
    anchor = '\t\thandleServiceTierChange(item.payload.serviceTier ?? "standard");'
    source = replace_once(source, anchor,
                          f'\t\tif (!{preference_key}) handleServiceTierChange(item.payload.serviceTier ?? "standard");')
    anchor = '\t\thandleServiceTierChange,\n\t\tresetHistoryIndex,'
    return replace_once(source, anchor, f'\t\thandleServiceTierChange,\n\t\t{preference_key},\n\t\tresetHistoryIndex,')


def patch_chat(source):
    if 'const chatServiceTierKey =' in source:
        return source
    anchor = '\tconst serviceTier = serviceTierOverride?.assistantId === selectedAssistantId ? serviceTierOverride.value : canonicalServiceTier;'
    source = replace_once(source, anchor, anchor.replace('const serviceTier', 'const assistantServiceTier') +
                          '\n\tconst [chatServiceTiers, setChatServiceTiers] = usePersistCache("ui.chat.service_tiers");')
    anchor = '\tconst speedControlModel = (0, import_react.useMemo)(() => effectiveSubmittedModel && !selectedAssistantId ? {'
    source = replace_once(source, anchor, '''\tconst chatTierOptions = effectiveSubmittedModel?.requestControls?.serviceTier?.options;
\tconst chatServiceTierKey = chatTierOptions?.includes("ultrafast")
\t\t? JSON.stringify([streamScopeKey, effectiveSubmittedModel.id])
\t\t: void 0;
\tconst storedChatTier = chatServiceTierKey ? chatServiceTiers?.[chatServiceTierKey] : void 0;
\tconst serviceTier = chatServiceTierKey ? (chatTierOptions.includes(storedChatTier) ? storedChatTier : "standard") : assistantServiceTier;
''' + anchor)
    anchor = '\t\trequestControls: void 0\n\t} : effectiveSubmittedModel, [effectiveSubmittedModel, selectedAssistantId]);'
    source = replace_once(source, anchor, '''\t\trequestControls: chatServiceTierKey ? effectiveSubmittedModel.requestControls : void 0
\t} : effectiveSubmittedModel, [effectiveSubmittedModel, selectedAssistantId, chatServiceTierKey]);''')
    anchor = '\tconst handleServiceTierChange = (0, import_react.useCallback)((tier) => {'
    source = replace_once(source, anchor, anchor + '''
\t\tif (chatServiceTierKey) {
\t\t\tif (chatTierOptions.includes(tier)) setChatServiceTiers((current) => ({ ...current, [chatServiceTierKey]: tier }));
\t\t\treturn;
\t\t}
\t\tif (tier === "ultrafast") return;''')
    anchor = '\t}, [selectedAssistantId, updateAssistantSettings]);\n\tconst conversationControlsSnapshot'
    source = replace_once(source, anchor, '''\t}, [selectedAssistantId, updateAssistantSettings, setChatServiceTiers, chatServiceTierKey, chatTierOptions]);
\tconst conversationControlsSnapshot''')
    anchor = 'serviceTier: assistantId && speedControlModel ? resolveSupportedServiceTier(speedControlModel, serviceTier) : assistantId ? serviceTier : "standard",'
    if source.count(anchor) != 2:
        raise ValueError("Expected one Chat send and one Chat edit service-tier expression")
    # Use the resolved model projection already in both callback dependency lists.
    source = source.replace(anchor, anchor.replace('assistantId && speedControlModel', 'speedControlModel'))
    return patch_restore_draft(source, "chatServiceTierKey")


def patch_ultrafast_control(source):
    if 'const showCustomTierInTrigger =' in source:
        return source
    for entry in ('flex: "agent.speed.service_tier.flex"', 'flex: "agent.speed.service_tier.flex.description"'):
        tier = entry.replace("flex", "ultrafast")
        source = replace_once(source, entry, entry + ",\n\t" + tier)
    source = replace_once(source, '\t"fast",\n\t"flex"\n];', '\t"fast",\n\t"ultrafast",\n\t"flex"\n];')
    anchor = '''\tconst supportsFast = onFastModeChange !== void 0 && model.supportsFastMode === true;
\tconst serviceTierOptions = onServiceTierChange ? model.requestControls?.serviceTier?.options ?? [] : [];'''
    source = replace_once(source, anchor, '''\tconst serviceTierOptions = onServiceTierChange ? model.requestControls?.serviceTier?.options ?? [] : [];
\tconst showCustomTierInTrigger = serviceTierOptions.includes("ultrafast");
\tconst supportsFast = !showCustomTierInTrigger && onFastModeChange !== void 0 && model.supportsFastMode === true;''')
    anchor = 'children: supportsReasoning ? effortLabel : supportsServiceTier ? serviceTierLabel : triggerLabel'
    return replace_once(source, anchor,
                        'children: showCustomTierInTrigger ? [effortLabel, serviceTierLabel].filter(Boolean).join(" · ") : '
                        'supportsReasoning ? effortLabel : supportsServiceTier ? serviceTierLabel : triggerLabel')


SERVICE_TIER_BOLT = r'''
function ServiceTierBolt({ tier, active = true }) {
	const count = tier === "ultrafast" ? 2 : tier === "fast" ? 1 : 0;
	if (!count) return null;
	return (0, import_jsx_runtime.jsx)("span", {
		"aria-hidden": true,
		className: cn("inline-flex shrink-0 items-center", active && "text-primary"),
		children: Array.from({ length: count }, (_, index) => (0, import_jsx_runtime.jsx)(Zap, {
			size: count === 2 ? 12 : 14,
			fill: active ? "currentColor" : "none"
		}, index))
	});
}
'''


def patch_speed_control(source):
    source = patch_ultrafast_control(source)
    if "function ServiceTierBolt(" in source:
        return source
    anchor = "function ModelSpeedControl("
    source = replace_once(source, anchor, SERVICE_TIER_BOLT + anchor)
    anchor = "export { resolveSupportedServiceTier as i,"
    source = replace_once(source, anchor, "export { ServiceTierBolt, resolveSupportedServiceTier as i,")
    anchor = '\tconst triggerLabel = fastMode ? t("agent.speed.fast") : t("agent.speed.label");'
    source = replace_once(source, anchor, anchor + '''
	const compactTierPicker = !supportsFast && !serviceTierDiffers && serviceTierOptions.length > 1 &&
		serviceTierOptions.every((tier) => ["standard", "fast", "ultrafast"].includes(tier));
	const renderTierButtons = () => (0, import_jsx_runtime.jsx)("div", {
		role: "group",
		"aria-label": serviceTierControlLabel,
		className: "flex shrink-0 items-center gap-0.5",
		children: serviceTierOptions.map((tier) => (0, import_jsx_runtime.jsx)(Button, {
			type: "button",
			variant: tier === effectiveServiceTier ? "secondary" : "ghost",
			size: tier === "fast" ? "icon-sm" : "sm",
			"aria-label": t(SERVICE_TIER_LABEL_KEYS[tier]),
			"aria-pressed": tier === effectiveServiceTier,
			title: [t(SERVICE_TIER_DESCRIPTION_KEYS[tier]), serviceTierValues?.[tier] &&
				t("agent.speed.service_tier.provider_value", { value: serviceTierValues[tier] })].filter(Boolean).join("\\n"),
			className: "h-6 rounded-md px-2 text-[11px]",
			onClick: () => onServiceTierChange(tier),
			children: tier === "standard" ? t(SERVICE_TIER_LABEL_KEYS[tier]) :
				(0, import_jsx_runtime.jsx)(ServiceTierBolt, { tier, active: tier === effectiveServiceTier })
		}, tier))
	});''')
    anchor = '/* @__PURE__ */ (0, import_jsx_runtime.jsx)("span", { children: showCustomTierInTrigger ? [effortLabel, serviceTierLabel].filter(Boolean).join(" · ") : supportsReasoning ? effortLabel : supportsServiceTier ? serviceTierLabel : triggerLabel }),'
    source = replace_once(source, anchor, '''/* @__PURE__ */ (0, import_jsx_runtime.jsx)("span", {
						children: supportsServiceTier ? [effortLabel, serviceTierLabel].filter(Boolean).join(" · ") : supportsReasoning ? effortLabel : triggerLabel
					}),
					(0, import_jsx_runtime.jsx)(ServiceTierBolt, { tier: supportsServiceTier ? effectiveServiceTier : supportsFast && fastMode ? "fast" : void 0 }),''')
    source = replace_once(source, 'headerExtra: supportsFast ?',
                          'headerExtra: compactTierPicker ? renderTierButtons() : supportsFast ?')
    anchor = 'supportsServiceTier ? /* @__PURE__ */ (0, import_jsx_runtime.jsxs)("div", {'
    source = replace_once(source, anchor, '''compactTierPicker ? (supportsReasoning ? null : renderTierButtons()) :
				''' + anchor)
    anchor = '/* @__PURE__ */ (0, import_jsx_runtime.jsx)("span", { children: t(SERVICE_TIER_LABEL_KEYS[tier]) }),'
    return replace_once(source, anchor, '''(0, import_jsx_runtime.jsxs)("span", {
										className: "inline-flex items-center gap-1",
										children: [t(SERVICE_TIER_LABEL_KEYS[tier]), (0, import_jsx_runtime.jsx)(ServiceTierBolt, { tier, active: tier === effectiveServiceTier })]
									}),''')


def patch_message_projection(source):
    if "actualServiceTiers: metadata.actualServiceTiers" in source:
        return source
    anchor = '\t\tstats: statsFromMetadata(message.metadata),'
    return replace_once(source, anchor, anchor + '\n\t\tactualServiceTiers: metadata.actualServiceTiers,')


def patch_chat_message_projection(source):
    if "actualServiceTiers: shared.data.actualServiceTiers" in source:
        return source
    anchor = '\t\t\tturnOptions: shared.data.turnOptions,'
    return replace_once(source, anchor, anchor + '\n\t\t\tactualServiceTiers: shared.data.actualServiceTiers,')


def patch_message_header(source):
    if "const actualServiceTierLabel =" in source:
        return source
    anchor = '\tconst hiddenContentHoverClass = isAssistantMessage ?'
    source = replace_once(source, anchor, '''\tconst actualServiceTierLabel = isAssistantMessage && message.actualServiceTiers?.length
\t\t? t("agent.speed.service_tier.actual", { tiers: message.actualServiceTiers.map((tier) => {
\t\t\tif (tier == null) return t("common.unknown");
\t\t\tconst normalized = tier === "default" ? "standard" : tier;
\t\t\treturn ["standard", "fast", "ultrafast", "flex", "auto"].includes(normalized)
\t\t\t\t? t("agent.speed.service_tier." + normalized)
\t\t\t\t: tier;
\t\t}).join(" / ") })
\t\t: void 0;
''' + anchor)
    anchor = '\t\t\t\t\t\t\tisGroupContextMessage && /* @__PURE__ */ (0, import_jsx_runtime.jsx)(Tooltip, {'
    return replace_once(source, anchor, '''\t\t\t\t\t\t\tactualServiceTierLabel && (0, import_jsx_runtime.jsx)(Tooltip, {
\t\t\t\t\t\t\t\tcontent: actualServiceTierLabel,
\t\t\t\t\t\t\t\tchildren: (0, import_jsx_runtime.jsx)("span", {
\t\t\t\t\t\t\t\t\tclassName: "min-w-0 truncate text-foreground-tertiary text-xs leading-5",
\t\t\t\t\t\t\t\t\tchildren: actualServiceTierLabel
\t\t\t\t\t\t\t\t})
\t\t\t\t\t\t\t}),
''' + anchor)


TRANSLATIONS = {
    "en-us": ("Ultrafast", "Requests the highest service tier supported by this model.", "Actual service tier · {{tiers}}"),
    "zh-cn": ("极速", "请求使用此模型支持的最高服务档位。", "实际服务档位 · {{tiers}}"),
    "zh-tw": ("極速", "請求使用此模型支援的最高服務等級。", "實際服務級別 · {{tiers}}"),
}


def patch_locale(source, values):
    if '"agent.speed.service_tier.ultrafast":' in source:
        return source
    anchor = '\t"agent.speed.service_tier.unsupported": '
    keys = ("ultrafast", "ultrafast.description", "actual")
    labels = "".join(f'\t"agent.speed.service_tier.{key}": {json.dumps(value, ensure_ascii=False)},\n'
                     for key, value in zip(keys, values))
    return replace_once(source, anchor, labels + anchor)


def patch_speed_assets(names, read):
    """Return changed ASAR renderer file bytes using a caller-supplied overlay."""
    specs = [
        ("useAgentChatRuntimeState", b"const canonicalServiceTier = agent", patch_work),
        ("chat", b"var ChatComposerInner", patch_chat),
        ("CacheService", b"var DefaultRendererPersistCache", patch_cache),
        ("ModelSpeedControl", None, lambda source: patch_binary_speed_control(patch_speed_control(source))),
        ("imageActionBus", None, patch_message_header),
        ("messageListItem", None, patch_message_projection),
        ("messageProjection", b"function sharedMessageToUIMessage", patch_chat_message_projection),
        ("model", b"var ServiceTierSelectionSchema", patch_tier_schema),
        ("error", b"var ServiceTierSelectionSchema", patch_tier_schema),
    ]
    for locale, values in TRANSLATIONS.items():
        specs.append((locale, None, lambda source, values=values: patch_locale(source, values)))
    names = tuple(names)
    replacements = {}
    for stem, signature, patch in specs:
        pattern = re.compile(rf"out/renderer/assets/{re.escape(stem)}-[\w-]{{8}}\.js")
        matches = [(name, read(name)) for name in names if pattern.fullmatch(name)]
        matches = [(name, data) for name, data in matches if signature is None or signature in data]
        if len(matches) != 1:
            raise ValueError(f"Expected one speed asset for {stem}, found {len(matches)}")
        name, data = matches[0]
        patched = patch(data.decode()).encode()
        if patched != data:
            replacements[name] = patched
    return replacements
