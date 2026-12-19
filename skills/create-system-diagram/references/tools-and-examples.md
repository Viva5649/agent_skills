# 工具与布局示例

新建布局、编写生成脚本或运行几何检查时读取。工具只用 Python 3 标准库，无需安装依赖或启动浏览器。

## 选择可编辑的骨架

按[图类型规则](diagram-types.md)和[专项触发条件](../SKILL.md#专项触发条件)选择。示例页面注明图类型和已启用的专项。复制时替换虚构标题、节点、关系、条件、数值及图注。批次推进、固定批次数与模拟计时只服务于对应示例。

| 示例 | 复用内容 | 示例配色 |
| --- | --- | --- |
| [连续分层](../assets/examples/layered.html) | 共同边界、层内卡片、直接通道、索引及两行标签 | 入口黄色，编排紫色，公共基础设施中性灰 |
| [并列工作流](../assets/examples/parallel.html) | 工作流分组、同类基线、短交接线，产物按归属配色 | 分析紫色，核查绿色，输入材料中性灰 |
| [局部回路](../assets/examples/loop.html) | 功能操作、执行者、批次推进、累计状态与退出，回路保留直线接入段 | 入口黄色，报告服务蓝色 |
| [模块嵌套与职责分区](../assets/examples/nested.html) | 模块包含、子模块边界和职责划分。调用连接真实模块 | 资料检索系统及子模块用蓝色 |
| [场景能力与验收](../assets/examples/scenario.html) | 查询与更新的请求和返回接在职责分区边，成对接回原调用方。性能归属用无箭头关联 | 资料应用黄色，索引服务蓝色，目标数值和比较符号局部纯橙加粗 |
| [多视角流程与性能口径](../assets/examples/multi-view.html) | 独立主线、一对多对应、时间累计与范围 | 业务黄色，工程紫色，算法蓝色。颜色表示视角 |
| [连续数据流与跨阶段状态](../assets/examples/continuous-dataflow.html) | 固定存储列、同一对象的阶段状态、读写、视图别名和最终输出 | `module-report` 蓝色，中性框灰色 |
| [固定色板与填色层次](../assets/examples/palette.html) | 等面积、同文字的 7 色校准样例，供比较视觉强度 | 黄（`yellow`）、粉（`pink`）、蓝（`blue`）、紫（`purple`）、绿（`green`）、青（`teal`）、中性灰（`grey`） |

多视角示例的工程 E2 展开为 A1、A2、A3，跨视角对应靠标识与文字，执行箭头仅连接视角内操作。同次请求的三个不重叠阶段合计 120 ms，其中 E2 的 60 ms 包含 3 批处理及内部计算、复制，未提供独立算法计时。

连续数据流示例固定输入文件、进程内存和输出文件的位置。累计统计 buffer 在各阶段保持同一身份，只读视图引用实际分配，复制箭头指向数据去向。场景示例的性能、本期工作和验收区使用索引服务的蓝色，现值、目标、测量来源和验收条件均为模拟内容。

[HTML 模板](../assets/architecture-template.html)是色值唯一来源。[render_examples.py](../scripts/render_examples.py)从模板读取 CSS、页面结构和 marker。在 Skill 目录重新生成：

```bash
python3 scripts/render_examples.py --outdir ./architecture-examples
```

可用 `--layout` 选择 `layered`、`parallel`、`loop`、`scenario`、`nested`、`multi-view`、`continuous-dataflow` 或 `palette`。脚本拒绝覆盖已有文件。维护者在新目录生成并比较，只替换确认需要更新的包内示例。生成的 HTML 可独立打开。

## 复用坐标计算

`Node(...)` 记录 ID、矩形位置与尺寸、模块样式类、文字及 `tinted`、`module_title` 两个样式选项。`port(box, side)` 从矩形求边界端点。`edge(...)` 用端点和中间点生成路径。`label_anchor(...)` 从最长线段生成候选。移动节点后重算端点与标签。绘图代理仍按图意确定分组、列宽、主路径和回路顺序，并按[连线与标签](visual-grammar.md#连线与标签)调整候选位置。

`card(node)` 根据节点选项渲染。`tinted=True` 时使用模块浅底，`module_title=True` 用于表达模块身份的标题，`body` 为空时标题居中。`frame(..., style="frame frame-inherited")` 绘制继承配色的分组。`frame(..., style="annotation")` 配合模块样式类使用 `annotation-title`，中性分区使用 `section-title`。`legend(...)` 生成 HTML 图例。按[视觉规格速查](visual-grammar.md#视觉规格速查)使用 `1.25` 的卡片描边、重点卡片的 `card-emphasis` 描边 `2`、标题及正文首行的 `y+32` 与 `y+58` 基线，画布外边距从 `24` 起步。

## 运行只读检查

```bash
python3 scripts/check_diagram.py <图文件.html>
```

输入是含内嵌 SVG 的 UTF-8 HTML 或独立 SVG。检查器输出 JSON，发现 `error` 时退出码为 `1`，否则为 `0`。诊断含 `code`、`severity`、`path`、`message`、`fix`，必要时附交点或距离。`path` 按 SVG 序号与元素 ID 定位，无 ID 时使用元素位置。

| 检查 | 覆盖范围 |
| --- | --- |
| SVG 与引用 | XML 结构、viewBox、文件内重复 ID、marker 和可访问名称引用 |
| 卡片 | `rect.card`、`rect.mini` 的越界和覆盖，分组外框不计入卡片 |
| 连线 | 带 `edge` 类的绝对 `M/L/H/V` 路径、正交 `polyline` 和 `line` 的越界、穿卡片及内部交叉 |
| 通道 | 共线重叠报为警告。线段端点的接触由绘图代理复看 |
| 箭头末段 | 对带 `marker-end` 的折线检查末段长度。实际 marker 像素轮廓由绘图代理复看 |
| 标签锚点 | 按 `data-edge-label` 关联连线，检查锚点距离与空标签 |
| 文字碰撞 | 按字号以及中文和 ASCII 字符宽度估算文字框，检查连线标签之间及连线标签与其他显式坐标 `<text>` 之间的重叠或净空不足，报告 `text_overlap` 警告。真实字形边界仍需在浏览器复核 |

无绑定标签报告 `unbound_label`。局部修改可补充受影响的绑定，无需重写整张图。自绘 SVG 图例文字用 `data-legend="true"` 避免被当作主图标签。绑定示例：

```html
<path id="read-config" class="edge k-plain" d="M350,504 V640" />
<text class="edge-label k-plain" data-edge-label="read-config"
      x="366" y="570">读取通用配置</text>
```

`--min-entry` 默认 `18`，`--max-label-distance` 默认 `48`，均用 SVG 用户单位。阈值的调整须有实际字号和显示比例依据。

`ok: true` 表示支持范围内未检出错误。结合 `coverage` 核对 SVG、连线、已检查连线和标签数量及跳过项。曲线、相对路径和坐标变换会提示跳过。CSS 覆盖几何、嵌套 SVG、真实文字边界、字形回退、穿字、标签语义和背景避让按输出的 `manual_checks` 复看。处理顺序见[验证、走读与交付](workflow.md#验证走读与交付)。

## 维护时验证

```bash
python3 -B -m unittest discover -s tests -v
```

[测试](../tests/test_diagrams.py)覆盖回路交叉、共线、汇合、短折弯、穿卡片、标签偏移、估算文字碰撞、引用、未支持几何、坐标随节点变化、色板等面积、模板规格、示例结构和图例位置。共享样式或生成脚本改动时重新生成示例，按[验证、走读与交付](workflow.md#验证走读与交付)复看。

视觉与语义用例见[维护或最终复核用例](review-cases.md)。
