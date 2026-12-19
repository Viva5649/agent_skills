#!/usr/bin/env python3
"""Generate editable layout examples using the package's HTML palette."""
import argparse
from collections import namedtuple
from html import escape
import math
from pathlib import Path
import re


PACKAGE = Path(__file__).resolve().parents[1]
Node = namedtuple("Node", "name box module title body tinted module_title", defaults=(False, False))


def port(box, side):
    x, y, w, h = box
    return {"top": (x + w / 2, y), "bottom": (x + w / 2, y + h),
            "left": (x, y + h / 2), "right": (x + w, y + h / 2)}[side]


def label_anchor(points, lines=1, side="right"):
    """A candidate on the longest segment; the rendered label still needs review."""
    a, b = max(zip(points, points[1:]), key=lambda pair: math.dist(*pair))
    x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    if a[1] == b[1]:
        return x, y - 14 - (lines - 1) * 20, "middle"
    return x + (16 if side == "right" else -16), y - (lines - 1) * 10, "start" if side == "right" else "end"


def text(x, y, value, cls="note", attrs=""):
    return f'<text class="{cls}" x="{x:g}" y="{y:g}" {attrs}>{escape(value)}</text>'


def card(node):
    x, y, w, h = node.box
    body = node.body
    cls = "card card-tinted" if node.tinted else "card"
    return (f'<g id="{node.name}" class="{node.module}"><rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}"/>'
            + text(x + 18 if body else x + w / 2, y + 32 if body else y + h / 2 + 5,
                   node.title, "node-title module-name" if node.module_title else "node-title",
                   '' if body else 'text-anchor="middle"')
            + "".join(text(x + 18, y + 58 + i * 22, line, "body-text") for i, line in enumerate(body)) + '</g>')


def frame(box, title, module="group-neutral", style="frame"):
    x, y, w, h = box
    if module == "group-neutral":
        style = "annotation"
        title_style = "section-title"
    elif style == "perspective-frame":
        title_style = "perspective-title"
    elif style == "annotation":
        title_style = "annotation-title"
    else:
        title_style = "frame-title"
    return (f'<g class="{module}"><rect class="{style}" x="{x}" y="{y}" width="{w}" height="{h}"/>'
            + text(x + 20, y + 32, title, title_style) + '</g>')


def edge(name, start, end, kind="flow", label=(), via=(), label_side="right"):
    route = [start, *via, end]
    if any(a == b or (a[0] != b[0] and a[1] != b[1]) for a, b in zip(route, route[1:])):
        raise ValueError(f"{name}: 连线须为非零正交线段")
    path = "M" + " L".join(f"{x:g},{y:g}" for x, y in route)
    result = f'<path id="{name}" class="edge k-{kind}" d="{path}" marker-end="url(#sample-arrow-{kind})"/>'
    if label:
        x, y, anchor = label_anchor(route, len(label), label_side)
        for i, line in enumerate(label):
            cls = f"edge-label k-{kind}" + (" edge-operation" if len(label) > 1 and i == 0 else "")
            result += text(x, y + i * 20, line, cls, f'data-edge-label="{name}" text-anchor="{anchor}"')
    return result


def legend(kinds, modules=()):
    rows = [f'<div class="legend-row {module}"><span class="legend-symbol"><span class="legend-swatch"></span></span>'
            f'<span>{escape(label)}</span></div>' for module, label in modules]
    for kind, label in kinds:
        line = 'M0,9 H52' if kind == "association" else 'M0,9 H44'
        arrow = '' if kind == "association" else '<path class="legend-arrow" d="M44,5 L52,9 L44,13 Z"/>'
        rows.append(f'<div class="legend-row k-{kind}"><svg class="legend-symbol" width="52" height="18" viewBox="0 0 52 18" aria-hidden="true">'
                    f'<path class="legend-line" d="{line}"/>{arrow}</svg><span>{escape(label)}</span></div>')
    return '<div class="legend" role="group" aria-label="图例">\n' + '\n'.join(rows) + '\n</div>'


def layered():
    nodes, backgrounds, links = [], [], []
    rows = [
        ("module-entry", "公开能力", [("query", "查询入口", ["接收调用方查询"]), ("submit", "任务入口", ["接收调用方提交的任务"])]),
        ("module-orchestration", "编排与协调", [("query-runtime", "查询编排", ["组织查询步骤"]), ("task-runtime", "任务编排", ["组织任务步骤"])]),
        ("module-services", "公共基础设施", [("config", "通用配置", ["提供查询参数"]), ("storage", "结果存储", ["保存任务结果"])])]
    for row, (module, title, items) in enumerate(rows):
        y = 24 + row * 230
        backgrounds.append(frame((40, y, 1320, 152), title, module))
        for col, (name, title, body) in enumerate(items):
            nodes.append(Node(name, (60 + col * 660, y + 52, 620, 80), module, title, body))
    boxes = {n[0]: n[1] for n in nodes}
    for name, src, dst, kind, label in [
        ("query-call", "query", "query-runtime", "flow", ("R1 · 提交查询", "调用查询编排接口")),
        ("task-call", "submit", "task-runtime", "flow", ("R2 · 提交任务", "调用任务编排接口")),
        ("read-config", "query-runtime", "config", "plain", ("读取通用配置",)),
        ("write-result", "task-runtime", "storage", "plain", ("写入任务结果",))]:
        links.append(edge(name, port(boxes[src], "bottom"), port(boxes[dst], "top"), kind, label))
    return ("连续分层（通用示例）", 660, backgrounds, nodes, links,
            legend([("flow", "能力调用"), ("plain", "组件依赖")],
                   [("module-entry", "公开能力"), ("module-orchestration", "编排与协调"), ("module-services", "公共基础设施")]),
            "R1、R2 是关系索引，不表示执行顺序；配置与存储只接收图中明确画出的依赖，不同列不暗示共享实例。")


def parallel():
    nodes, backgrounds, links = [], [], []
    rows = [("分析工作流", [("source", "group-neutral", "输入材料", ["提供待分析内容"]),
                         ("analysis", "module-analysis", "分析编排", ["组织分析与归纳"]),
                         ("draft", "module-analysis", "分析产物", ["保存分析结果"])]),
            ("核查工作流", [("candidate", "group-neutral", "候选材料", ["提供待核查内容"]),
                         ("review", "module-review", "独立核查", ["检查事实与约束"]),
                         ("report", "module-review", "核查产物", ["保存核查结论"])])]
    for row, (title, items) in enumerate(rows):
        y = 24 + row * 250
        backgrounds.append(frame((40, y, 1320, 190), title + "（示例）"))
        lane = []
        for col, (name, module, title, body) in enumerate(items):
            node = Node(name, (70 + col * 470, y + 60, 320, 100), module, title, body,
                        tinted=True, module_title=name in {"analysis", "review"})
            nodes.append(node)
            lane.append(node)
        for i, (src, dst) in enumerate(zip(lane, lane[1:])):
            links.append(edge(f"workflow-{row}-{i}", port(src[1], "right"), port(dst[1], "left"),
                              label=("传入材料" if i == 0 else "交付结果",)))
    return ("并列工作流（通用示例）", 488, backgrounds, nodes, links,
            legend([("flow", "工作流内的交接")],
                   [("module-analysis", "分析模块及产物"), ("module-review", "核查模块及产物")]),
            "两条工作流分别展示参与者与产物归属，上下排列不表示先后执行。")


def loop():
    nodes = [Node(name, (60 + i * 340, 94, 260, 108), module, title, body, tinted=True)
             for i, (name, module, title, body) in enumerate([
                 ("request", "module-entry", "接收导出任务", ["入口组件确认资料范围", "批次 i 从 1 开始"]),
                 ("execute", "module-execution", "处理第 i 批资料", ["报告服务生成本批结果", "累计到同一份报告"]),
                 ("gate", "module-execution", "判断是否还有资料", ["报告服务检查剩余批次", "最后一批完成后退出"]),
                 ("deliver", "module-execution", "交付完整报告", ["报告服务保存结果文件", "向调用方返回下载地址"])])]
    links = [edge(f"forward-{i}", port(src[1], "right"), port(dst[1], "left"), label=(label,))
             for i, (src, dst, label) in enumerate(zip(nodes, nodes[1:], ["开始处理", "本批完成", "全部完成"]))]
    start, end = port(nodes[2][1], "bottom"), port(nodes[1][1], "bottom")
    links.append(edge("next-batch", start, end, "alt", ("还有资料：批次 i +1", "继续处理下一批，保留累计报告"),
                      via=((start[0], 314), (end[0], 314))))
    return ("带回路的局部流程（通用示例）", 368,
            [frame((40, 24, 1320, 320), "一次导出任务：接收请求至交付完整报告")], nodes, links,
            legend([("flow", "执行顺序与全部完成分支"), ("alt", "仍有资料时推进到下一批")],
                   [("module-entry", "入口组件"), ("module-execution", "报告服务及产物")]),
            "输入为有限资料集，按批处理并累计到同一份报告，最后一批完成后退出。")


def multi_view():
    columns = [
        ("perspective-business", "业务视角 · 完整任务", [
            ("business-submit", "B1 · 提交导出任务", ["调用方确定资料范围", "对应工程 E1"]),
            ("business-report", "B2 · 生成报告", ["报告服务汇总全部资料", "对应工程 E2"]),
            ("business-result", "B3 · 取得下载地址", ["调用方使用已交付文件", "对应工程 E3"])]),
        ("perspective-engineering", "工程视角 · 完整处理", [
            ("engineering-validate", "E1 · 校验请求", ["入口组件确认参数与资料范围", "对应业务 B1"]),
            ("engineering-batches", "E2 · 处理全部批次", ["报告服务依次处理 3 批资料", "每批执行算法 A1、A2、A3"]),
            ("engineering-deliver", "E3 · 写入并交付文件", ["报告服务写入结果并返回地址", "对应业务 B3"])]),
        ("perspective-algorithm", "算法视角 · E2 的每批处理", [
            ("algorithm-filter", "A1 · 筛选有效记录", ["报告服务过滤本批无效记录", "输入：当前批次"]),
            ("algorithm-calculate", "A2 · 计算统计项", ["报告服务计算各分组统计值", "输入：本批有效记录"]),
            ("algorithm-merge", "A3 · 合并本批结果", ["报告服务更新累计报告", "本批结束；还有批次时推进到下一批"])])]
    backgrounds, nodes, links = [], [], []
    for col, (color, title, items) in enumerate(columns):
        x = 36 + col * 420
        backgrounds.append(frame((x, 24, 380, 566), title, color, "perspective-frame"))
        lane = []
        for row, (name, title, lines) in enumerate(items):
            node = Node(name, (x + 20, 114 + row * 170, 340, 110), color, title, lines)
            nodes.append(node)
            lane.append(node)
        for i, (src, dst) in enumerate(zip(lane, lane[1:])):
            links.append(edge(f"view-{col}-step-{i}", port(src[1], "bottom"), port(dst[1], "top"), "plain"))
    backgrounds.extend([
        text(56, 92, "范围：一次请求至取得下载地址", "body-text"),
        text(476, 92, "范围：E1 → E2 → E3", "body-text"),
        text(896, 92, "对应关系：E2 展开为 A1、A2、A3", "body-text"),
        frame((36, 628, 1328, 262), "同一次请求的耗时组成（模拟数据）"),
        text(56, 692, "范围：请求接收到地址交付；固定 3 批资料；总计 120 ms。", "body-text")])
    boxes = {node.name: node.box for node in nodes}
    start, end = port(boxes["algorithm-merge"], "right"), port(boxes["algorithm-filter"], "right")
    loop_x = start[0] + 40
    links.append(edge("algorithm-next-batch", start, end, "alt", label=("还有批次", "处理下一批"),
                      via=((loop_x, start[1]), (loop_x, end[1])), label_side="right"))
    for x, width, label in [(56, 322, "E1 · 30 ms · 25%"), (378, 644, "E2 · 累计 60 ms · 50%"), (1022, 322, "E3 · 30 ms · 25%")]:
        backgrounds.append(f'<g class="group-neutral"><rect class="chip" x="{x}" y="712" width="{width}" height="42"/>'
                           + text(x + width / 2, 738, label, "body-text", 'text-anchor="middle"') + '</g>')
    backgrounds.extend([
        text(56, 790, "三段顺序执行且无重叠：30 + 60 + 30 = 120 ms；占比均以本次请求 120 ms 为分母。", "body-text"),
        text(56, 822, "E2 包含 3 批处理，平均 20 ms / 批；其中计算 45 ms、复制 15 ms，已包含在 E2 的 60 ms 内。", "body-text"),
        text(56, 860, "来源：为演示统计关系构造的模拟数据；不提供各算法操作的独立计时。")])
    return ("多视角流程与性能口径（通用示例）", 914, backgrounds, nodes, links,
            legend([("plain", "当前视角内的执行顺序"), ("alt", "下一批继续同一算法，最后一批结束后退出 E2")],
                   [("perspective-business", "业务视角"), ("perspective-engineering", "工程视角"), ("perspective-algorithm", "算法视角，展开 E2")]),
            "B、E、A 为各视角内的操作标识，E2 对应三个算法操作，横向位置不表示一一对应或调用；耗时数据均为模拟值。")


def continuous_dataflow():
    backgrounds = [frame(box, title) for box, title in [
        ((40, 24, 260, 730), "输入文件 · 持久化存储"),
        ((364, 24, 672, 730), "报告服务 · 进程内存"),
        ((1100, 24, 260, 730), "输出文件 · 持久化存储")]]
    nodes = [
        Node("input-file", (60, 122, 220, 110), "group-neutral", "资料文件", ["有限资料集，按批读取", "存储位置：文件"]),
        Node("input-buffer", (384, 122, 632, 110), "module-report", "输入 buffer", ["报告服务持有当前批次", "处理后由下一批记录替换"]),
        Node("accumulator-first", (384, 344, 280, 130), "module-report", "累计统计 buffer", ["首批结束：写入第一批统计结果", "后续批次继续使用同一分配"]),
        Node("statistics-view", (764, 344, 252, 130), "module-report", "只读视图 · 按需使用", ["引用同一累计统计 buffer", "视图不新增数据副本", "位于报告服务进程内"]),
        Node("accumulator-later", (384, 594, 632, 130), "module-report", "累计统计 buffer · 后续批次", ["与上方是同一对象", "报告服务读取旧值并写回新值", "最后一批结束后用于输出"]),
        Node("output-file", (1120, 594, 220, 130), "group-neutral", "报告文件", ["汇总全部批次统计结果", "由报告服务写入磁盘", "存储位置：文件"])]
    box = {n[0]: n[1] for n in nodes}
    first_top = port(box["accumulator-first"], "top")
    first_bottom = port(box["accumulator-first"], "bottom")
    links = [
        edge("read-batch", port(box["input-file"], "right"), port(box["input-buffer"], "left"), "plain", ("读取本批",)),
        edge("write-first", (first_top[0], port(box["input-buffer"], "bottom")[1]), first_top, "plain", ("汇总并写入首批结果",)),
        edge("retain-state", first_bottom, (first_bottom[0], box["accumulator-later"][1]), "alt", ("还有批次时保留同一分配", "后续批次读取并更新")),
        edge("view-alias", port(box["statistics-view"], "left"), port(box["accumulator-first"], "right"), "cfg", ("共享引用",)),
        edge("write-file", port(box["accumulator-later"], "right"), port(box["output-file"], "left"), "plain", ("复制写入",))]
    backgrounds.extend([
        text(60, 92, "读取来源固定，批次依次推进", "body-text"),
        text(384, 92, "按首批、后续批次向下展开；同一分配的视图位于同一存储区域", "body-text"),
        text(1120, 92, "全部批次完成后写入", "body-text"),
        text(40, 786, "范围：一次报告生成（至少 2 批资料）的读写；图中重复的累计统计 buffer 表示同一对象在不同阶段的状态。", "body-text")])
    return ("连续数据流与跨阶段状态（通用示例）", 815, backgrounds, nodes, links,
            legend([("plain", "按标签读取、计算写入或复制写入"), ("alt", "后续批次继续使用同一分配"), ("cfg", "视图引用已有分配")],
                   [("module-report", "报告服务持有的内存对象"), ("group-neutral", "文件与中性存储分区")]),
            "只读视图的引用箭头指向实际分配，复制箭头指向数据去向；本例不含性能数据。")


def scenario():
    application_box, service_box = (40, 24, 520, 292), (840, 24, 520, 292)
    performance_box = (40, 378, 1320, 294)
    backgrounds = [frame(application_box, "资料应用", "module-application"),
                   frame(service_box, "索引服务", "module-index"),
                   frame(performance_box, "索引服务性能基线与目标", "module-index", "annotation"),
                   frame((40, 696, 640, 196), "索引服务本期工作", "module-index", "annotation"),
                   frame((720, 696, 640, 196), "索引服务质量验收", "module-index", "annotation")]
    for x, module, duties in [
        (60, "module-application", [("查询资料", "提交查询条件，展示匹配内容"), ("更新资料", "提交资料变更，记录更新结果")]),
        (860, "module-index", [("查询处理", "检索匹配条目，返回排序结果"), ("索引更新", "应用资料变更，返回更新状态")])]:
        for i, (title, body) in enumerate(duties):
            y = 78 + i * 116
            backgrounds.append(f'<g class="{module}"><rect class="duty" x="{x}" y="{y}" width="480" height="100"/>'
                               + text(x + 18, y + 32, title, "duty-title")
                               + text(x + 18, y + 58, body, "duty-body") + '</g>')
    links = []
    for key, y, request, result in [("query", 106, "查询：查询条件", "查询：匹配内容"),
                                     ("update", 222, "更新：资料变更", "更新：更新状态")]:
        links.extend([edge(f"{key}-request", (540, y), (860, y), "plain", (request,)),
                      edge(f"{key}-return", (860, y + 54), (540, y + 54), "plain", (result,))])
    x, y = port(service_box, "bottom")
    _, end_y = port(performance_box, "top")
    links.append(f'<path id="performance-owner" class="edge k-association" d="M{x:g},{y:g} V{end_y:g}"/>'
                 + text(x + 16, (y + end_y) / 2, "性能数据归属", "edge-label k-association", 'data-edge-label="performance-owner"'))
    backgrounds.extend([
        text(60, 444, "固定查询集，单请求；每档测量 5 次，取中位数"),
        '<g class="module-index"><rect class="card" x="60" y="468" width="600" height="156"/>'
        + text(78, 500, "不同资料规模的查询耗时", "node-title")
        + "".join(text(78, y, scale, "body-text") + text(642, y + 4, value, "metric-value", 'text-anchor="end"')
                  for y, scale, value in [(526, "100 条资料", "18 ms"), (562, "500 条资料", "36 ms"), (598, "2000 条资料", "90 ms")]) + '</g>',
        '<g class="module-index"><rect class="card" x="680" y="468" width="300" height="156"/>'
        + text(698, 500, "已测内存范围", "node-title") + text(698, 538, "12 至 28 MiB", "metric-value")
        + text(698, 574, "空闲时：12 MiB", "body-text") + text(698, 596, "查询时：28 MiB", "body-text") + '</g>',
        '<g class="module-index"><rect class="card" x="1000" y="468" width="340" height="156"/>'
        + text(1018, 500, "查询耗时：模拟基线 → 目标", "node-title")
        + '<text class="metric-value" x="1018" y="538">36 → <tspan class="metric-target">≤ 30 ms</tspan></text>'
        + text(1018, 574, "500 条资料；测量口径同左") + '</g>',
        text(60, 650, "数据来源：通用示例中的模拟测量；实际使用时替换数值、来源与口径。"),
        text(60, 762, "现状：每次查询重新解析配置", "body-text"),
        text(60, 798, "本期：复用已解析的查询配置", "node-title"),
        text(60, 824, "预期结果：减少重复解析", "body-text"),
        text(740, 762, "测试人员使用同一资料集与查询集，覆盖三档规模。", "body-text"),
        text(740, 784, "在相同配置与统计口径下，记录优化前后的耗时与结果。", "body-text"),
        text(740, 818, "通过条件：", "node-title"),
        text(740, 844, "查询结果与基线一致，且", "body-text"),
        '<text class="body-text" x="740" y="866">500 条资料的查询耗时中位数达到目标 <tspan class="metric-target">≤ 30 ms</tspan></text>'])
    key = legend([("plain", "请求与结果交接"), ("association", "性能数据归属")],
                 [("module-application", "资料应用"), ("module-index", "索引服务及性能、工作和验收说明")])
    return ("场景能力与验收（通用示例）", 916, backgrounds, [], links, key,
            "查询与更新的返回线均接回原调用方；性能、本期工作与验收条件均为模拟数据，使用时按实际任务替换。")


def nested():
    body = ['<g id="retrieval-system" class="module-retrieval">',
            '<rect class="frame" x="24" y="24" width="1352" height="388"/>',
            text(50, 56, "资料检索系统", "outer-title"),
            text(50, 90, "组织资料查询、索引更新与结果交付", "body-text")]
    modules = [("information-application", 50, 324, "资料应用", "提交查询与资料变更，呈现结果", [
                   ("request-responsibility", 72, 198, 280, 76, "组织请求", ["提交查询或资料变更"]),
                   ("presentation-responsibility", 72, 288, 280, 76, "呈现结果", ["展示查询结果与更新状态"])]),
               ("index-service", 500, 850, "索引服务", "维护索引，检索并排序候选结果", [
                   ("query-responsibility", 522, 198, 252, 166, "查询处理", ["解析查询条件", "检索匹配条目", "生成候选结果"]),
                   ("update-responsibility", 799, 198, 252, 166, "索引更新", ["接收资料变更", "构建索引条目", "维护索引版本"]),
                   ("ranking-responsibility", 1076, 198, 252, 166, "结果排序", ["计算候选得分", "组织返回顺序", "输出排序结果"])])]
    for name, x, width, title, responsibility, duties in modules:
        body.extend([f'<g id="{name}"><rect class="frame frame-inherited" x="{x}" y="118" width="{width}" height="268"/>',
                     text(x + 22, 150, title, "module-title"),
                     text(x + 22, 178, responsibility, "body-text")])
        for duty, dx, y, w, h, label, lines in duties:
            body.extend([f'<g id="{duty}"><rect class="duty" x="{dx}" y="{y}" width="{w}" height="{h}"/>',
                         f'<path class="duty-accent" d="M{dx+18},{y+12} h28"/>',
                         text(dx + 18, y + 32, label, "duty-title")])
            for i, line in enumerate(lines):
                body.append(text(dx + 18, y + 58 + i * 22, line, "duty-body"))
            body.append('</g>')
        body.append('</g>')
    body.append('</g>')
    links = [edge("submit-request", (374, 236), (500, 236), "plain", ("提交查询 / 更新",)),
             edge("return-result", (500, 326), (374, 326), "plain", ("返回结果 / 状态",))]
    key = legend([("plain", "模块间的请求与结果交接")],
                 [("module-retrieval", "资料检索系统及两个子模块；实线框表达模块边界"),
                  ("module-retrieval legend-duty", "所属模块的职责分区，同组职责统一填色")])
    return ("模块嵌套与职责分区（通用示例）", 436, body, [], links, key,
            "资料检索系统包含资料应用与索引服务两个子模块；查询处理、索引更新和结果排序均由索引服务承担。")


def palette():
    samples = []
    for i, (color, name) in enumerate((("yellow", "黄色"), ("pink", "粉色"), ("blue", "蓝色"),
                                       ("purple", "紫色"), ("green", "绿色"), ("teal", "青色"),
                                       ("grey", "中性灰"))):
        x, y = 40 + (i % 2) * 680, 24 + (i // 2) * 220
        module_text = "--module-text:var(--yellow-text);" if color == "yellow" else ""
        samples.extend([f'<g id="palette-{color}" style="--module-color:var(--{color});{module_text}'
                        f'--module-bg:var(--{color}-bg);--module-chip:var(--{color}-chip)">',
                        f'<rect class="frame" x="{x}" y="{y}" width="640" height="190"/>',
                        text(x + 20, y + 32, "示例模块", "frame-title"),
                        text(x + 620, y + 32, name, "note", 'text-anchor="end"')])
        for dx, style, title in ((20, "card", "内部组件"), (328, "duty", "职责分区")):
            samples.extend([f'<rect class="{style}" x="{x+dx}" y="{y+58}" width="292" height="112"/>',
                            text(x + dx + 18, y + 90, title, "node-title"),
                            text(x + dx + 18, y + 116, "处理请求，返回结果", "body-text"),
                            text(x + dx + 18, y + 138, "补充说明：同组统一样式")])
        samples.append('</g>')
    key = legend([], [("module-retrieval", "浅底与主色边框：模块身份，内部组件使用统一卡片背景"),
                      ("module-retrieval legend-duty", "同色系较明显浅底：模块内部职责，同组使用统一填色")])
    return ("固定色板与填色层次（校准示例）", 898, samples, [], [], key,
            "各色使用相同面积、文字和层次，仅用于比较视觉强度，不分配实际模块。"
            "按实际显示尺寸检查浅底、内部组件与职责分区，并分别复看浅色、深色和灰度效果。")


LAYOUTS = {"layered": layered, "parallel": parallel, "loop": loop, "scenario": scenario, "nested": nested,
           "multi-view": multi_view, "continuous-dataflow": continuous_dataflow, "palette": palette}


def render(layout):
    template = (PACKAGE / "assets/architecture-template.html").read_text(encoding="utf-8")
    title, height, backgrounds, nodes, links, key, caption = LAYOUTS[layout]()
    defs = re.search(r"<defs>.*?</defs>", template, re.S).group()
    content = "\n".join([*backgrounds, *links, *(card(node) for node in nodes)])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" class="architecture" viewBox="0 0 1400 {height}" role="img" aria-labelledby="sample-title" aria-describedby="sample-description">'
           f'<title id="sample-title">{escape(title)}</title><desc id="sample-description">{escape(caption)}</desc>\n{defs}\n{content}\n</svg>')
    output = re.sub(r"<svg\b.*?</svg>", lambda _: svg, template, count=1, flags=re.S)
    output = re.sub(r"<title>.*?</title>", lambda _: f"<title>{escape(title)}</title>", output, count=1)
    output = re.sub(r"<h1>.*?</h1>", lambda _: f"<h1>{escape(title)}</h1>", output, count=1)
    scope = {"layered": "架构图 · 三层模块的职责与依赖；按模块配色。",
             "parallel": "架构图 · 两条工作流的参与者与产物归属；上下排列不表示执行顺序。",
             "loop": "流程图 · 一次导出任务；展示批次推进与退出，启用资源与存储规则。",
             "scenario": "架构图 · 资料查询与更新的组件协作；启用性能指标、配置与实现差异规则。",
             "nested": "架构图 · 资料检索系统的模块包含与职责分区；按模块配色。",
             "multi-view": "流程图 · 一次报告导出；启用多视角对应、性能指标、资源与存储规则，颜色表示视角。",
             "continuous-dataflow": "数据流图 · 至少 2 批资料的报告生成；启用资源与存储规则，按对象所属模块配色。",
             "palette": "色板校准 · 相同面积、内容与结构；不表达真实组件关系。"}[layout]
    output = re.sub(r'<p class="diagram-scope">.*?</p>', lambda _: f'<p class="diagram-scope">{escape(scope)}所有示例内容均为虚构。</p>', output, count=1)
    output = re.sub(r'<div class="legend".*?(?=\s*</main>)', lambda _: key, output, count=1, flags=re.S)
    return re.sub(r"<figcaption>.*?</figcaption>", lambda _: f"<figcaption>来源：内置通用示例，不描述真实项目。{escape(caption)}</figcaption>", output, count=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, required=True)
    parser.add_argument("--layout", choices=[*LAYOUTS, "all"], default="all")
    args = parser.parse_args()
    names = list(LAYOUTS) if args.layout == "all" else [args.layout]
    outputs = [(args.outdir / f"{name}.html", render(name)) for name in names]
    if any(path.exists() for path, _ in outputs):
        parser.error("目标示例已存在；请使用空目录，避免覆盖用户修改")
    args.outdir.mkdir(parents=True, exist_ok=True)
    for path, content in outputs:
        path.write_text(content, encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
