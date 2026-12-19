---
name: create-system-diagram
description: 根据代码、设计文档或已有图，创建、更新和检查 HTML/SVG 架构图、流程图与数据流图。先选择图类型，再按内容启用多视角、性能、资源、配置差异及交互规则；默认交付静态 HTML，不用于完整时序图、状态机或交互式图编辑器。
---

# Create System Diagram

创建、更新或检查系统图，默认交付内嵌 CSS 与 SVG、可独立打开和编辑的静态 HTML。用户指定的风格、路径、范围和已确认决定优先。每张主视图采用「通用规则 + 图类型规则 + 专项规则」，同一 HTML 可包含不同图类型。

## 工作流

1. **读材料，定位对象。** 核对请求、来源、已有图稿、已确认决定和项目约定。按[对象、修改范围与澄清](references/workflow.md#对象修改范围与澄清)确定范围，核对[事实来源与状态](references/workflow.md#事实来源与状态)。已有图按[更新与局部修改](references/workflow.md#更新与局部修改)处理。
2. **确定读者问题，选择图类型与专项。** 每张主视图回答一个核心问题。按下表选择[图类型](references/diagram-types.md#图类型规则)，只读[已触发的专项](references/specialized-rules.md#专项规则)。混合视图标明节点和关系的类型。
3. **确定模块配色与关系类型。** 非多视角图默认按模块配色，先确定模块归属和映射。单图模块色最多 4 种，中性灰另计。纯红与纯橙作为警示色，不用于模块配色。见[模块配色](references/visual-grammar.md#模块配色)和[图形与关系](references/visual-grammar.md#图形与关系)。
4. **复制模板，选择骨架。** 新建图复用 [HTML 模板](assets/architecture-template.html)的 CSS、字体和 marker，按布局选择[示例骨架](references/tools-and-examples.md#选择可编辑的骨架)，用本次任务的事实替换示例内容。
5. **先排区域与通道，再放节点、连线和标签。** 参照[视觉规格速查](references/visual-grammar.md#视觉规格速查)和[布局选择](references/visual-grammar.md#布局选择)设置画布与节点。用正交线连接真实端点，按[连线与标签](references/visual-grammar.md#连线与标签)绑定标签。
6. **运行结构检查。** 对显式坐标图执行 `python3 scripts/check_diagram.py <图文件.html>`，脚本路径相对于本 Skill。先修复 `error`，再核对 `warning` 与 `coverage.skipped`。见[运行只读检查](references/tools-and-examples.md#运行只读检查)。
7. **浏览器复看并走读主线。** 检查实际文字、明暗主题、宽窄屏、对齐、灰度和已有控件的键盘焦点。按图类型走读一个阅读任务，采用[验证、走读与交付](references/workflow.md#验证走读与交付)和[渲染自检](references/visual-grammar.md#渲染自检)。
8. **交付并报告。** 提供单文件 HTML 链接，分项报告图意走读、结构检查、视觉复看和交互实测。浏览器不可用时写明「未完成浏览器视觉验证」。见[验证、走读与交付](references/workflow.md#验证走读与交付)。

## 图类型

| 图类型 | 适用问题 | 节点与主要关系 |
| --- | --- | --- |
| [架构图](references/diagram-types.md#架构图) | 模块如何组成、分工与协作 | 架构单元；包含、依赖、调用、实现与协作 |
| [流程图](references/diagram-types.md#流程图) | 输入或事件如何推进到结果 | 操作、判断与结果；顺序、条件与循环 |
| [数据流图](references/diagram-types.md#数据流图) | 数据在哪里产生、传递、保留与使用 | 数据、存储与必要处理；读写、传递、复制与映射 |

纯指标或方案比较可用表格。

## 专项触发条件

| 专项 | 触发条件 |
| --- | --- |
| [多视角对应](references/specialized-rules.md#多视角对应) | 同一对象或链路需要多个视角共同解释 |
| [性能指标](references/specialized-rules.md#性能指标) | 出现耗时、吞吐、内存、占比、基线、比较或目标 |
| [资源与存储](references/specialized-rules.md#资源与存储) | 涉及持有、生命周期、线程、读写或搬运 |
| [配置与实现差异](references/specialized-rules.md#配置与实现差异) | 比较或切换后端、平台、场景、版本或运行配置 |
| [交互与分享](references/specialized-rules.md#交互与分享) | 已有或用户要求展开、切换、跳转、动画或独立分享 |

## 硬约束

- 节点、关系和数据须有依据。禁止为通过检查删线、歪曲关系或改阈值。
- 默认静态 HTML 不加在线资源或主题切换控件。完整时序图、状态机和交互式图编辑器超出适用范围。
- 只报告实际执行的验证。绘图任务不授权额外实验。
- 本 Skill 不执行安装、发布或 Git 历史操作。
