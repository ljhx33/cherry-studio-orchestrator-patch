# Cherry Studio Orchestrator

Antigravity 风格的双模型编排，适用于 Cherry Studio 2.2.3 和 2.2.5 的 Pi Durable 工作会话。规划模型制定方案和复核，执行器用 Cherry 原生子任务完成委派。两者可以来自不同供应商，并分别使用模型支持的思考档位、服务速度和加速选项。

An independent macOS patch for Cherry Studio 2.2.3 and 2.2.5 that adds a planner/executor pair to the Work model menu, with per-role thinking and speed settings.

## 安装

1. 从 [Cherry Studio 官方发布页](https://github.com/CherryHQ/cherry-studio/releases) 安装受支持的 macOS 版到 `/Applications/Cherry Studio.app`。构建所用 Python 为 3.10 或更高版本。
2. 完全退出 Cherry Studio。下载并解压本仓库，双击 `install.command` 或在解压后的目录运行 `bash install.command`。
3. 重新打开 Cherry Studio。脚本会检查版本和修改位置、构建临时应用并在本机为其签名。安装确认成功后会清理临时包，切换失败时会尝试恢复旧应用。构建与安装无需接触账号或聊天内容。

补丁版使用本地签名。首次打开时，macOS 可能要求在「系统设置 → 隐私与安全性」中对这个应用选择「仍要打开」。已有固定签名脚本的用户，可以用环境变量 `CHERRY_SIGNING_TOOL` 指定它的绝对路径。

## 使用

- **设置 → 默认模型 → Orchestrator 设置**。配置默认的规划模型、执行器和两者的「响应设置」。档位选项由模型和供应商能力决定。
- **工作 → Pi Durable 对话 → 模型菜单 → Orchestrator**。可应用默认组合，或用「自定义本次对话」替换这场对话的两个模型及档位。每场对话保留自己的组合。在 2.2.5 中，移入回收站会保留组合，永久删除会话时会清理对应组合。
- 开启编排后，点输入框右下角的档位按钮，在「规划」和「执行器」之间切换。面板显示所选角色的模型名，可以按模型支持情况调整思考深度、服务档位和加速开关。修改仅对本次对话生效，与「自定义本次对话」同步。
- 在普通模型列表选择模型即可退出编排，选当前规划模型也可以。点「切回单模型」可恢复开启编排前使用的模型。任务运行中请先等该轮结束。
- 2.2.5 可在工作会话或普通对话菜单中选择「复制 → 会话 ID」。直连 OpenAI Responses 的 GPT-6.2 Sol 支持 Standard、Fast 和 Ultrafast。回复的用量详情可显示服务端返回的实际档位。

开启 Orchestrator 后，Agent Team 仍可使用。它通过 Cherry 原生 `subagent` 一次派发多项独立任务时，这批任务并行使用当前对话的执行器模型。规划模型收到整批结果后再复核。只有需要前一项结果的任务才分批派发。

在 2.2.5 中，开启编排时，主模型看到的派工工具只列出它能决定的选项。执行器模型取自当前组合，子任务使用独立上下文。

规划模型先只读检查现状，定好验收标准和需要重规划的条件。执行器按计划实施，把产物和检查结果交回。遇到重复失败、实际行为与预期不符或方案漏掉关键决策时，主模型根据现场证据调整方案，再继续派工。简单问答、短改写和需要统一口吻的一小段文稿由主模型直接完成。对于能独立核验的多份交付物或批量核对，规划模型可把其中有实质工作量的部分交给执行器，再核对并整合结果。已选的执行器后来被停用时，主模型仍可直接回答，实际派工时会提示执行器不可用。

主模型核验证据，针对未通过的项目派回修正并复测。通过即交付。提示词规定每次请求至多两轮返工，遇到无进展或权限阻断时提前收尾并交代未通过项。这套交接参考了 [Google Antigravity Orchestrator](https://antigravity.google/docs/models#orchestrator) 和 [Anthropic 的验收与修正工作流](https://www.anthropic.com/research/building-effective-agents#workflow-evaluator-optimizer)，通过 Cherry 原生子任务执行。

在回复下方打开 Token 统计卡，可在「子任务协作」中查看主模型及每项原生子任务的执行模型、状态、用量和累计模型调用耗时。点击子任务可查看原生详情。向已有子任务发送的跟进单独计数，卡片也会区分手动停止和执行失败。2.2.5 可查看历史回复的实际派工记录。主模型独立回答时，卡片显示「本轮未调用执行器」。新版会为新回复记录当时启用的组合。两个子任务的模型请求时间重叠时，卡片会标明存在并行调用。

## 升级与恢复

已安装本项目的旧版补丁时，可以直接用新版 `install.command` 升级。重复运行时会识别已升级的版本。

`orchestrator.json` 储存在 Cherry 用户数据目录，保存默认值和对话配置。应用重启会读取此文件。官方更新会替换应用，更新后的程序需要对应版本的补丁才能显示编排入口。兼容检查遇到未知版本或不匹配的构建时会停止安装。

要恢复官方版，退出 Cherry Studio 后重新安装对应版本。会话和设置保存在用户数据目录。

## 源码与授权

适配 [CherryHQ/cherry-studio](https://github.com/CherryHQ/cherry-studio) 2.2.3 和 2.2.5 的独立补丁，按 [GNU AGPL v3](LICENSE) 发布。仓库提供补丁与安装源码。本项目由社区维护。
