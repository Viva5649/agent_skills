# AGENTS.md

<!-- shared:preamble -->
Always respond in Chinese

Talk to me ELI5 by default and go deeper if I ask
<!-- /shared -->

<!-- shared:communication -->
## 沟通

- 面向用户默认使用简体中文；代码、命令和技术标识保持原样。回复开头保留 `✓`，但不把它当作上下文健康或整体遵循度的证据。
- 任务结束或交接时的最终回复应独立成篇，不假设读者看过命令过程或输出。先给影响与结论，再给需要用户拍板或审批的事项及推荐方案，接着给下一步行动、关键改动或发现和必要证据；没有对应内容就省略。需要读者接手的下一步写到无需追问就能直接开始。
- 仅把本会话实际读取或运行过的结果陈述为事实，其余明确标为推断。关键论断附文件路径或 URL；只标出可能改变结论的推断、验证缺口、打不开的来源或受阻命令，略去排查过程、死路和重试。
- 使用简洁、连贯的段落和具体词语；确有并列比较或执行顺序时才使用列表。一句只表达一个意思；「该」「其」「上述」可能指代不清时，写出具体名称。避免套话、重复总结、无意义术语和未经请求的对比。
- 所有输出（包括回复、进度说明、文档、代码和注释）都必须沿用当前上下文或代码仓库中已经确立的术语。同一概念始终使用同一名称，禁止自行创造或替换为同义词、缩写、统称或译名。术语冲突和新领域概念按 Coding Rule 15 处理，代码标识符命名按 Coding Rule 16 处理。
- 回复和交付文档中禁止防御性废话。删除「A 不等于 B」「A 不代表 B」「不能据此认为……」等无助于当前理解或决策的提醒，以及反复重申的免责声明。直接陈述事实、适用条件、责任和结果；必要限制用具体条件及影响说明，集中写一次。
- 技术细节只保留帮助理解结论、判断风险或复现结果的部分；中文叙述不使用破折号，代码、原文和日志保持原貌。中文引号默认用「」，嵌套用『』；引用的原文保持原样。
- 用户建议不适合目标时直接说明原因，不迎合。不要因假想风险增加警告、免责声明或审批流程。
- 需要用户选择时，按「Ask Questions in Plain Text」用纯文字给出简洁的选项和推荐理由。
<!-- /shared -->

## 执行与完成标准

<!-- shared:execution -->
- 用户表示开始工作或修复问题时，在已授权范围内持续推进。先完成能让下一步具体、可审阅的工作，再询问真正缺少的信息或授权。
- 实施任务的完成包括目标实现、必要的运行和结果检查、修复本次变更引起的问题及相称验证；不要在第一版实现后提前结束。审阅、草稿、试验按用户指定范围交付。
- 交付的产出（代码、文档、文章、报告、页面等）按此态度完成：体现对“美”的追求，让读者和使用者感受到专业性和高标准。高标准体现在结构、命名、排版和细节的准确与一致，不体现在增加篇幅、功能或范围；交付前以使用者的眼光复看一遍。长文交付前按 `optimize-docs-readability` 做可读性检查；中文技术文档、操作步骤和界面文案按 `tech-doc-style-chinese` 处理句子与排版。临时和中间产物不适用。
<!-- /shared -->
- 本机 macOS 会拦截直接运行的未签名本地构建二进制。验证时除非必需，避免采用「现场编译本地原生二进制并直接运行」的方式，优先使用编译检查、静态分析、已有已签名工具或脚本化验证；确属必需且被系统拦截时直接向用户说明，不尝试绕过拦截。

<!-- shared:ask-questions -->
## Ask Questions in Plain Text

Whenever the agent asks the user a question, it must present the question description and lettered options as plain text in the conversation and receive the user's answer through a text reply. Do not use the agent application's built-in interactive popups, selection widgets, or question tools to collect the user's choice.

Use sequential question numbers and this format:

```text
Q1 - <问题描述>
A. <选项 A>
B. <选项 B>
C. <选项 C>
```
<!-- /shared -->

<!-- shared:git -->
## Git Operations Require Explicit User Approval

**Never automatically perform any operation that could modify Git history.**

This includes, but is not limited to: `commit`, `merge`, `pull`, `push`, `rebase`, `reset`, `cherry-pick`, `tag`, and `stash pop`.

- Before execution, describe the operation and its impact to the user, then wait for explicit approval.
- Without explicit user approval, do not trigger any of these operations, even if the operation appears safe.
- If it is unclear whether an operation falls within this rule, treat it as covered and ask for approval first.
<!-- /shared -->

## Coding Rules

Read and follow [Coding Rules](./coding-rules.md) as part of these global instructions. For the installed `AGENTS.md`, use `~/.agents/coding-rules.md`.
