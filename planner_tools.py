"""Project the native subagent's effective controls into the planner's request."""

from work_mode import replace_once


PROJECT_TOOLS = '''function cherryPlannerTools(tools) {
    if (!tools?.some(tool => tool.name === "subagent")) return tools;
    return tools.map(tool => {
        if (tool.name !== "subagent") return tool;
        const schema = tool.parameters;
        if (!schema?.properties?.description || !schema.properties.prompt) return tool;
        if (schema.required?.some(key => ["model", "fork", "background"].includes(key))) return tool;
        const {model, fork, background, ...properties} = schema.properties;
        return {
            ...tool,
            description: "Delegate one self-contained task to the configured executor in a fresh context. Include the goal and necessary sources. Start independent calls together; each waits for its final report.",
            parameters: {...schema, properties}
        };
    });
}
'''


def patch_planner_tools(source, *, preserve_background=False):
    """Change only the root planner's outgoing tool declarations, including replay."""
    binding = 'orchestratorRequestControls: () => cherryOrchestratorRequestControls(input, host.orchestratorMode, "planner")'
    replay = "function preparePiReplay(context, model, routeId) {"
    native_role = 'if (message.role !== "assistant") return message;\n\t\tconst sourceRoute = message.cherryReplayRouteId;'
    planner_role = '''if (plannerMode && message.role === "system" && message.toolsAdded) {
            const toolsAdded = cherryPlannerTools(message.toolsAdded);
            return toolsAdded === message.toolsAdded ? message : {...message, toolsAdded};
        }
        ''' + native_role
    replay_end = "...context,\n\t\tmessages\n\t};\n}\n//#endregion\n//#region src/main/ai/runtime/pi/gatewayModelBinding.ts"
    projection = PROJECT_TOOLS
    if preserve_background:
        projection = projection.replace("fork, background, ...properties", "fork, ...properties").replace(
            "Start independent calls together; each waits for its final report.",
            "Start independent calls together. Wait in the foreground when you need the result. "
            "Use background only while you have independent work, and review the report before delivery.",
        )
    edits = (
        (binding, 'cherryPlannerMode: () => Boolean(host.orchestratorMode?.executor),\n                ' + binding),
        (replay, projection + "function preparePiReplay(context, model, routeId, plannerMode) {"),
        ("streamSimple(model, preparePiReplay(context, model, routeId), {",
         "streamSimple(model, preparePiReplay(context, model, routeId, input.cherryPlannerMode?.()), {"),
        (native_role, planner_role),
        (replay_end, replay_end.replace("...context,", "...context,\n\t\t...(plannerMode && context.tools && {tools: cherryPlannerTools(context.tools)}),")),
    )
    if all(source.count(after) == 1 for _, after in edits):
        return source
    for before, after in edits:
        source = replace_once(source, before, after)
    return source
