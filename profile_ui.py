"""Reusable React source for Cherry Orchestrator model-role editing.

The host injects IMPORTS into an existing renderer chunk and inserts
PROFILE_EDITOR_SOURCE where it renders model-role controls. No app files are
modified by this helper.
"""

IMPORTS = '''import { t as orcDefaultModelSelector } from "./DefaultModelSelector-DcAT7H8T.js";
import { t as orcModelSpeedControl } from "./ModelSpeedControl-tZ4-d5HT.js";
import { i as orcUseModels } from "./useModel-Ct57KwE2.js";
import { l as orcUseProviders } from "./useProvider-DOxg3EoA.js";
import { D as orcUseAgentModelFilter } from "./EditDialogShared-C_dFqPG5.js";'''

PROFILE_EDITOR_SOURCE = r'''const OrchestratorProfileFields = ({ profile = {}, onChange, models: suppliedModels, providers: suppliedProviders, compact = false }) => {
  const modelState = orcUseModels(void 0, { fetchEnabled: true });
  const providerState = orcUseProviders({ enabled: true });
  const piDurableFilter = orcUseAgentModelFilter("pi-durable");
  const models = suppliedModels || modelState.models || [];
  const providers = suppliedProviders || providerState.providers || [];
  const labels = { planner: "Orchestrator 模型", executor: "执行器模型" };
  return (0, import_jsx_runtime.jsxs)("div", {
    className: "space-y-4",
    children: ["planner", "executor"].map((role) => {
      const model = models.find((item) => item.id === profile[role]);
      const reasoningKey = `${role}Reasoning`;
      const speedKey = `${role}Speed`;
      const fastKey = `${role}Fast`;
      const tiers = model?.requestControls?.serviceTier?.options || [];
      const speedValue = profile[speedKey] || "standard";
      const fastMode = profile[fastKey] === true;
      return (0, import_jsx_runtime.jsxs)("section", {
        className: "rounded-lg border border-border bg-background p-4 space-y-3",
        children: [
          (0, import_jsx_runtime.jsx)("h3", { className: "text-sm font-semibold", children: labels[role] }),
          (0, import_jsx_runtime.jsx)(orcDefaultModelSelector, {
            model, providers,
            filter: (candidate, provider) => piDurableFilter(candidate, provider) && candidate.capabilities?.includes("function-call"),
            includeAgentOnlyModels: true, compact,
            placeholder: "选择模型",
            onSelect: (selected) => { if (selected?.id) onChange(role, selected.id); }
          }),
          model && (0, import_jsx_runtime.jsx)(orcModelSpeedControl, {
            model,
            reasoningEffort: profile[reasoningKey] || "default",
            serviceTier: speedValue,
            fastMode,
            onReasoningEffortChange: (value) => onChange(reasoningKey, value ?? "default"),
            onServiceTierChange: tiers.length ? (value) => onChange(speedKey, value ?? "standard") : void 0,
            onFastModeChange: model.supportsFastMode === true ? (enabled) => onChange(fastKey, Boolean(enabled)) : void 0
          })
        ]
      }, role);
    })
  });
};'''
