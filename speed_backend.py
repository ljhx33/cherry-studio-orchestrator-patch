"""Add speed controls for direct OpenAI and explicitly configured gateways."""

import json
from pathlib import Path
import re
from uuid import UUID

from work_mode import replace_once


TIERS = '"standard",\n\t"auto",\n\t"fast",\n\t"flex"'
TIER_ENUM = TIERS + ',\n\t"ultrafast"'

SOL_CONTROL = r'''
const cherryDirectSolSpeed = {
	default: "standard",
	options: ["standard", "fast", "ultrafast"],
	wire: {
		delivery: { type: "request-body", key: "service_tier" },
		values: { standard: "default", fast: "fast", ultrafast: "ultrafast" }
	}
};
function cherryResolveDirectSolSpeed(provider, modelId, endpoint) {
	if (modelId !== "gpt-6.2-sol" || endpoint !== "openai-responses") return;
	const baseUrl = provider.endpointConfigs?.[endpoint]?.baseUrl;
	const direct = baseUrl
		? /^https:\/\/api\.openai\.com(?:\/v1)?\/?$/i.test(baseUrl)
		: provider.id === "openai" && provider.presetProviderId !== null;
	if (direct) return cherryDirectSolSpeed;
}
'''


def patch_tier_enum(source):
    selector = 'var ServiceTierSelectionSchema = '
    start = source.index(selector)
    end = source.index(']);', start)
    block = source[start:end]
    if TIER_ENUM not in block:
        source = source[:start] + replace_once(block, TIERS, TIER_ENUM) + source[end:]
    return source


def read_gateway_speed():
    path = Path.home() / "Library/Application Support/CherryStudio/gateway-speed.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.keys() - {"openai_responses", "google_generate_content"}:
        raise ValueError(f"Invalid gateway speed configuration: {path}")
    return {key: str(UUID(value)) for key, value in data.items()}


def patch_gateway_model_service(source, gateways):
    pattern = r'^function cherryResolveDirectSolSpeed\(provider, modelId, endpoint\) \{[\s\S]*?^\}'
    if gateways is None:
        return source
    current, = re.findall(pattern, source, re.M)
    resolver, = re.findall(pattern, SOL_CONTROL, re.M)
    if openai := gateways.get("openai_responses"):
        resolver = replace_once(resolver, 'if (direct) return cherryDirectSolSpeed;',
                                f'if (direct || provider.id === "{openai}") return cherryDirectSolSpeed;')
    if google := gateways.get("google_generate_content"):
        anchor = 'function cherryResolveDirectSolSpeed(provider, modelId, endpoint) {'
        resolver = replace_once(resolver, anchor, anchor + f"""
	if (provider.id === "{google}" && endpoint === "google-generate-content" &&
		(modelId === "gemini-4-hydrogen" || modelId === "gemini-4-neon")) {{
		return {{
			default: "standard",
			options: ["standard", "fast"],
			wire: {{
				delivery: {{ type: "request-body", key: "serviceTier" }},
				values: {{ standard: "standard", fast: "priority" }}
			}}
		}};
	}}""")
    return replace_once(source, current, resolver)


def patch_model_service(source):
    source = patch_tier_enum(source)
    if 'function cherryResolveDirectSolSpeed(' in source:
        return source
    anchor = 'function resolveChatEndpointType(endpointTypes, defaultChatEndpoint) {'
    source = replace_once(source, anchor, SOL_CONTROL + anchor)
    anchor = 'resolveServiceTierControlForModelData(context, registryOverride) {'
    source = replace_once(source, anchor,
        'resolveServiceTierControlForModelData(context, registryOverride, modelId, modelEndpoints) {')
    anchor = '\t\tconst endpointControl = endpointType ? profileProvider?.endpointConfigs?.[endpointType]?.requestControls?.serviceTier : void 0;'
    source = replace_once(source, anchor, '''		const directEndpoint = resolveChatEndpointType(modelEndpoints ?? registryOverride?.endpointTypes, context.defaultChatEndpoint ?? profileProvider?.defaultChatEndpoint ?? void 0);
		const direct = cherryResolveDirectSolSpeed(context, modelId, directEndpoint);
		if (direct) return direct;
''' + anchor)
    anchor = '\t\tconst endpointControl = profileProvider?.endpointConfigs?.[effectiveEndpoint]?.requestControls?.serviceTier;'
    source = replace_once(source, anchor, '''		const direct = cherryResolveDirectSolSpeed(provider, getRawModelId(model), effectiveEndpoint);
		if (direct) return direct;
''' + anchor)
    source = replace_once(source, 'resolveModel(providerContext, modelId) {',
                                   'resolveModel(providerContext, modelId, modelEndpoints) {')
    anchor = '\t\tconst presetProvider = this.resolveProviderPreset(providerContext.id, providerContext.presetProviderId);\n\t\tif (presetProvider?.modelResolution?.source === "provider") return {'
    source = replace_once(source, anchor, anchor + '''
		serviceTierControl: this.resolveServiceTierControlForModelData(providerContext, null, modelId, modelEndpoints),''')
    anchor = '\t\t\t\tisEnabled: true,\n\t\t\t\tisHidden: false\n\t\t\t},\n\t\t\treasoningProfile: resolveReasoningProfileFromRegistry({'
    source = replace_once(source, anchor, '''				isEnabled: true,
				isHidden: false,
				requestControls: (() => {
					const control = this.resolveServiceTierControlForModelData(providerContext, null, modelId, modelEndpoints);
					return control ? { serviceTier: projectServiceTierControl(control) } : void 0;
				})()
			},
			reasoningProfile: resolveReasoningProfileFromRegistry({''')
    source = replace_once(source, 'serviceTierControl: this.resolveServiceTierControlForModelData(providerContext, registryOverride)',
                                   'serviceTierControl: this.resolveServiceTierControlForModelData(providerContext, registryOverride, modelId, modelEndpoints)')
    anchor = 'providerRegistryService.resolveModel(providerContext, row.modelId);'
    source = replace_once(source, anchor, 'providerRegistryService.resolveModel(providerContext, row.modelId, row.endpointTypes);')
    anchor = '\t\t\ttry {\n\t\t\t\tconst { providerModel, presetModel, registryOverride, reasoningProfile, serviceTierControl } = providerRegistryService.resolveModel(providerContext, modelId);'
    source = replace_once(source, anchor, anchor.replace('providerContext, modelId);', 'providerContext, modelId, row.endpointTypes);'))
    return source


def patch_stream_manager(source):
    if 'observeDirectSolSpeed' in source:
        return source
    source = replace_once(source, '\tif (request.fastMode === true && require_ModelService.isSupportFastMode(provider, model) && provider.fastMode.transport === "openai-priority") {',
        '\tif (!serviceTierControl?.options.includes("ultrafast") && request.fastMode === true && require_ModelService.isSupportFastMode(provider, model) && provider.fastMode.transport === "openai-priority") {')
    anchor = '\t\tmaxRetries: maxRetries ?? 0,\n\t\t...stopWhen && { stopWhen },'
    source = replace_once(source, anchor, '''		maxRetries: maxRetries ?? 0,
		observeDirectSolSpeed: serviceTierControl?.options.includes("ultrafast") === true,
		...stopWhen && { stopWhen },''')
    anchor = '''function attachUsageObserver(agent) {
	let total = ZERO_USAGE;
	agent.on("onStart", () => {
		total = ZERO_USAGE;
	});
	agent.on("onStepFinish", (step) => {
		if (!step.usage) return;
		total = mergeUsage(total, step.usage);
		agent.write({
			type: "message-metadata",
			messageMetadata: { stats: usageToStats(total) }
		});
	});
}'''
    source = replace_once(source, anchor, '''function attachUsageObserver(agent) {
	let total = ZERO_USAGE;
	const actualServiceTiers = agent.params.options?.observeDirectSolSpeed ? new Set() : null;
	agent.on("onStart", () => {
		total = ZERO_USAGE;
		actualServiceTiers?.clear();
	});
	agent.on("onStepFinish", (step) => {
		if (!step.usage) return;
		total = mergeUsage(total, step.usage);
		if (actualServiceTiers) {
			const tier = step.providerMetadata?.openai?.serviceTier;
			actualServiceTiers.add(tier === "priority" ? "fast" : typeof tier === "string" && tier !== "auto" && tier ? tier : null);
		}
		agent.write({
			type: "message-metadata",
			messageMetadata: {
				stats: usageToStats(total),
				...actualServiceTiers ? { actualServiceTiers: [...actualServiceTiers] } : {}
			}
		});
	});
}''')
    anchor = '\t\t\t\tparts,\n\t\t\t\t...this.opts.turnOptions ? { turnOptions: this.opts.turnOptions } : {}'
    return replace_once(source, anchor, '''				parts,
				...finalMessage?.metadata?.actualServiceTiers?.length ? { actualServiceTiers: finalMessage.metadata.actualServiceTiers } : {},
				...this.opts.turnOptions ? { turnOptions: this.opts.turnOptions } : {}''')


def patch_native_gateway(source):
    """Attribute completed provider calls using the native usage reply IDs."""
    if 'captureActualServiceTiers' in source:
        return source
    anchor = '\tpending = /* @__PURE__ */ new Map();\n\tclosed = false;\n\tcapture(responseId) {'
    source = replace_once(source, anchor, """	pending = /* @__PURE__ */ new Map();
	actualServiceTiers = new Map();
	closed = false;
	captureActualServiceTiers(responseId, tiers) {
		if (this.closed || !tiers?.length) return;
		const observed = this.actualServiceTiers.get(responseId) ?? new Set();
		for (const tier of tiers) observed.add(tier);
		this.actualServiceTiers.set(responseId, observed);
	}
	readActualServiceTiers(messageId) {
		const observed = new Set();
		for (const [responseId, tiers] of this.actualServiceTiers) {
			if (this.owners.get(responseId)?.messageId !== messageId) continue;
			for (const tier of tiers) observed.add(tier);
		}
		return [...observed];
	}
	clearActualServiceTiers(messageId) {
		for (const responseId of this.actualServiceTiers.keys()) {
			if (this.owners.get(responseId)?.messageId === messageId) this.actualServiceTiers.delete(responseId);
		}
	}
	capture(responseId) {""")
    anchor = '\t\tthis.closed = true;\n\t\tthis.pending.clear();'
    source = replace_once(source, anchor, anchor + '\n\t\tthis.actualServiceTiers.clear();')
    anchor = '...correlation ? { recordInvocation: attribution.capture(correlation) } : {}'
    source = replace_once(source, anchor, '''...correlation ? {
				recordInvocation: attribution.capture(correlation),
				recordActualServiceTiers: (tiers) => attribution.captureActualServiceTiers(correlation, tiers)
			} : {}''')
    anchor = '\t\tconst messageId = finalMessage?.id ?? this.opts.assistantMessageId;\n\t\tconst placement = this.opts.partPlacement?.(messageId);'
    source = replace_once(source, anchor, anchor + '''
		const actualServiceTiers = finalMessage?.metadata?.actualServiceTiers ?? this.opts.actualServiceTiers?.(messageId);''')
    anchor = '\t\t\t\t\tdata: { parts },\n\t\t\t\t\tmodelId: this.opts.modelId,'
    source = replace_once(source, anchor, '''					data: {
						parts,
						...actualServiceTiers?.length ? { actualServiceTiers } : {}
					},
					modelId: this.opts.modelId,''')
    anchor = '\t\t\tbackend: new AgentSessionMessageBackend({\n\t\t\t\tsessionId: entry.sessionId,'
    source = replace_once(source, anchor, anchor + '''
				actualServiceTiers: (messageId) => entry.usageAttribution?.readActualServiceTiers(messageId),''')
    anchor = '\t\t\t\t\tentry.usageAttribution?.flush(assistantMessageId);'
    source = replace_once(source, anchor, anchor + '\n\t\t\t\t\tentry.usageAttribution?.clearActualServiceTiers(assistantMessageId);')
    anchor = '\t\tonDone: () => {\n\t\t\tif (closed) return;\n\t\t\ttry {\n\t\t\t\twrite(adapter.finalizeEvents());'
    return replace_once(source, anchor, '''		onDone: (result) => {
			if (closed) return;
			try {
				usageContext?.recordActualServiceTiers?.(result.finalMessage?.metadata?.actualServiceTiers);
				write(adapter.finalizeEvents());''')


def patch_gateway_stream(source, gateways):
    if gateways is None:
        return source
    # Replace the legacy unscoped cleanup as well as this patch's earlier copies.
    pattern = re.compile(
        r'^[ \t]+if \(.*endpointType === "google-generate-content".*'
        r'serviceTierControl\.wire\.delivery\.key === "serviceTier"\) \{\n'
        r'[ \t]+delete bodyParams\.service_tier;\n'
        r'[ \t]+if \(bodyParams\.serviceTier === "standard"\) delete bodyParams\.serviceTier;\n'
        r'[ \t]+\}\n', re.M)
    source = pattern.sub("", source)
    if not (google := gateways.get("google_generate_content")):
        return source
    anchor = '\t}\n\tconst callOverrides = request.callOverrides;'
    return replace_once(source, anchor, f"""		if (provider.id === "{google}" && endpointType === "google-generate-content" && serviceTierControl.wire.delivery.key === "serviceTier") {{
			delete bodyParams.service_tier;
			if (bodyParams.serviceTier === "standard") delete bodyParams.serviceTier;
		}}
""" + anchor)


def patch_speed_backend(paths, read):
    """Return replacements against the current ASAR overlay."""
    replacements = {}
    gateways = read_gateway_speed()
    for asset_prefix, patch in (
        ("model-", patch_tier_enum),
        ("ModelService-", lambda source: patch_gateway_model_service(patch_model_service(source), gateways)),
        ("streamManager-", lambda source: patch_gateway_stream(patch_stream_manager(source), gateways)),
    ):
        matches = [path for path in paths if path.startswith("out/main/" + asset_prefix) and path.endswith(".js")]
        if len(matches) != 1:
            raise ValueError(f"Expected one main asset matching {asset_prefix}: {matches}")
        path = matches[0]
        original = read(path).decode()
        updated = patch(original)
        if updated != original:
            replacements[path] = updated.encode()
    main = "out/main/main.js"
    original = read(main).decode()
    updated = patch_native_gateway(original)
    if updated != original:
        replacements[main] = updated.encode()
    return replacements
