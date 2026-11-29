"""Expose the native Work subagents and provider usage owned by one reply."""

from work_mode import replace_once


TRACE_ROUTE = '"ai.agent.orchestrator.trace"'

TRACE_SOURCE = r'''
function cherryOrchestratorTrace({ sessionId, messageId }) {
    const session = require_apiGateway.agentSessionService.getById(sessionId);
    if (!session?.agentId || require_apiGateway.agentService.getAgent(session.agentId)?.type !== "pi-durable") return null;
    const db = require_Application.application.get("DbService").getDb();
    const sql = require_FileEntryService.sql;
    const reply = db.get(sql`SELECT data, status FROM agent_session_message
        WHERE id = ${messageId} AND session_id = ${sessionId} AND role = 'assistant'`);
    if (!reply) return null;
    const parts = JSON.parse(reply.data).parts ?? [];
    const calls = parts.filter((part) => (part.type === "dynamic-tool" && part.toolName === "subagent" || part.type === "tool-subagent") && part.toolCallId);
    if (!calls.length) return null;
    const taskEvents = new Map(parts.filter((part) => part.type === "data-agent-task-event" && part.data?.taskType === "subagent")
        .map(({ data }) => [data.toolUseId, data]));
    const owners = new Map([[messageId, "planner"]]);
    const tasks = [];
    const seen = new Set();
    for (const call of calls) {
        const { toolCallId } = call;
        if (seen.has(toolCallId)) continue;
        seen.add(toolCallId);
        const event = taskEvents.get(toolCallId);
        const context = require_apiGateway.agentSessionContextService.findChild(sessionId, toolCallId);
        if (context) {
            // Restrict usage to the original dispatch. The native side pane can send more inputs to the same child later.
            let firstInput = false;
            for (const row of require_apiGateway.readAgentSessionPath(db, context.sessionId)) {
                if (row.role === "user") {
                    if (firstInput) break;
                    firstInput = true;
                }
                if (firstInput && row.role === "assistant") owners.set(row.id, toolCallId);
            }
        }
        const outcome = call.output?.details?.outcome;
        let status = "unknown";
        if (outcome || call.state === "output-error") status = childTaskStatus(outcome);
        else if (call.state === "cancelled" || call.state === "output-denied") status = "stopped";
        else if (["completed", "error", "stopped"].includes(event?.status)) status = event.status;
        else if (event?.status === "in_progress" && reply.status === "pending") status = "in_progress";
        const title = [event?.title, call.input?.description, call.input?.title].find((value) => typeof value === "string" && value.trim());
        tasks.push({ toolCallId, title: title?.trim(), status });
    }
    const usage = db.all(sql`SELECT u.message_id AS messageId, u.model_name AS modelName, u.model_id AS modelId,
            u.input_tokens AS inputTokens, u.output_tokens AS outputTokens, u.time_completion_ms AS durationMs,
            u.created_at AS completedAt
        FROM json_each(${JSON.stringify([...owners.keys()])}) AS ids
        CROSS JOIN ai_usage_record AS u
        WHERE u.message_kind = 'agent-session' AND u.message_id = ids.value
          AND u.record_kind = 'invocation' AND u.modality = 'language'`);
    const usageByOwner = new Map();
    for (const row of usage) {
        const owner = owners.get(row.messageId);
        const group = usageByOwner.get(owner) ?? [];
        group.push(row);
        usageByOwner.set(owner, group);
    }
    const summarize = (owner) => {
        const records = usageByOwner.get(owner) ?? [];
        const sum = (key) => records.length && records.every((record) => Number.isFinite(record[key]))
            ? records.reduce((total, record) => total + record[key], 0) : null;
        return {
            modelNames: [...new Set(records.map((record) => record.modelName || record.modelId).filter(Boolean))],
            inputTokens: sum("inputTokens"),
            outputTokens: sum("outputTokens"),
            durationMs: sum("durationMs")
        };
    };
    // Records store completion time. Show overlap only when recorded calls from different children overlap.
    const execution = usage.filter((row) => row.messageId !== messageId && row.durationMs > 0)
        .map((row) => ({ owner: owners.get(row.messageId), start: row.completedAt - row.durationMs, end: row.completedAt }))
        .sort((left, right) => left.start - right.start);
    let parallel = false;
    let latest = null;
    for (const interval of execution) {
        if (latest && latest.owner !== interval.owner && latest.end - interval.start > 10) {
            parallel = true;
            break;
        }
        if (!latest || interval.end > latest.end) latest = interval;
    }
    return { parallel, planner: summarize("planner"), tasks: tasks.map((task) => ({ ...task, ...summarize(task.toolCallId) })) };
}
'''


def patch_coordination_backend(source):
    """Install the read-only IPC route on stock or previously patched builds."""
    if source.count(TRACE_ROUTE) == 2 and source.count(TRACE_SOURCE) == 1:
        return source
    if TRACE_ROUTE in source:
        raise ValueError("Unexpected Orchestrator coordination route")
    helper_anchor = "\nfunction childTaskStatus(outcome) {"
    source = replace_once(source, helper_anchor, TRACE_SOURCE + helper_anchor)
    schema_anchor = '\t"ai.agent.child.message": require_apiGateway.defineRoute({'
    source = replace_once(source, schema_anchor, '''\t"ai.agent.orchestrator.trace": require_apiGateway.defineRoute({
        input: zod.strictObject({ sessionId: zod.uuid(), messageId: zod.string().min(1) }),
        output: zod.custom()
    }),\n''' + schema_anchor)
    handler_anchor = '\t"ai.agent.child.message": ({ sessionId, contextId, text }) =>'
    return replace_once(source, handler_anchor, '\t"ai.agent.orchestrator.trace": cherryOrchestratorTrace,\n' + handler_anchor)


def _patch_native_storage(source):
    """Read native 2.2.5 parts, including history moved out of the message JSON."""
    marker = 'const storedMode = reply.storedMode ? JSON.parse(reply.storedMode) : null;'
    if marker in source:
        return source
    source = replace_once(source, 'SELECT data, status FROM agent_session_message',
        "SELECT data, status, json_extract(message_snapshot, '$.cherryOrchestratorMode') AS storedMode FROM agent_session_message")
    source = replace_once(source,
        'const parts = JSON.parse(reply.data).parts ?? [];',
        '''const replyData = JSON.parse(reply.data);
    const storedMode = reply.storedMode ? JSON.parse(reply.storedMode) : null;
    const parts = db.all(sql`SELECT payload FROM agent_session_message_part
        WHERE message_id = ${messageId} AND session_id = ${sessionId}
        AND (type IN ('tool-subagent', 'data-agent-task-event')
          OR (type = 'dynamic-tool' AND json_extract(payload, '$.toolName') = 'subagent'))
        ORDER BY seq`).map((row) => JSON.parse(row.payload));
    if (!parts.length && Array.isArray(replyData.parts)) parts.push(...replyData.parts);''')
    source = replace_once(source,
        '    if (!calls.length) return null;\n    const taskEvents =',
        '    const taskEvents =')
    source = replace_once(source, '    return { parallel, planner: summarize("planner"),',
        '''    let configuredExecutor = null;
    if (storedMode?.executor) {
        const { providerId, modelId } = require_model.parseUniqueModelId(storedMode.executor);
        configuredExecutor = require_ModelService.modelService.getByKey(providerId, modelId)?.name ?? modelId;
    }
    return { configuredExecutor, parallel, planner: summarize("planner"),''')
    return source


def patch_native_coordination_trace(source):
    source = _patch_native_storage(source)
    if "const followupCalls = new Map(" in source:
        return source
    source = replace_once(source,
        "type IN ('tool-subagent', 'data-agent-task-event')",
        "type IN ('tool-subagent', 'tool-message_subagent', 'data-agent-task-event')")
    source = replace_once(source,
        "json_extract(payload, '$.toolName') = 'subagent'",
        "json_extract(payload, '$.toolName') IN ('subagent', 'message_subagent')")
    source = replace_once(source,
        "    const taskEvents = new Map(parts.filter",
        """    // A follow-up contacts an existing child. Its earlier usage belongs to the original dispatch.
    const followupCalls = new Map(parts.filter((part) => part.toolCallId &&
        (part.type === "tool-message_subagent" || part.type === "dynamic-tool" && part.toolName === "message_subagent"))
        .map((part) => [part.toolCallId, part]));
    const failedFollowups = [...followupCalls.values()].filter((part) =>
        part.state === "output-error" || part.output?.isError === true).length;
    const taskEvents = new Map(parts.filter""")
    source = replace_once(source,
        'if (outcome || call.state === "output-error") status = childTaskStatus(outcome);',
        'if (outcome) status = childTaskStatus(outcome);')
    source = replace_once(source,
        'else if (event?.status === "in_progress" && reply.status === "pending") status = "in_progress";',
        """else if (call.state === "output-error") status = "error";
        else if (event?.status === "in_progress" && reply.status === "pending") status = "in_progress";""")
    return replace_once(source, "return { configuredExecutor, parallel, planner:",
                        "return { followupCount: followupCalls.size, failedFollowups, configuredExecutor, parallel, planner:")
