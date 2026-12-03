"""Upgrade Cherry's speed selector to one acceleration switch."""

from work_mode import replace_once


SWITCH = r'''
function supportedAccelerationTier(options) {
    if (!options.includes("standard") || options.some((tier) => !["standard", "fast", "ultrafast"].includes(tier))) return;
    return options.includes("ultrafast") ? "ultrafast" : options.includes("fast") ? "fast" : void 0;
}
function SpeedToggle({ enabled, onChange, disabled = false, acceleratedTier }) {
    const { t } = useTranslation();
    const label = t("agent.speed.fast");
    const tierLabel = acceleratedTier ? t(SERVICE_TIER_LABEL_KEYS[acceleratedTier]) : "";
    return (0, import_jsx_runtime.jsx)(Button, {
        type: "button",
        variant: enabled ? "secondary" : "ghost",
        size: "icon-sm",
        className: cn("h-7 w-7 shrink-0 rounded-md", enabled && "text-primary hover:text-primary"),
        "aria-label": label,
        "aria-pressed": enabled,
        title: tierLabel && tierLabel !== label ? label + " · " + tierLabel : label,
        disabled,
        onClick: () => onChange(!enabled),
        children: (0, import_jsx_runtime.jsx)(Zap, { size: 14, fill: enabled ? "currentColor" : "none" })
    });
}
'''


def patch_binary_speed_control(source):
    if "function SpeedToggle(" in source:
        return source
    source = replace_once(source, "function ModelSpeedControl(", SWITCH + "function ModelSpeedControl(")
    source = replace_once(source, "export { ServiceTierBolt,", "export { ServiceTierBolt, SpeedToggle, supportedAccelerationTier,")
    start = source.index("\tconst triggerLabel = fastMode ?")
    end = source.index("\tconst handleSliderValueChange", start)
    source = source[:start] + '''\tconst acceleratedTier = supportedAccelerationTier(serviceTierOptions);
\tconst tierIsAccelerated = ["fast", "ultrafast"].includes(effectiveServiceTier);
\tconst showTierMenu = supportsServiceTier && !acceleratedTier;
\tconst toggle = (acceleratedTier || supportsFast) ? (0, import_jsx_runtime.jsx)(SpeedToggle, {
\t\tenabled: acceleratedTier ? tierIsAccelerated : fastMode,
\t\tacceleratedTier,
\t\tonChange: acceleratedTier ? (enabled) => onServiceTierChange(enabled ? acceleratedTier : "standard") : onFastModeChange
\t}) : null;
\tif (!supportsReasoning && !showTierMenu && !summaryOptions.length) return toggle;
''' + source[end:]
    start = source.index("\t\t\t\t\theaderExtra: compactTierPicker")
    end = source.index("\t\t\t\t\tsliderOptions:", start)
    source = source[:start] + source[end:]
    start = source.index('\t\t\t\t\t/* @__PURE__ */ (0, import_jsx_runtime.jsx)("span", {\n', source.index("function ModelSpeedControl("))
    end = source.index("\t\t\t\t\t/* @__PURE__ */ (0, import_jsx_runtime.jsx)(ChevronDown,", start)
    source = source[:start] + '''\t\t\t\t\t(0, import_jsx_runtime.jsx)("span", {
\t\t\t\t\t\tchildren: effortLabel || (showTierMenu ? serviceTierLabel : t("agent.speed.title"))
\t\t\t\t\t}),
''' + source[end:]
    source = replace_once(source, "supportsReasoning || supportsFast ? /* @__PURE__ */", "supportsReasoning ? /* @__PURE__ */")
    source = replace_once(source, '''compactTierPicker ? (supportsReasoning ? null : renderTierButtons()) :
\t\t\t\tsupportsServiceTier ?''', "showTierMenu ?")
    start = source.index("function ModelSpeedControl(")
    pos = source.index("return /* @__PURE__ */ (0, import_jsx_runtime.jsxs)(Popover, {", start)
    source = source[:pos] + source[pos:].replace(
        "return /* @__PURE__ */ (0, import_jsx_runtime.jsxs)(Popover, {",
        "const settings = /* @__PURE__ */ (0, import_jsx_runtime.jsxs)(Popover, {", 1)
    return replace_once(source, '''\t});
}
function ReasoningEffortControl(''', '''\t});
\treturn toggle ? (0, import_jsx_runtime.jsxs)("div", {
\t\tclassName: "flex items-center gap-0.5",
\t\tchildren: [toggle, settings]
\t}) : settings;
}
function ReasoningEffortControl(''')


def patch_role_speed_toggle(source):
    if 'const acceleratedTier = supportedAccelerationTier(tiers);' in source:
        return source
    source = replace_once(source, "as ModelSpeedControl, ServiceTierBolt }",
                          "as ModelSpeedControl, ServiceTierBolt, SpeedToggle, supportedAccelerationTier }")
    start = source.index('        !tiers.includes("ultrafast") && model?.supportsFastMode', source.index("function WorkRoleSettings("))
    end = source.index('        (!model ||', start)
    section = source[start:end]
    fallback = section[section.index('        tiers.length > 0'):].replace(
        'tiers.length > 0 &&', '!acceleratedTier && tiers.length > 0 &&', 1)
    source = source[:start] + '''        (acceleratedTier || model?.supportsFastMode) && jsx("div", {
            className: "flex items-center justify-between border-t pt-3",
            children: [jsx("span", { className: "font-medium", children: "加速" }), jsx(SpeedToggle, {
                disabled, acceleratedTier,
                enabled: acceleratedTier ? ["fast", "ultrafast"].includes(selectedTier) : mode[role + "Fast"] === true,
                onChange: (enabled) => acceleratedTier
                    ? save("Speed", enabled ? acceleratedTier : "standard") : save("Fast", enabled)
            })]
        }),
''' + fallback + source[end:]
    anchor = 'const selectedTier = model && resolveSupportedServiceTier(model, mode[role + "Speed"] ?? "standard");'
    source = replace_once(source, anchor, anchor + '\n    const acceleratedTier = supportedAccelerationTier(tiers);')
    return replace_once(source, "if (plannerTiers.length) summary.push(WORK_TIER_LABELS[effectiveTier]);",
                        "if (plannerTiers.length && !supportedAccelerationTier(plannerTiers)) summary.push(WORK_TIER_LABELS[effectiveTier]);")
