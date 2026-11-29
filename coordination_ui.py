"""Show per-reply planner and executor records in the native usage popover."""


DETAILS = r'''function MessageCoordinationDetails({ message }) {
	const { t, i18n } = useTranslation();
	const { openAgentToolFlow } = useMessageListActions();
	const sessionId = message.topicId?.startsWith("agent-session:") ? message.topicId.slice("agent-session:".length) : "";
	const [trace, setTrace] = (0, import_react.useState)();
	(0, import_react.useEffect)(() => {
		if (!sessionId) return;
		let active = true;
		ipcApi.request("ai.agent.orchestrator.trace", { sessionId, messageId: message.sourceMessageId ?? message.id }).then((result) => {
			if (active) setTrace(result);
		}, () => {
			if (active) setTrace(null);
		});
		return () => { active = false; };
	}, [sessionId, message.id, message.sourceMessageId]);

	const locale = i18n.resolvedLanguage;
	const zh = /^zh(?:-|$)/i.test(locale ?? "");
	const label = (zhValue, enValue) => zh ? zhValue : enValue;
	const heading = label("子任务协作", "Subagent activity");
	const sectionClass = "space-y-2 px-3 py-2 border-t border-border-subtle";
	if (!trace?.tasks?.length) return (0, import_jsx_runtime.jsx)("div", {
		className: sectionClass,
		children: (0, import_jsx_runtime.jsx)("p", {
			className: "text-xs text-muted-foreground",
			children: [heading, trace === void 0 ? t("common.loading") : label("暂时读不到记录", "Records unavailable")].join(" · ")
		})
	});

	const { planner, tasks, parallel } = trace;
	const formatNumber = new Intl.NumberFormat(locale);
	const formatDuration = createDurationFormatter(locale);
	const statuses = {
		completed: t("common.completed"),
		in_progress: t("message.tools.status.running"),
		error: t("message.tools.status.failed"),
		stopped: t("message.tools.cancelled"),
		pending: t("message.tools.pending"),
		unknown: label("状态未记录", "Status unavailable")
	};
	const role = label("主模型", "Main model");
	const mainModel = getMessageListItemModel(message);
	const plannerNames = planner?.modelNames?.length ? planner.modelNames.join(" / ") : mainModel?.name ?? message.modelId;
	const executionLabel = label("执行器", "Executor");
	const missingModel = label("模型未记录", "Model unavailable");
	const numberLabel = zh ? `${formatNumber.format(tasks.length)} 项子任务` : (tasks.length === 1 ? "1 subtask" : `${formatNumber.format(tasks.length)} subtasks`);
	const summary = [
		numberLabel,
		parallel === true ? label("执行器有并行调用", "Executor calls overlapped") : null
	].filter(Boolean).join(" · ");
	const tokenLabel = (value) => t("chat.message.token_details.tokens", { value: formatNumber.format(value) });

	return (0, import_jsx_runtime.jsxs)("section", {
		"aria-label": heading,
		"data-ui": "chat.message-coordination-details",
		className: sectionClass,
		children: [
			(0, import_jsx_runtime.jsxs)("div", {
				className: "flex flex-wrap items-baseline justify-between gap-1.5",
				children: [
					(0, import_jsx_runtime.jsx)("h3", { className: "font-medium text-xs text-foreground", children: heading }),
					summary && (0, import_jsx_runtime.jsx)("span", { className: "text-xs text-muted-foreground", children: summary })
				]
			}),
			(0, import_jsx_runtime.jsx)("p", {
				className: "text-xs text-muted-foreground whitespace-normal",
				children: [role, plannerNames || missingModel].join(" · ")
			}),
			(0, import_jsx_runtime.jsx)("ul", {
				className: "space-y-1.5",
				children: tasks.map((task, index) => {
					const title = task.title || `${label("子任务", "Subtask")} ${formatNumber.format(index + 1)}`;
					const taskModel = task.modelNames?.length ? task.modelNames.join(" / ") : missingModel;
					const usage = [
						Number.isFinite(task.durationMs) ? `${label("模型调用累计", "Model call time")} ${formatDuration(task.durationMs)}` : null,
						Number.isFinite(task.inputTokens) ? `${t("chat.message.token_details.input")} ${tokenLabel(task.inputTokens)}` : null,
						Number.isFinite(task.outputTokens) ? `${t("chat.message.token_details.output")} ${tokenLabel(task.outputTokens)}` : null
					].filter(Boolean).join(" · ");
					const summary = (0, import_jsx_runtime.jsxs)("div", {
						className: "min-w-0 text-xs leading-5",
						children: [
							(0, import_jsx_runtime.jsxs)("div", {
								className: "flex items-start justify-between gap-2",
								children: [
									(0, import_jsx_runtime.jsx)("span", { className: "min-w-0 truncate text-foreground", title, children: title }),
									(0, import_jsx_runtime.jsx)("span", { className: "shrink-0 text-muted-foreground", children: statuses[task.status] ?? statuses.unknown })
								]
							}),
							(0, import_jsx_runtime.jsx)("div", {
								className: "text-muted-foreground whitespace-normal",
								children: [executionLabel, taskModel].join(" · ")
							}),
							usage && (0, import_jsx_runtime.jsx)("div", {
								className: "text-muted-foreground tabular-nums whitespace-normal",
								children: usage
							})
						]
					});
					return (0, import_jsx_runtime.jsx)("li", {
						className: "rounded-lg bg-muted",
						children: openAgentToolFlow && task.toolCallId ? (0, import_jsx_runtime.jsxs)("button", {
							type: "button",
							className: "flex w-full items-start gap-2 text-left rounded-lg px-2 py-1.5 hover:bg-accent focus-visible:outline-ring",
							"aria-label": `${label("查看子任务", "View subtask")} ${title}`,
							onClick: () => openAgentToolFlow({ toolCallId: task.toolCallId, toolName: "subagent", title }),
							children: [
								(0, import_jsx_runtime.jsx)("div", { className: "flex-1 min-w-0", children: summary }),
								(0, import_jsx_runtime.jsx)(ChevronRight, { className: "size-3.5 shrink-0 mt-0.5 text-muted-foreground", "aria-hidden": "true" })
							]
						}) : (0, import_jsx_runtime.jsx)("div", { className: "px-2 py-1.5", children: summary })
					}, task.toolCallId);
				})
			})
		]
	});
}
'''


def patch_coordination_ui(source):
    """Add usage-popover details without modifying ordinary chat statistics."""
    marker = 'function MessageCoordinationDetails({ message }) {'
    if source.count(marker) == 1:
        return source
    if marker in source:
        raise ValueError("Expected at most one coordination component")

    def replace_once(before, after):
        nonlocal source
        if source.count(before) != 1:
            raise ValueError(f"Coordination renderer anchor did not match: {before[:90]!r}")
        source = source.replace(before, after)

    card = "var MessageTokenDetailsCard = ({ message, records = [],"
    replace_once(card, DETAILS + card.replace("message, records", "message, showCoordination, records"))
    card_body = '\t\t}), /* @__PURE__ */ (0, import_jsx_runtime.jsxs)("div", {\n\t\t\tclassName: "space-y-3 border-border-subtle border-t p-3",'
    details = 'showCoordination && (0, import_jsx_runtime.jsx)(MessageCoordinationDetails, { message }, message.id)'
    if card_body in source:
        replace_once(card_body, card_body.replace('\t\t}), ', f'\t\t}}), {details}, '))
        no_stats = '\tif (!stats) return null;\n\tconst { inputTokens, outputTokens } = getMessageTokenUsage(stats);'
    else:
        card_body = '\t\t\t/* @__PURE__ */ (0, import_jsx_runtime.jsxs)("div", {\n\t\t\t\tclassName: "space-y-3 border-border-subtle border-t p-3",'
        replace_once(card_body, f'\t\t\t{details},\n' + card_body)
        no_stats = '\tif (!message.stats && !message.localTurnUsage) return null;'
    replace_once(no_stats, no_stats.replace('return null;', f'return {details} || null;'))
    hover_details = '\t\t\tclassName: "w-[28rem] max-w-(--radix-hover-card-content-available-width) p-0",'
    replace_once(
        hover_details,
        hover_details + '\n\t\t\tstyle: hasNativeSubagent ? { maxHeight: "var(--radix-hover-card-content-available-height)", overflowY: "auto" } : void 0,',
    )
    card_props = '\t\t\t\tmessage,\n\t\t\t\trecords,\n\t\t\t\tshowMoreDetails,'
    replace_once(
        card_props,
        card_props.replace('\t\t\t\trecords,', '\t\t\t\tshowCoordination: isDetailsVisible && hasNativeSubagent && messageKind === "agent-session",\n\t\t\t\trecords,'),
    )
    replace_once(
        'function AssistantMessageTokens({ label, message, onLocate }) {',
        'function AssistantMessageTokens({ label, message, onLocate, hasNativeSubagent }) {',
    )
    replace_once('var MessageTokens = ({ message }) => {', 'var MessageTokens = ({ message, hasNativeSubagent = false }) => {')
    no_tokens = '\tif (!stats) return null;\n\tconst totalTokens = getMessageTokenUsage(stats).totalTokens;'
    if no_tokens in source:
        replace_once(no_tokens, no_tokens.replace('return null;', """return hasNativeSubagent && message.role === "assistant" ?
            (0, import_jsx_runtime.jsx)(AssistantMessageTokens, {
                label: /^zh(?:-|$)/i.test(i18n.resolvedLanguage ?? "") ? "子任务协作" : "Subagent activity",
                message,
                hasNativeSubagent,
                onLocate: () => actions.locateMessage?.(message.id, false)
            }) : null;"""))
    else:
        no_tokens = 'if (totalTokens === void 0 && !hasDetails) return null;'
        replace_once(no_tokens, no_tokens.replace('!hasDetails', '!hasDetails && !hasNativeSubagent'))
    assistant_tokens = '\t\t\tlabel,\n\t\t\tmessage,\n\t\t\tonLocate: locateMessage'
    replace_once(assistant_tokens, assistant_tokens.replace('\t\t\tmessage,', '\t\t\tmessage,\n\t\t\thasNativeSubagent,'))
    footer = 'showMessageTokens && /* @__PURE__ */ (0, import_jsx_runtime.jsx)(MessageTokens, { message })'
    replace_once(
        footer,
        footer.replace('{ message }', '''{
		message,
		hasNativeSubagent: message.role === "assistant" && message.topicId?.startsWith("agent-session:") && !isMessageListItemProcessing(message) &&
			messageParts.some((part) => part.type === "tool-subagent" || part.type === "dynamic-tool" && part.toolName === "subagent")
	}'''),
    )
    return source


def _patch_native_card_visibility(source):
    """Open the trace from the reply card even when the planner handled it alone."""
    from work_mode import replace_once

    marker = 'const numberLabel = !tasks.length ?'
    if marker in source:
        return source
    source = replace_once(source,
        'showCoordination: isDetailsVisible && hasNativeSubagent && messageKind === "agent-session"',
        'showCoordination: isDetailsVisible && messageKind === "agent-session" && message.topicId?.startsWith("agent-session:")')
    source = replace_once(source,
        'style: hasNativeSubagent ? { maxHeight:',
        'style: messageKind === "agent-session" ? { maxHeight:')
    source = replace_once(source,
        'if (!trace?.tasks?.length) return',
        'if (trace === null) return null;\n\tif (!trace) return')
    source = replace_once(source,
        'if (active) setTrace(null);', 'if (active) setTrace({ unavailable: true });')
    source = replace_once(source, 'if (!trace) return', 'if (!trace || trace.unavailable) return')
    source = replace_once(source, 'const numberLabel = zh ?',
        '''const numberLabel = !tasks.length ? label("本轮未调用执行器", "No executor called this turn") : zh ?''')
    source = replace_once(source, 'children: [role, plannerNames || missingModel].join(" · ")',
        '''children: [role, plannerNames || missingModel, !tasks.length && trace.configuredExecutor
                    ? label("已配置执行器", "Configured executor") + " · " + trace.configuredExecutor : null].filter(Boolean).join(" · ")''')
    return source


def patch_native_coordination_card(source):
    from work_mode import replace_once

    if "const followupCount = trace.followupCount" in source:
        return source
    source = _patch_native_card_visibility(source)
    source = replace_once(source, "const numberLabel = !tasks.length ?",
        """const followupCount = trace.followupCount ?? 0;
    const numberLabel = !tasks.length && followupCount ? null : !tasks.length ?""")
    source = replace_once(source, "numberLabel,\n\t\tparallel === true",
        """numberLabel,
        followupCount ? (zh ? `已有子任务跟进请求 ${formatNumber.format(followupCount)} 次` : `${formatNumber.format(followupCount)} subtask follow-up requests`) : null,
        trace.failedFollowups ? (zh ? `其中 ${formatNumber.format(trace.failedFollowups)} 次失败` : `${formatNumber.format(trace.failedFollowups)} failed`) : null,
        parallel === true""")
    return replace_once(source,
        'messageParts.some((part) => part.type === "tool-subagent" || part.type === "dynamic-tool" && part.toolName === "subagent")',
        'messageParts.some((part) => ["tool-subagent", "tool-message_subagent"].includes(part.type) || part.type === "dynamic-tool" && ["subagent", "message_subagent"].includes(part.toolName))')
