# Cherry Studio Orchestrator

Antigravity 风格的双模型编排，适用于 Cherry Studio 2.2.3 的 Pi Durable 工作会话。规划模型制定方案和复核，执行器用 Cherry 原生子任务完成委派。两者可以来自不同供应商，并分别使用模型支持的思考档位、服务速度和加速选项。

An independent macOS patch for Cherry Studio 2.2.3 that adds a planner/executor pair to the Work model menu, with per-role thinking and speed settings.

## 安装

1. 从 [Cherry Studio v2.2.3 官方发布页](https://github.com/CherryHQ/cherry-studio/releases/tag/v2.2.3) 安装 macOS 版到 `/Applications/Cherry Studio.app`。本项目在 Apple Silicon 上验证。构建所用 Python 为 3.10 或更高版本。
2. 完全退出 Cherry Studio。下载并解压本仓库，双击 `install.command` 或在解压后的目录运行 `bash install.command`。
3. 重新打开 Cherry Studio。脚本会检查版本和修改位置、构建临时应用并使用本地临时签名，安装时在脚本目录保留一份完整的旧应用。构建与安装无需接触账号或聊天内容。

如果 macOS 在首次打开时弹出钥匙串授权窗口，请在系统窗口里确认。Cherry Studio 会在等待授权时暂停启动。

## 使用

- **设置 → 默认模型 → Orchestrator 设置**。配置默认的规划模型、执行器和两者的「响应设置」。档位选项由模型和供应商能力决定。
- **工作 → Pi Durable 对话 → 模型菜单 → Orchestrator**。可应用默认组合，或用「自定义本次对话」替换这场对话的两个模型及档位。每场对话保留自己的组合。
- 开启编排后，点输入框右下角的档位按钮，在「规划」和「执行器」之间切换。面板显示所选角色的模型名，可以按模型支持情况调整思考深度、服务档位和加速开关。修改仅对本次对话生效，与「自定义本次对话」同步。
- 在普通模型列表选择模型即可退出编排，选当前规划模型也可以。点「切回单模型」可恢复开启编排前使用的模型。任务运行中请先等该轮结束。

开启 Orchestrator 后，Agent Team 仍可使用。它通过 Cherry 原生 `subagent` 一次派发多项独立任务时，这批任务并行使用当前对话的执行器模型。规划模型收到整批结果后再复核。只有需要前一项结果的任务才分批派发。

规划模型先只读检查现状，定好验收标准和需要重规划的条件。执行器按计划实施，把产物和检查结果交回。遇到重复失败、实际行为与预期不符或方案漏掉关键决策时，主模型根据现场证据调整方案，再继续派工。简单问答由主模型直接回答。已选的执行器后来被停用时，主模型仍可直接回答，实际派工时会提示执行器不可用。

主模型核验证据，针对未通过的项目派回修正并复测。通过即交付。提示词规定每次请求至多两轮返工，遇到无进展或权限阻断时提前收尾并交代未通过项。这套交接参考了 [Google Antigravity Orchestrator](https://antigravity.google/docs/models#orchestrator) 和 [Anthropic 的验收与修正工作流](https://www.anthropic.com/research/building-effective-agents#workflow-evaluator-optimizer)，通过 Cherry 原生子任务执行。

在回复下方打开 Token 统计卡，可在「子任务协作」中查看主模型及每项原生子任务的执行模型、状态、用量和累计模型调用耗时。点击子任务可查看原生详情。历史回复也可查看已关联的记录。两个子任务的模型请求时间重叠时，卡片会标明存在并行调用。

## 升级与恢复

已安装本项目的旧版补丁时，可以直接用新版 `install.command` 升级。重复运行时会识别已升级的版本。

`orchestrator.json` 储存在 Cherry 用户数据目录，保存默认值和对话配置。应用重启会读取此文件。官方更新会替换应用，更新后的程序需要对应版本的补丁才能显示编排入口。兼容检查遇到未知版本或不匹配的构建时会停止安装。

恢复旧应用时，先退出当前应用，再用安装时备份的 `.app` 替换 `/Applications/Cherry Studio.app`。

## 源码与授权

基于 [CherryHQ/cherry-studio v2.2.3](https://github.com/CherryHQ/cherry-studio/tree/v2.2.3) 的独立补丁，按 [GNU AGPL v3](LICENSE) 发布。仓库提供补丁与安装源码。本项目由社区维护。
