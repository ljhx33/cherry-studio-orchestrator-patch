"""Persist the requested speed of each reply and show it with provider feedback."""

from work_mode import replace_once


NATIVE_FAST_CAPABILITY = ('!serviceTierControl?.options.includes("ultrafast") && '
                          'require_ModelService.isSupportFastMode(provider, model) && '
                          'provider.fastMode.transport === "openai-priority"')
LEGACY_FAST_CONDITION = NATIVE_FAST_CAPABILITY.replace('&& require_ModelService',
                                                       '&& request.fastMode === true && require_ModelService')


def patch_stream_speed(source):
    if "const supportsNativeFastTransport =" in source:
        return source
    transport = (f'\tconst supportsNativeFastTransport = {NATIVE_FAST_CAPABILITY};\n'
                 '\tconst fastTransport = supportsNativeFastTransport && request.fastMode === true;')
    if "requestedServiceTier: fastTransport" in source:
        source = replace_once(source, f'\tconst fastTransport = {LEGACY_FAST_CONDITION};', transport)
        return replace_once(source, '''\t\tobserveDirectSolSpeed: serviceTierControl?.options.includes("ultrafast") === true || fastTransport,
\t\trequestedServiceTier: fastTransport ? "fast" : serviceTierControl
\t\t\t? resolveServiceTierSelection(serviceTierControl, request.serviceTier ?? assistant?.settings.service_tier)
\t\t\t: void 0,''', STREAM_SPEED_OPTIONS)
    source = replace_once(source, f'\tif ({LEGACY_FAST_CONDITION}) {{', transport + '\n\tif (fastTransport) {')
    anchor = '\t\tobserveDirectSolSpeed: serviceTierControl?.options.includes("ultrafast") === true,'
    source = replace_once(source, anchor, STREAM_SPEED_OPTIONS)
    anchor = 'function resolveServiceTierWireValue(control, selection) {\n\tconst effective = selection && control.options.includes(selection) ? selection : control.default;'
    source = replace_once(source, anchor, '''function resolveServiceTierSelection(control, selection) {
\treturn selection && control.options.includes(selection) ? selection : control.default;
}
function resolveServiceTierWireValue(control, selection) {
\tconst effective = resolveServiceTierSelection(control, selection);''')
    anchor = '\t\t\t\tstats: usageToStats(total),'
    source = replace_once(source, anchor, anchor + '''
\t\t\t\t...agent.params.options?.requestedServiceTier ? { requestedServiceTiers: [agent.params.options.requestedServiceTier] } : {},''')
    anchor = '\t\t\t\t...finalMessage?.metadata?.actualServiceTiers?.length ? { actualServiceTiers: finalMessage.metadata.actualServiceTiers } : {},'
    return replace_once(source, anchor, anchor + '''
\t\t\t\t...finalMessage?.metadata?.requestedServiceTiers?.length ? { requestedServiceTiers: finalMessage.metadata.requestedServiceTiers } : {},''')


STREAM_SPEED_OPTIONS = '''\t\tobserveDirectSolSpeed: serviceTierControl?.options.includes("ultrafast") === true || supportsNativeFastTransport,
\t\trequestedServiceTier: fastTransport ? "fast" : serviceTierControl
\t\t\t? resolveServiceTierSelection(serviceTierControl, request.serviceTier ?? assistant?.settings.service_tier)
\t\t\t: supportsNativeFastTransport ? "standard" : void 0,'''


def patch_native_speed(source):
    if "captureRequestedServiceTiers:" in source:
        return source
    source = replace_once(source, '\tactualServiceTiers = new Map();', '\tactualServiceTiers = new Map();\n\trequestedServiceTiers = new Map();')
    for method in ("capture", "read", "clear"):
        start = source.index(f"\t{method}ActualServiceTiers(")
        end = source.index("\n\t}", start) + len("\n\t}")
        block = source[start:end]
        name = method + "ActualServiceTiers"
        generic_name = method + "ServiceTiers"
        signature, body = block.split("\n", 1)
        args = signature.split("(", 1)[1].split(")", 1)[0]
        generic = signature.replace(name, generic_name).replace(") {", ", records) {") + "\n" + body.replace("this.actualServiceTiers", "records")
        wrappers = []
        for label in ("Actual", "Requested"):
            wrapper = signature.replace(name, method + label + "ServiceTiers")
            wrappers.append(wrapper + f"\n\t\treturn this.{generic_name}({args}, this.{label.lower()}ServiceTiers);\n\t}}")
        source = source[:start] + "\n".join((*wrappers, generic)) + source[end:]
    anchor = '\t\tthis.actualServiceTiers.clear();'
    source = replace_once(source, anchor, anchor + '\n\t\tthis.requestedServiceTiers.clear();')
    for anchor, addition in (
        ('recordActualServiceTiers: (tiers) => attribution.captureActualServiceTiers(correlation, tiers)',
         ',\n\t\t\t\tcaptureRequestedServiceTiers: (tiers) => attribution.captureRequestedServiceTiers(correlation, tiers)'),
        ('usageContext?.recordActualServiceTiers?.(result.finalMessage?.metadata?.actualServiceTiers);',
         '\n\t\t\tusageContext?.captureRequestedServiceTiers?.(result.finalMessage?.metadata?.requestedServiceTiers);'),
        ('actualServiceTiers: (messageId) => entry.usageAttribution?.readActualServiceTiers(messageId),',
         '\n\t\t\t\trequestedServiceTiers: (messageId) => entry.usageAttribution?.readRequestedServiceTiers(messageId),'),
        ('entry.usageAttribution?.clearActualServiceTiers(assistantMessageId);',
         '\n\t\t\t\t\tentry.usageAttribution?.clearRequestedServiceTiers(assistantMessageId);'),
        ('const actualServiceTiers = finalMessage?.metadata?.actualServiceTiers ?? this.opts.actualServiceTiers?.(messageId);',
         '\n\t\tconst requestedServiceTiers = finalMessage?.metadata?.requestedServiceTiers ?? this.opts.requestedServiceTiers?.(messageId);'),
        ('...actualServiceTiers?.length ? { actualServiceTiers } : {}',
         ',\n\t\t\t\t\t\t...requestedServiceTiers?.length ? { requestedServiceTiers } : {}'),
    ):
        source = replace_once(source, anchor, anchor + addition)
    return source


def patch_speed_projection(source, kind):
    if "requestedServiceTiers:" in source or "metadata.requestedServiceTiers =" in source:
        return source
    if kind == "agent":
        anchor = "if (row.data.localTurnUsage) metadata.localTurnUsage = row.data.localTurnUsage;"
        if anchor not in source:
            anchor = "if (row.stats) metadata.stats = row.stats;"
        addition = "\n\tmetadata.actualServiceTiers = row.data.actualServiceTiers;\n\tmetadata.requestedServiceTiers = row.data.requestedServiceTiers;"
    else:
        obj = "metadata" if kind == "list" else "shared.data"
        anchor = f"actualServiceTiers: {obj}.actualServiceTiers,"
        tabs = "\t\t" if kind == "list" else "\t\t\t"
        addition = f"\n{tabs}requestedServiceTiers: {obj}.requestedServiceTiers,"
    return replace_once(source, anchor, anchor + addition)


SPEED_ROW = r'''function MessageSpeedDetails({ message }) {
    const { t, i18n } = useTranslation();
    const zh = /^zh(?:-|$)/i.test(i18n.resolvedLanguage ?? "");
    const requested = message.requestedServiceTiers;
    const actual = message.actualServiceTiers;
    const known = ["standard", "auto", "fast", "ultrafast", "flex"];
    const unreported = zh ? "未回报" : "Not reported";
    const renderTiers = (tiers, requestedByCherry = false) => {
        if (!tiers?.length) return unreported;
        const normalized = [...new Set(tiers.map((tier) =>
            tier === "priority" ? "fast" : tier === "default" ? "standard" : tier))];
        return normalized.map((tier) => (0, import_jsx_runtime.jsxs)("span", {
            className: "inline-flex items-center gap-1",
            children: [
                (0, import_jsx_runtime.jsx)(ServiceTierBolt, { tier }),
                requestedByCherry && tier === "standard" ? (zh ? "已关闭 · 标准档" : "Off · Standard") :
                    requestedByCherry && ["fast", "ultrafast"].includes(tier)
                        ? (zh ? "已开启 · " : "On · ") + t("agent.speed.service_tier." + tier)
                        : tier == null ? unreported : known.includes(tier) ? t("agent.speed.service_tier." + tier) : tier
            ]
        }, tier ?? "unreported"));
    };
    const item = (title, value) => (0, import_jsx_runtime.jsxs)("div", {
        className: "flex items-baseline justify-between gap-3",
        children: [
            (0, import_jsx_runtime.jsx)("span", { children: title }),
            (0, import_jsx_runtime.jsx)("span", { className: "flex flex-wrap items-center justify-end gap-2 text-foreground", children: value })
        ]
    });
    return (0, import_jsx_runtime.jsxs)("div", {
        "data-ui": "chat.message-speed-details",
        className: "space-y-1 border-border-subtle border-t px-3 py-2 text-xs text-muted-foreground",
        children: [
            item(zh ? "本轮加速" : "Acceleration for this reply", requested?.length ? renderTiers(requested, true) : zh ? "未记录" : "Not recorded"),
            (requested?.length || actual?.length) ? item(zh ? "服务商实际档位" : "Provider-reported tier", renderTiers(actual)) : null
        ]
    });
}
'''


def patch_speed_details(source, control):
    if "function MessageSpeedDetails(" in source:
        start = source.index("function MessageSpeedDetails(")
        end = source.index("var MessageTokenDetailsCard =", start)
        source = source[:start] + SPEED_ROW + source[end:]
        return promote_speed_details(source)
    source = f'import {{ ServiceTierBolt }} from "./{control}";\n' + source
    card = "var MessageTokenDetailsCard ="
    source = replace_once(source, card, SPEED_ROW + card)
    # Both supported native releases use this unique stats grid.
    marker = 'className: "space-y-3 border-border-subtle border-t p-3",'
    start = source.index(card)
    index = source.index(marker, start)
    line = source.rfind("\n", start, index)
    container = source.rfind('/* @__PURE__ */ (0, import_jsx_runtime.jsxs)("div", {', start, line)
    if container < 0 or source[container:].splitlines()[1].strip() != marker:
        raise ValueError("Could not find the usage stats grid")
    source = source[:container] + '(0, import_jsx_runtime.jsx)(MessageSpeedDetails, { message }),\n\t\t\t' + source[container:]
    return promote_speed_details(source)


def promote_speed_details(source):
    speed = '(0, import_jsx_runtime.jsx)(MessageSpeedDetails, { message }),'
    coordination = 'showCoordination && (0, import_jsx_runtime.jsx)(MessageCoordinationDetails, { message }, message.id),'
    gap = '\n\t\t\t'
    anchor = coordination + gap + speed
    return replace_once(source, anchor, speed + gap + coordination) if anchor in source else source
