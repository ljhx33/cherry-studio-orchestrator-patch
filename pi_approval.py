"""Keep RTK's explicit confirmation rules under Pi's Full Access mode."""

from work_mode import replace_once


def patch_pi_approval_main(source):
    source = replace_once(
        source,
        "await require_streamManager.rtkRewrite(command) : void 0;",
        'await require_streamManager.rtkRewrite(command, mode === "bypassPermissions") : void 0;',
    )
    return replace_once(
        source,
        'reason: guard?.reason ?? commandPolicy.reason ?? (globalInstall ?',
        'reason: guard?.reason ?? (rtkAsk ? require_i18n.t("command_approval.permission_required") + " (RTK)" : commandPolicy.reason) ?? (globalInstall ?',
    )


def patch_pi_approval_stream(source):
    source = replace_once(
        source,
        'const version = match[1];\n\t\t\tif (!(0, import_semver.gte)(version, RTK_MIN_VERSION))',
        'const version = match[1];\n\t\t\texecution.supportsDelegatedApproval = version === "1.0.1";\n\t\t\tif (!(0, import_semver.gte)(version, RTK_MIN_VERSION))',
    )
    source = replace_once(
        source,
        'async function rtkRewrite(command) {\n\tconst execution = await getRtkExecution();\n\tif (!execution) return null;',
        '''async function rtkRewrite(command, delegateApproval = false) {
	const execution = await getRtkExecution();
	if (!execution) return null;
	// RTK 1.0.1 delegates missing allow-rule coverage while keeping explicit asks.
	// Cherry still checks both the original and rewritten commands.
	const env = delegateApproval && execution.supportsDelegatedApproval && execution.env.RTK_REWRITE_HOST === void 0
		? { ...execution.env, RTK_REWRITE_HOST: "openclaw" }
		: execution.env;''',
    )
    return replace_once(
        source,
        'executeCommand(execution.path, ["rewrite", command], {\n\t\t\tcapture: true,\n\t\t\tenv: execution.env,',
        'executeCommand(execution.path, ["rewrite", command], {\n\t\t\tcapture: true,\n\t\t\tenv,',
    )
