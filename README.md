# agent_skills

个人 Agent Skill 仓库。收录自建 skill，并以 git submodule 方式聚合常用的外部 skill 库。

本文档记录本机（macOS）当前的 skill 全貌，分三层：仓库自建、全局安装、项目级。全局安装的 skill 由 [`skillctl`](#六用-skillctl-管理全局-skill) 按仓库根目录的 `skills.json` 安装，来源仓库以它为准。

- 自建 skill：18 个（`skills/`）
- 全局安装：73 个（`~/.agents/skills/`，`~/.claude/skills/` 和 `~/.gemini/config/skills/` 下是指向它的软链接）
- 项目级：6 个（`personal_ai_infrastructure/.claude/skills/`）
- 外部聚合：7 个仓库，共 200 个 skill（`third_party/`）
- 规则文件：3 份（`rules/`），跨机器共用，见「七」

---

## 一、仓库自建 skill（`skills/`）

| Skill | 用途 | 源仓库 | 全局已装 |
|---|---|---|:---:|
| `audit-docs-landscape` | 仓库级文档全景审计。找出文档缺口、导航与可发现性问题，梳理新人阅读路径；单篇文档的可读性交给 `optimize-docs-readability` | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `clarify-life-direction` | 人生方向澄清。回溯经历、澄清愿景、定义反愿景、倒推路径，把「不知道自己想要什么」变成可执行方向 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `clarify-thought` | 命题分解与决策澄清。维特根斯坦 + 苏格拉底 + 波兰尼三层架构，把模糊想法拆成精准指令或清晰决策 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills)（原作者 riiiku） | ✅ |
| `create-blueprint` | 生成工程蓝图风格技术图表，支持箭头、连线、关系标注，用于架构图与流程图 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ❌ |
| `create-system-diagram` | 创建、更新和检查 HTML/SVG 架构图、流程图与数据流图，先选图类型，再按内容启用多视角、性能、资源、配置差异与交互规则，默认交付静态 HTML | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `creator-signal-digest` | 创作者信号雷达周报。扫描中文圈/英语圈 AI 创作者账号，筛选 AI 实操与副业信号 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ❌ |
| `deep-research-with-verification` | 带独立事实核查的深度研究。完整复用 `hv-analysis` 的研究流程，初稿后追加独立核查与修复，以 Markdown 交付 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `dispatch-codex-worker` | 让主控 agent 担任架构师与验收员，通过任务契约把编码、重构、缺陷修复和只读调研派发给本地 Codex CLI，独立审查 diff 并按需返工 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `execute-tickets` | 按依赖顺序执行已准备好的实现 ticket，逐张实现、验证、评审，支持多仓库和中断后续跑 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `explain-concept` | 概念通俗讲解与可视化。输出生活化例子、记忆方法，适合时按概念结构选 mermaid / SVG / HTML 出图 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ❌ |
| `optimize-docs-readability` | 长文可读性优化。起草或大改报告、估算文档、交互式 HTML 数据报告等面向人的长文后，或要求优化已有文档、对外发布稿时，直接修复结构、表格、公式、图表、用词与排版并列出问题清单，中文文档交给 `tech-doc-style-chinese`；只要求审阅时只给问题和改写建议 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `optimize-prompt` | 提示词优化。基于 57 个提示词框架选择合适结构，先澄清目标、受众、上下文再改写 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ❌ |
| `publish-site` | 管理个人 Vantage 站点，把已准备好的内容转成双主题编辑风格 HTML 报告并发布 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `send-email` | 通过 SMTP 发送邮件，支持 Markdown 转 HTML、附件、多收件人与 CC/BCC | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `write-implementation-tickets` | 把仓库里的规格拆成 agent 能独立执行的实现 ticket，写明边界、验证方式和依赖 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `write-okr` | 把工作方向、技术规划或草稿整理成简洁、可验收的 OKR，区分交付承诺、探索验证和采用门槛 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |
| `write-technical-proposal` | 撰写、打磨和重组用于评审的技术方案，兼顾 PM、PD、评测和技术读者，需求较大时划分总览与专题并指导后续实施 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ❌ |
| `write-work-summary` | 撰写、改写或审阅季度与阶段工作总结，把零散记录整理成主题成果并与已有 OKR 对应，保留性能数据和文档链接 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | ✅ |

> `clarify-thought` 迁移自独立仓库 `Viva5649/clarify-skill`，原作者 riiiku（MIT，署名保留在 `skills/clarify-thought/LICENSE`）。
>
> `docs/design/` 下是 `audit-docs-landscape` 等 10 个 skill 的设计说明，解释设计思路和边界，运行时行为以各自的 SKILL.md 为准。

---

## 二、全局安装 skill（`~/.agents/skills/` 与 `~/.claude/skills/`）

对所有项目生效，Claude Code、Codex 和 Antigravity 看到的是同一份。除 `ego-browser` 外，都由 skillctl 安装，见「六」。

「`third_party/` 收录」列说明这个 skill 的**上游仓库**在本仓库里能不能直接翻到源码：

- ✅ 上游仓库已作为 submodule 收进 `third_party/`，`cd third_party/xxx` 就能看源码、查历史、跟版本
- ❌ 上游仓库还没收进来，只有装到本机的那一份，想看源码得去 GitHub，清单见「四」的「尚未聚合的上游仓库」
- 本仓库 该 skill 是自建的，正文在 `skills/` 下，没有外部上游

### 官方 / Anthropic

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `docx` | Word 文档（.docx/.dotx）创建、读取、编辑，含目录、页眉、修订与批注 | [anthropics/skills](https://github.com/anthropics/skills) | ✅ |
| `pdf` | PDF 读取、合并、拆分、加水印、填表单、加解密、OCR | [anthropics/skills](https://github.com/anthropics/skills) | ✅ |
| `pptx` | PPT（.pptx/.potx）创建、解析、编辑，含模板、版式、演讲者备注 | [anthropics/skills](https://github.com/anthropics/skills) | ✅ |
| `xlsx` | 电子表格（.xlsx/.csv/.tsv）创建、编辑、公式、图表、脏数据清洗 | [anthropics/skills](https://github.com/anthropics/skills) | ✅ |
| `frontend-design` | 前端视觉设计指导，审美方向、排版、避免模板化默认样式 | [anthropics/skills](https://github.com/anthropics/skills) | ✅ |
| `anthropic-skill-creator` | 创建、修改、优化 skill，跑 eval 测试与描述调优。上游名为 `skill-creator`，改名以区分 Codex 自带的同名 skill | [anthropics/skills](https://github.com/anthropics/skills) | ✅ |

### 工程 / 方法论

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `ego-browser` | ego lite 浏览器自动化，可复用用户已登录的网站与上下文，做网页操作、表单填写、截图、Web 应用测试 | [ego lite](https://lite.ego.app/)（随应用安装，非 GitHub） | ❌ |
| `qiaomu-goal-meta-skill` | 把模糊任务转成结构化 Codex `/goal` 指令，含验收标准与边界条件 | [joeseesun/qiaomu-goal-meta-skill](https://github.com/joeseesun/qiaomu-goal-meta-skill) | ❌ |
| `neat-freak` | 知识收尾。把项目文档、CLAUDE.md/AGENTS.md、agent 记忆和当前代码实际行为对齐 | [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills) | ✅ |
| `codebase-documenter` | 代码库文档撰写。README、架构说明、API 文档、上手指南 | [ailabs-393/ai-labs-claude-skills](https://github.com/ailabs-393/ai-labs-claude-skills) | ❌ |
| `spec-miner` | 逆向工程。从无文档的遗留代码库里反推规格、依赖图与业务逻辑 | [jeffallan/claude-skills](https://github.com/jeffallan/claude-skills) | ❌ |
| `reverse-engineer-anything` | 逆向工程。从成品或运行时证据分析原生、托管、Electron、固件、浏览器与 Linux 桌面应用目标，可反编译代码、比对版本或指导重建 | [morluto/rea](https://github.com/morluto/rea) | ❌ |
| `smell` | 架构坏味道与复杂度热点检测，输出反模式违规的 markdown 报告 | [smallnest/goal-workflow](https://github.com/smallnest/goal-workflow) | ❌ |
| `refactor` | 按 Martin Fowler 的重构目录改善代码，处理坏味道、提炼函数、简化条件，不改变行为 | [smallnest/goal-workflow](https://github.com/smallnest/goal-workflow) | ❌ |
| `ce-code-review` | 审查指定 diff 或 PR 的 bug、回归、测试与规范问题，也能把审查结论直接改到本地 | [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin) | ✅ |
| `ce-doc-review` | 用多个角色视角审阅需求、计划或规格文档 | [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin) | ✅ |
| `ce-simplify-code` | 实现完成、评审之前，简化刚改动的代码，提升清晰度、复用与效率，不改变行为 | [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin) | ✅ |
| `audit-docs-landscape` | 仓库级文档全景审计 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `write-implementation-tickets` | 把规格拆成可独立执行的实现 ticket | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `execute-tickets` | 按依赖顺序执行实现 ticket | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `dispatch-codex-worker` | 主控 agent 把编码任务派发给本地 Codex CLI 并独立验收 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `create-system-diagram` | 创建、更新和检查 HTML/SVG 架构图、流程图与数据流图，先选图类型再按内容启用多视角、性能与配置差异等规则 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |

### 信息获取 / 研究

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `hv-analysis` | 横纵分析法深度研究。纵轴追从诞生到当下的因果历程，横轴做竞品对比并交叉出洞察，必须联网取证，默认交付万字级 PDF 和 Markdown，也可按需输出 HTML | [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills) | ✅ |
| `aihot` | 查询 AIHOT 中文 AI 资讯、精选、热点与日报，走匿名只读 API | [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills) | ✅ |
| `notecraft` | NotebookLM 自动化。建笔记本、加源、生成播客/视频/幻灯片/闪卡 | [icebear0828/notebooklm-client](https://github.com/icebear0828/notebooklm-client) | ❌ |
| `youtube-downloader` | 基于 yt-dlp 下载 YouTube 及 1000+ 站点视频 | [crazynomad/skills](https://github.com/crazynomad/skills) | ❌ |
| `deep-research-with-verification` | 带独立事实核查的深度研究 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |

### 内容创作 / 设计

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `humanizer` | 改写 AI 腔文本，去除套话、虚高措辞、重复结构，保持原意不变 | [blader/humanizer](https://github.com/blader/humanizer) | ❌ |
| `tech-doc-style-chinese` | 中文技术写作规范。撰写、改写、校对技术文档、API 说明、界面文案与运维手册，克制、准确、可扫读 | [Fenng/Tech-Doc-Style-Chinese](https://github.com/Fenng/Tech-Doc-Style-Chinese) | ❌ |
| `guizang-ppt-skill` | 横向翻页网页 PPT（单 HTML），含 WebGL 背景与演讲者视图，两种风格 | [op7418/guizang-ppt-skill](https://github.com/op7418/guizang-ppt-skill) | ❌ |
| `huashu-design` | HTML 高保真原型、幻灯片、动画、可视化，新设计强制先出三稿供选 | [alchaincyf/huashu-design](https://github.com/alchaincyf/huashu-design) | ❌ |
| `huashu-art-motion` | 艺术与视频动画。拆解复刻动画，用代码生成 36 种艺术风格并让画活起来，含 9 种解说动画语法与口播整片参考代码 | [alchaincyf/huashu-art-motion](https://github.com/alchaincyf/huashu-art-motion) | ❌ |
| `baoyu-article-illustrator` | 文章配图。分析结构定位需要插图的位置，按类型 × 风格 × 配色三维生成 | [JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills) | ✅ |
| `baoyu-cover-image` | 文章封面图。类型、配色、渲染、文字、情绪五维组合，支持 2.35:1 / 16:9 / 1:1 | [JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills) | ✅ |
| `apple-design` | Apple 式界面设计与流体动效的 Web 实现，手势、弹簧动画、材质层次、排版与减弱动效 | [emilkowalski/skills](https://github.com/emilkowalski/skills) | ❌ |
| `emil-design-eng` | Emil Kowalski 的 UI 打磨理念，组件设计、动画取舍与让软件手感更好的细节 | [emilkowalski/skills](https://github.com/emilkowalski/skills) | ❌ |
| `show-me` | 把当前话题讲成图。按内容挑最小够用的形式，伪代码、diff 草图、mermaid 或单页 HTML | [humanlayer/skills](https://github.com/humanlayer/skills) | ❌ |
| `answer-me-with-html` | 把回答转成一页可视化 HTML 讲解，适合解释原理、对比、排障与步骤。模型写 Markdown 草稿，自带 CLI 生成页面 | [qingyuna/answer-me-with-html](https://github.com/qingyuna/answer-me-with-html) | ❌ |
| `publish-site` | Vantage 站点报告发布 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `optimize-docs-readability` | 长文可读性优化 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `write-work-summary` | 撰写、改写或审阅季度与阶段工作总结，把零散记录整理成主题成果并与已有 OKR 对应 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |

### 个人决策 / 思考

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `clarify-thought` | 命题分解与决策澄清 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `clarify-life-direction` | 人生方向澄清 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |

### Skill 管理自身

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `find-skills` | 发现与安装 skill，响应「有没有能做 X 的 skill」类提问 | [vercel-labs/skills](https://github.com/vercel-labs/skills) | ❌ |

### 其他

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `send-email` | SMTP 发信 | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |
| `write-okr` | 整理可验收的 OKR | [Viva5649/agent_skills](https://github.com/Viva5649/agent_skills) | 本仓库 |

### gstack（选择性安装）

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `gstack` | gstack skill 套件的路由入口 | [garrytan/gstack](https://github.com/garrytan/gstack) | ✅ |
| `gstack-office-hours` | YC Office Hours 两种模式，帮你想清楚一个东西值不值得做 | [garrytan/gstack](https://github.com/garrytan/gstack) | ✅ |
| `gstack-plan-ceo-review` | CEO / 创始人视角的方案评审，推动放大格局与重新审视范围 | [garrytan/gstack](https://github.com/garrytan/gstack) | ✅ |
| `gstack-plan-eng-review` | 工程经理视角的方案评审，在功能动工前锁定架构、数据流、图表、边界情况、测试覆盖与性能 | [garrytan/gstack](https://github.com/garrytan/gstack) | ✅ |

> 上游共 61 个 skill，这里只装了需要的几个，装法见「六」的 gstack 小节。

### mattpocock（选择性安装）

| Skill | 用途 | 源仓库 | `third_party/` 收录 |
|---|---|---|:---:|
| `mattpocock-ask-matt` | 路由入口，按你当前的情况推荐该用这套里的哪个 skill 或流程 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-code-review` | 审查从某个提交点起的改动，按仓库编码规范和原始需求两条线并行评审 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-codebase-design` | 深模块设计的共享词汇，用于设计模块接口、找加深机会、决定接缝位置 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-diagnosing-bugs` | 疑难 bug 与性能回退的诊断循环 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-domain-modeling` | 构建和打磨项目领域模型，维护术语表 `GLOSSARY.md` 与 ADR | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-grill-with-docs` | 连续追问打磨计划或设计，边问边产出 ADR 和术语表 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-improve-codebase-architecture` | 扫描代码库找加深机会，出可视化 HTML 报告，再就选中的一项追问 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-pr` | 撰写 PR 描述 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-prototype` | 做一次性原型回答设计问题，验证状态模型、逻辑或 UI 方向 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-research` | 对照高可信的一手来源调研问题，结论存成仓库里的 Markdown | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-retro` | 对一次编码会话做复盘 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-setup-matt-pocock-skills` | 首次使用前配置仓库的 issue 跟踪、分诊标签和领域文档布局，其他工程类 skill 依赖它 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-tdd` | 测试驱动开发，红绿重构，偏向集成测试 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-to-spec` | 把当前对话整理成规格并发布到项目 issue 跟踪器，不再追问 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-triage` | 按分诊角色的状态机推进 issue 和外部 PR，分类、核实，写成可交给 agent 的任务说明 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-wayfinder` | 规划超出单次会话容量的大块工作，在 issue 跟踪器上建决策工单地图并逐个解决 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-grill-me` | 连续追问，打磨计划或设计 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-grilling` | 对计划、决策或想法做高强度追问，压力测试你的思路 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-handoff` | 把当前对话压缩成交接文档，交给另一个 agent 接手 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-teach` | 在当前工作区里教你一个新技能或概念 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-to-questionnaire` | 把自己答不全的决策转成问卷，交给别人填写 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-wait-what` | 上一条回复没讲明白时，让 agent 停下来换个方式重讲 | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |
| `mattpocock-writing-for-agents` | 给 agent 写文档，用于创建或修改 skill、`AGENTS.md`、`CLAUDE.md` | [mattpocock/skills](https://github.com/mattpocock/skills) | ✅ |

> 上游 `skills/engineering` 有 20 个，`skills/productivity` 有 7 个。这里装了 engineering 的 16 个和 productivity 的全部 7 个，`misc`、`in-progress` 没装。统一加 `mattpocock-` 前缀，因为其中 `tdd`、`triage`、`teach`、`retro`、`research`、`code-review` 都是保留泛名。

---

## 三、项目级 skill（`personal_ai_infrastructure/.claude/skills/`）

仅在 personal_ai_infrastructure 仓库内生效。目前只保留自建 skill，外部来源的已全部下放到全局安装或移除。

这一层同时镜像在同仓库的 `.agents/skills/`，两份内容必须逐字节一致（该仓库的 FATAL-008）。镜像靠人工维护，改一份忘了改另一份不会有任何提示，所以 `run-maintenance` 每天会跑一次 `diff` 校验，发现漂移只报告不自动修复，同步方向由本人决定。

| Skill | 用途 |
|---|---|
| `analyze-article` | 文章深度分析。核心观点、论证审视、可复用框架提取、写作技巧与说服机制拆解 |
| `analyze-side-hustle` | 副业思路个性化分析。结合本体画像与已有结论，判断外部赚钱机会与自身的匹配度 |
| `prepare-lesson` | 异步学习备课。把剪藏网页或长文加工成适配水平的教学材料，归档供碎片时间阅读 |
| `research-purchase` | 购物决策调研。200 元以上不熟悉品类，B 站横评加图文源交叉验证，输出候选对比与推荐 |
| `transcribe-video` | 视频音频转文字。优先取现有字幕，回落 yt-dlp 抽音频加 mlx-whisper 转写 |
| `run-maintenance` | 仓库定时维护。每日简报、任务归档、每周内容数据、每月投资纪律检查、双份同步校验 |

全部为自建，源仓库均为 [Viva5649/personal_ai_infrastructure](https://github.com/Viva5649/personal_ai_infrastructure)，不在本仓库聚合范围内。

---

## 四、外部 skill 库（`third_party/`，git submodule）

| 目录 | 源仓库 | skill 数 | 说明 |
|---|---|---:|---|
| `mattpocock-skills` | [mattpocock/skills](https://github.com/mattpocock/skills) | 37 | TypeScript 工程实践，TDD、领域建模、代码评审、架构改进 |
| `superpowers` | [obra/superpowers](https://github.com/obra/superpowers) | 14 | 系统化调试、TDD、并行 agent 调度、worktree 工作流 |
| `gstack` | [garrytan/gstack](https://github.com/garrytan/gstack) | 61 | 全栈开发流水线，规划、评审、QA、iOS、部署、eval |
| `compound-engineering` | [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin) | 40 | `ce-*` 复利工程系列，从 brainstorm 到 ship 的完整闭环 |
| `khazix-skills` | [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills) | 6 | 卡兹克写作、横纵分析、AIHOT 资讯 |
| `baoyu-skills` | [JimLiu/baoyu-skills](https://github.com/JimLiu/baoyu-skills) | 22 | 宝玉系列，翻译、配图、信息图、多平台发布 |
| `anthropics-skills` | [anthropics/skills](https://github.com/anthropics/skills) | 20 | 官方 skill，Office 文档、前端设计、MCP builder |

### 尚未聚合的上游仓库

以下仓库已有 skill 装在本机，但还没收进 `third_party/`：

| 源仓库 | 涉及 skill |
|---|---|
| [ego lite](https://lite.ego.app/)（应用内置，无公开仓库） | `ego-browser` |
| [vercel-labs/skills](https://github.com/vercel-labs/skills) | `find-skills` |
| [icebear0828/notebooklm-client](https://github.com/icebear0828/notebooklm-client) | `notecraft` |
| [crazynomad/skills](https://github.com/crazynomad/skills) | `youtube-downloader` |
| [blader/humanizer](https://github.com/blader/humanizer) | `humanizer` |
| [op7418/guizang-ppt-skill](https://github.com/op7418/guizang-ppt-skill) | `guizang-ppt-skill` |
| [alchaincyf/huashu-design](https://github.com/alchaincyf/huashu-design) | `huashu-design` |
| [joeseesun/qiaomu-goal-meta-skill](https://github.com/joeseesun/qiaomu-goal-meta-skill) | `qiaomu-goal-meta-skill` |
| [ailabs-393/ai-labs-claude-skills](https://github.com/ailabs-393/ai-labs-claude-skills) | `codebase-documenter` |
| [jeffallan/claude-skills](https://github.com/jeffallan/claude-skills) | `spec-miner` |
| [smallnest/goal-workflow](https://github.com/smallnest/goal-workflow) | `smell`、`refactor` |
| [humanlayer/skills](https://github.com/humanlayer/skills) | `show-me` |
| [emilkowalski/skills](https://github.com/emilkowalski/skills) | `apple-design`、`emil-design-eng` |
| [Fenng/Tech-Doc-Style-Chinese](https://github.com/Fenng/Tech-Doc-Style-Chinese) | `tech-doc-style-chinese` |
| [alchaincyf/huashu-art-motion](https://github.com/alchaincyf/huashu-art-motion) | `huashu-art-motion` |
| [morluto/rea](https://github.com/morluto/rea) | `reverse-engineer-anything` |
| [qingyuna/answer-me-with-html](https://github.com/qingyuna/answer-me-with-html) | `answer-me-with-html` |

### 拉取与更新

```bash
git submodule update --init --recursive
```

```bash
git submodule update --remote --merge
```

> 其中 5 个仓库带 `package.json`（gstack、compound-engineering、baoyu-skills、mattpocock-skills 使用 bun 或 npm）。仅在需要运行这些仓库自身的脚本时才需安装依赖，日常读取 skill 不需要。

---

## 五、状态说明

| 项 | 状态 |
|---|---|
| `creator-signal-digest`、`explain-concept` | 有意只留在仓库内，不做全局安装 |
| `ego-browser` | 由 ego lite 应用安装，两个全局目录下都是指向 `~/.local/share/ego/ego-skills` 的软链接，实体在应用包内，随应用升级，不归 skillctl 管，也无法收进 `third_party/` |
| 全局与 `third_party/` 内容重复 | 预期行为，非问题。`third_party/` 的定位是集中管理与查阅上游仓库，全局 skill 由 skillctl 从上游仓库独立安装，两者各司其职 |

### README 同步校验

[`scripts/check-readme-sync.py`](scripts/check-readme-sync.py) 负责把 README 里可机械推导的部分对齐。

```bash
./scripts/check-readme-sync.py
```

校验六项：三层的 skill 名单、头部计数、`third_party/` 各仓库的 skill 数、全局 skill 的源仓库、自建层的「全局已装」列、全局层的「`third_party/` 收录」列与「尚未聚合的上游仓库」表。

全局层以 `skills.json` 里在装的条目为准，再加上脚本里登记的非托管 skill（`ego-browser`），不扫描本机目录，所以在哪台电脑上校验结果都一样。本机实际装的和清单是否一致，由 `skillctl check` 负责。项目级默认读 `~/Desktop/personal_ai_infrastructure`，可用 `PAI_ROOT` 覆盖，目录不存在时跳过并打印提示。

脚本只读，不校验也不生成用途描述和分类分组，发现漂移时逐条打印并以退出码 1 结束。

补写由 skillctl 调 opencode 完成，用 opencode 的默认模型。add、remove 和有改动的 merge 结束后，校验发现漂移就运行 `opencode run --agent sync-readme`，按 skill 的 `description` 写用途、挑选分组，改完重跑校验到通过为止。update 升级后，如果在用的 skill 上游改了 `description`，也会把新旧描述交给它，由它判断用途要不要改写；描述没变时不调用。提示词和权限在 [`.opencode/agents/sync-readme.md`](.opencode/agents/sync-readme.md)，只允许编辑 README 和运行校验脚本。skillctl 不提交，结束时提示你用 `git diff README.md` 审阅。要手动重跑，运行 `skillctl update-readme`。

自动执行只在主力机上打开：在 shell 配置里加一行 `export SKILLCTL_UPDATE_README=1`。副机不设，因为副机改了 README 推不出去，还会挡住之后的快进；没设这个变量或没装 opencode 的机器只打印漂移。

personal_ai_infrastructure 仓库的 `run-maintenance` 每天也会调一次校验，发现漂移时直接改 README，不提交。

---

## 六、用 skillctl 管理全局 skill

[`scripts/skillctl.py`](scripts/skillctl.py) 从 GitHub 拉取 skill，装到 `~/.agents/skills/<安装名>/`（Codex 读取），并在 `~/.claude/skills/<安装名>`（Claude Code 读取）和 `~/.gemini/config/skills/<安装名>`（Antigravity 读取，只在有 `~/.gemini` 的机器上建）建软链接。只依赖 git 和系统自带的 Python 3.9 以上版本。第一次运行时会自动创建 `~/.local/bin/skillctl`，之后直接用命令名。

装哪些 skill、叫什么名字、每个上游仓库用哪个提交，都记在仓库根目录的 `skills.json` 里。它只通过命令修改，不要手工编辑。

各命令的具体规则和设计取舍见 [`docs/design/skillctl-design.md`](docs/design/skillctl-design.md)。

| 位置 | 内容 |
|---|---|
| `skills.json` | 清单，随本仓库分发 |
| `~/.local/share/agent-skills/repos/<owner>/<repo>/` | 上游仓库的本机副本，浅 clone，只含清单记录的那个提交 |
| `~/.agents/skills/<安装名>/` | skill 实体，内含标记文件 `.skillctl.json` |
| `~/.claude/skills/<安装名>` | 指向上一行目录的软链接 |
| `~/.gemini/config/skills/<安装名>` | 同上，只在有 `~/.gemini` 的机器上建 |

本仓库 `third_party/` 下的子仓库只用来阅读上游源码，不参与安装。

### 设计原则

改 skillctl 时以这几条为准，后面各节的具体规则都是它们的展开。新加的行为和其中某条冲突时，先改原则，再改代码。

1. **清单是唯一事实来源。** 装什么、叫什么、每个上游仓库用哪个提交，只看 `skills.json`，它只通过命令修改。sync 让本机状态向清单靠拢，重复运行结果不变。
2. **只动自己装的东西。** 靠标记文件 `.skillctl.json`，或指向仓库副本的软链接，认出哪些是 skillctl 装的。未托管的 skill 不改、不删、不写进清单，只列出来。
3. **不覆盖你的改动。** 手改过的 skill 只报告，不覆盖也不删除；仓库副本有改动时不切换版本。
4. **名字先到先得，所有入口用同一套判断。** 已经装上的 skill 不会因为后来者改名。add 和 sync 新装前调用同一个检查，不过就两处都不装；结果不取决于在哪个目录运行，当前项目的 skill 目录只在 add 时额外检查。
5. **几个 Agent 看到同一份。** 实体放在 `~/.agents/skills`，`~/.claude/skills` 和 `~/.gemini/config/skills` 里是指向它的软链接，SKILL.md 的 `name:` 改写成安装名。
6. **版本可复现。** 清单为每个上游仓库记录一个提交，两台电脑装同一版本。只有 update 会升级已用的仓库；add 一个新仓库时取默认分支的最新提交。
7. **合并不丢改动。** skill 条目和仓库版本分开逐条合并，取 `updated_at` 较晚的一条，删除留下 `removed` 记录。只有主力机推送，副机靠拷文件把清单传回。
8. **失败只影响出问题的那一项。** 单个 skill 或仓库出错只报告它自己，其余照常完成；网络卡住时会超时退出，不会一直挂着。
9. **依赖最少。** 单个 Python 文件，只需要 git 和 Python 3.9 标准库。README 自动更新要用 opencode，只在主力机打开，没装时只提醒，其他功能不受影响。

### 常用命令

| 命令 | 作用 |
|---|---|
| `skillctl add owner/repo` | 列出仓库里的 skill，输入编号挑选安装 |
| `skillctl add owner/repo --skill a,b [--as 名字 \| --prefix 前缀] [--link]` | 非交互安装，按 name 或仓库内路径指定。对已装的 skill 带 `--as` 就是改名 |
| `skillctl remove 安装名` | 卸载，并在清单里标记为已删除 |
| `skillctl sync` | 拉取本仓库、合并清单，让本机安装与清单一致，最后列出未托管的 skill |
| `skillctl merge 文件 [--yes]` | 把另一台电脑的 `skills.json` 合并进来，先列出改动，确认后再执行 |
| `skillctl update [owner/repo]` | 拉取上游最新版本，列出有变化的文件，重装有变化的 skill，并把新版本记进清单 |
| `skillctl list` | 列出托管的 skill，以及两个全局目录里未托管的 skill；能查到来源的会给出纳入管理的 add 命令 |
| `skillctl check` | 只读检查：清单与安装是否一致、重名、手改、失效软链接、上游更新 |
| `skillctl update-readme` | 让 opencode 按 README 校验结果修改 README，不提交。主力机设置 `SKILLCTL_UPDATE_README=1` 后，add、remove 和有改动的 merge 结束时会自动执行这一步，update 升级后有 skill 的上游描述变了也会执行 |

`add`、`remove`、`update`、`merge` 执行前都会先做一次 `sync`。

### 版本

每个上游仓库用哪个提交，记在 `skills.json` 的 `repos` 里。sync 按记录的提交安装，所以两台电脑装的是同一个版本；只有 update 会改这条记录。

add 一个清单里还没有的仓库时，取默认分支的最新提交并记下来。同一仓库已经有 skill 在用时，沿用记录的提交，免得顺带升级已装的那些；想装最新的，先运行 `skillctl update owner/repo`。

本仓库（agent_skills）例外：它同时放着清单，每次提交清单都会产生新提交。所以 check 和 update 对它只看 skill 目录有没有变化：新增、删除、修改任何一个 skill（包括没安装的）都会推进记录的版本，这样之后 add 装到的是最新的；只改了清单、README 或文档的提交既不提示更新，也不改记录的版本。

### 命名规则

- 默认沿用上游的 name。安装时会拦截四种情况：和清单里的 skill 重名；和本机已有目录重名，`~/.agents/skills`、`~/.claude/skills`、`~/.gemini/config/skills`（有 `~/.gemini` 时）、`~/.codex/skills` 和当前项目的 skill 目录都算，清单之外的也算；命中保留名（常见泛名、Claude Code 和 Codex 自带的 skill 名）；不符合 Agent Skills 命名规范。
- 遇到重名时用 `--as` 起别名，或用 `--prefix` 加前缀，前缀优先用项目名。交互安装一次选了多个时，先问要不要统一加前缀，加完仍冲突的逐个提示输入别名，直接回车跳过这一个；非交互安装跳过冲突的那个，其余照装。
- 已经装上的 skill 不会因为后来者改名；安装名写进 SKILL.md 的 `name:`，所以两个工具里看到的名字一致。
- 手改过的 skill 不会被 sync、update、remove 覆盖或删除，只会被报告，`skillctl list` 里显示为 `modified`。skill 自己的 `.gitignore` 忽略的文件不算手改，比如它运行时生成的缓存和下载的二进制。
- sync 新装清单里的 skill 时做同样的检查：命名规范、保留名，以及 `~/.agents/skills`、`~/.claude/skills`、`~/.gemini/config/skills`（有 `~/.gemini` 时）、`~/.codex/skills` 里的同名目录。任何一项不过就两处都不装，只报告冲突，你自己的 skill 保持原样。当前项目的 skill 目录只在 add 时检查，sync 不看，免得装不装取决于在哪个目录运行。已经装上的 skill 不再重新检查，之后出现的同名目录由 `skillctl check` 报告。

### 在新电脑上安装

1. `git clone https://github.com/Viva5649/agent_skills.git`，放在哪里都可以。
2. 本机已有同名 skill 目录的，先移到备份目录。
3. `python3 <仓库路径>/scripts/skillctl.py sync`，按 `skills.json` 装齐。本机已有、清单里没有的 skill 不会被改动，也不会写进清单，sync 结束时会列出来，能查到来源的附带纳入管理的命令。
4. `skillctl check`。

### 两台电脑之间同步

- **主力机**：增删或 update 之后，提交并推送 `skills.json`。其他电脑下次运行任意 skillctl 命令时就会拿到，并切到同一版本。
- **不能推送的副机**：增删只改它本地的 `skills.json`，不要在副机的 clone 里提交，更新仓库用 `skillctl sync`。把副机的 `skills.json` 拷到主力机任意位置，运行 `skillctl merge <文件>`，再提交推送。副机下次 sync 后，`git diff skills.json` 变空，说明改动已经送达。

合并按条目比较时间，取较晚的记录，删除以标记的形式保留在清单里，所以两边各自的增删都不会丢。

### 示例：把副机的改动合并到主力机

假设在副机上装了 `vercel-labs/agent-skills` 里的 `web-design-guidelines`，又删掉了 `smell`。

**1. 副机：正常增删，不提交**

```bash
skillctl add vercel-labs/agent-skills --skill web-design-guidelines
```

```bash
skillctl remove smell
```

**2. 把副机的清单传到主力机**

副机仓库根目录的 `skills.json` 用隔空投送、网盘或 U 盘传到主力机任意位置，文件名不用改。不要直接覆盖主力机仓库里的 `skills.json`，那样主力机上副机没见过的改动会丢，也不会触发安装和卸载。

**3. 主力机：合并**

```bash
skillctl merge ~/Downloads/skills.json
```

skillctl 先列出这次会带来的改动，等你确认：

```text
The merge brings 3 change(s):
  remove smell (smallnest/goal-workflow:skills/smell)
  vercel-labs/agent-skills pinned at 64bee5b
  add web-design-guidelines (vercel-labs/agent-skills:skills/web-design-guidelines)
Merge, then install and uninstall to match? [y/N] y
Installed web-design-guidelines (vercel-labs/agent-skills:skills/web-design-guidelines)
Uninstalled smell
Note: README is out of sync with the manifest; update it on the main Mac (purpose and category are written by hand):
  [global] exists but missing from README: web-design-guidelines, source vercel-labs/agent-skills
  [global] in README but does not exist: smell
```

回答 `y` 之外的任何内容都会取消，清单和本机安装都不变。在脚本里运行时，加 `--yes` 跳过确认。传进来的文件原样保留，确认没问题后可以自己删掉。

**4. 主力机：补 README，提交推送**

```bash
git add skills.json README.md && git commit -m "sync skills from second Mac" && git push
```

**5. 副机：确认已送达**

```bash
skillctl sync
```

```bash
git diff -- skills.json
```

第二条命令没有输出，说明副机的改动已经全部进了主力机。

同一个文件 merge 两次，第二次会显示 `Nothing to merge`；拷来的文件比主力机旧也没关系，较新的记录不会被覆盖。

### gstack 安装

gstack 的 SKILL.md 把 `~/.claude/skills/gstack/bin/...`、`ETHOS.md` 等写成了绝对路径，所以它的路由入口用链接安装：`~/.agents/skills/gstack` 直接软链到 gstack 的仓库副本。选用的几个 skill 加 `gstack-` 前缀复制安装：

```bash
skillctl add garrytan/gstack --skill . --link
```

```bash
skillctl add garrytan/gstack --skill office-hours,plan-ceo-review,plan-eng-review --prefix gstack-
```

| 全局名 | 上游目录 |
|---|---|
| `gstack` | 仓库根目录（链接安装） |
| `gstack-office-hours` | `office-hours/` |
| `gstack-plan-ceo-review` | `plan-ceo-review/` |
| `gstack-plan-eng-review` | `plan-eng-review/` |

- 升级用 `skillctl update garrytan/gstack`，不用 gstack 自带的 `/gstack-upgrade`。
- 链接安装的入口直接指向仓库副本，没有标记文件。仓库副本里已跟踪的文件被改过时，sync 和 update 都不切换版本，只报告，要升级得先还原这些改动。
- `office-hours` 会用到 `browse/dist/browse` 二进制（需 `bun run build`），未编译时代码内有存在性判断和 fallback，只影响网页浏览部分。
- 不要在仓库副本里执行官方 `./setup`，它会一次装上全部 61 个 skill。

## 七、规则文件（`rules/`）

`rules/` 存放几台机器共用的 3 份规则文件，agent_skills 只作中转：用全局规则的机器把它们软链接到各 Agent 的全局目录，personal_ai_infrastructure 用 `scripts/sync-rules.py` 复制进项目。

| 文件 | 内容 | 用全局规则的机器 | personal_ai_infrastructure |
|---|---|---|---|
| `AGENTS.md` | 全局 `AGENTS.md` | `~/.agents/`、`~/.codex/`、`~/.gemini/config/`、`~/.qoder/` 下的 `AGENTS.md` | 根 `AGENTS.md` 里的共享块 |
| `coding-rules.md` | Coding Rules | 同上 4 个目录下的 `coding-rules.md` | `系统规则/强制规则/强制规则_编程指导思想.md`，多一行一级标题 |
| `GEMINI.md` | Antigravity 规则，含「派发给执行者」 | `~/.gemini/config/GEMINI.md` | 根 `GEMINI.md`；`.claude/rules/dispatch-workers.md` 由它的「派发给执行者」一节生成 |

两边的 `AGENTS.md` 都用 `<!-- shared:名称 -->` 和 `<!-- /shared -->` 标出要同步的段落，只同步块里的内容。整节共享时，标题放在块里，例如「沟通」「Ask Questions in Plain Text」；只共享一部分时，标题放在块外，例如「执行与完成标准」。块外的内容只属于一边，例如 `rules/AGENTS.md` 里另一台机器专属的 macOS 约束和 Coding Rules 链接，以及项目 `AGENTS.md` 里的项目规则。

### 用 sync-rules 同步

命令都以 `python3 <工作 clone>/scripts/sync-rules.py` 开头：

| 命令 | 用途 |
|---|---|
| `set-project <路径>` | 登记本机项目路径，记在 `~/.local/share/agent-skills/rules-project`。每台有项目的机器运行一次 |
| `to-project` | `rules/` → 项目，并重新生成 `dispatch-workers.md` |
| `to-repo` | 项目 → `rules/`，并重新生成 `dispatch-workers.md` |
| `check` | 只读比对，列出不一致的共享块和文件，附上差异 |
| `install` | 在用全局规则的机器上建 9 个软链接，指向工作 clone 的 `rules/` |
| `install --skip` | 记下本机不用全局规则 |

- `to-project` 和 `to-repo` 遇到有未提交改动的写入目标时，什么都不写；确认要覆盖时加 `--force`。
- `install` 遇到已有文件：内容相同就换成软链接，内容不同只报告。
- `skillctl sync` 结束时自动运行 `sync-rules.py after-sync`：登记过项目的机器比对两边，有不一致就提示；装过软链接的机器补上缺失的软链接；两样都没有、也没运行过 `install --skip` 的机器，打印 `install`、`set-project` 和 `install --skip` 的用法提示。

日常流程：

- 在项目里改了共享块、`GEMINI.md` 或编程指导思想：运行 `to-repo`，再在 agent_skills 提交推送。
- 在 `rules/` 里改了，或另一台机器推送后本机 `skillctl sync` 拉到了新内容：运行 `to-project`。
- 在另一台机器上改 `~/.agents/AGENTS.md` 等软链接，改的就是那台的工作 clone，在那里提交推送。

---

## License

本仓库代码采用 MIT License（见根目录 `LICENSE`）。

`skills/clarify-thought/` 为第三方 MIT 授权内容，版权归原作者所有，授权文本见该目录下的 `LICENSE`。

`third_party/` 下均为 git submodule，各自遵循其上游仓库的许可协议。
