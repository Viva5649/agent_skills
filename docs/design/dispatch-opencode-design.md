# dispatch-opencode 设计

本 Skill 让主控 agent 把写得清楚、能拆开、容易验收的小活派给本地 OpenCode（`opencode2`），再由主控 agent 自己验收。本文面向本仓库维护者，说明设计依据和边界；操作步骤见 [SKILL.md](../../skills/dispatch-opencode/SKILL.md)。

## 定位

- **适合的活**：资料批处理、信息提取、粗稿、任务单写清楚的小改动、互不相干的并行子任务。
- **不适合的活**：要自己定位问题、反复排查、做设计取舍或给审查结论的活，交给 `dispatch-codex-worker` 或由主控 agent 完成。
- **派发决策**：是否派发、派给谁由宿主规则决定，本 Skill 只管已决定派给 OpenCode 的任务。

和 `dispatch-codex-worker` 的主要差别：

| 项目 | dispatch-codex-worker | dispatch-opencode |
|---|---|---|
| 任务 | 中大型编码、排查、只读评审 | 小而明确的活，可并行 |
| 限制误操作 | Codex 沙盒档位、任务单禁令、改动检查 | 权限规则、任务单禁令、改动检查 |
| 额度用尽 | 主控 agent 接手 | 先换备用供应商续接原会话，都用尽才由主控 agent 接手 |
| 验收不合格 | 必须返工，主控 agent 不直接改 | 小问题主控 agent 直接改，大问题返工，最多 2 轮 |

## 启动脚本

`scripts/run_opencode.py` 只用 Python 标准库，支持 macOS 和 Linux。进程控制和 JSON 事件解析用 Python 写比 Bash 可靠，也不用另外维护 PowerShell 版本。

### 权限规则

规则放在 `resources/`，启动脚本经环境变量 `OPENCODE_CONFIG_CONTENT` 带入，只影响这一次运行，不改用户的 OpenCode 配置。

- **必须加 `--standalone`**：共用后台服务不读取本次运行的环境变量，规则会静默失效。
- **`deny.json`（默认）**：放开 shell，禁止改写 Git 的命令，禁止修改 `.scratch/` 之外的 `.md` 和 `.html`。
- **`deny-strict.json`（`--access strict`）**：没有 shell，不能访问项目外文件，只能写 `.scratch/`。用于只读调研和处理来路不明的内容。联网工具不受限制。
- **顺序有意义**：最后命中的规则生效，放行写在禁止后面。
- **优先级**：目标仓库自带的 OpenCode 配置放得再宽，也盖不过这里的规则。

规则按命令文本匹配，换个写法就能绕过，例如 `/usr/bin/git push` 或用重定向改 Markdown。它的作用是拦住顺手的误操作，漏网的由改动检查发现。

### 改动检查

使用和 `dispatch-codex-worker` 相同的 `worker_guard.py`，判定规则和边界见 [dispatch-codex-worker 设计](dispatch-codex-worker-design.md) 的「改动检查」一节。本 Skill 的接入方式：

- **运行时机**：参数检查通过后运行 `before`，OpenCode 结束、超时、额度用尽或启动脚本被终止后都运行 `after`。
- **退出码**：依次按超时 `5`、额度用尽 `3`、OpenCode 失败 `1`、检查有待处理项或检查失败 `4` 返回。`run.json` 里的 `guard_run` 和 `guard_exit` 始终记录检查结果。
- **严格模式**：范围为空，`.scratch/` 之外的任何改动都会报告，任务单不需要 `change-scope`。
- **worktree**：`change-scope` 里的路径在 worktree 内按同样的相对路径匹配。

### 供应商切换

OpenCode 不会自己换供应商，由启动脚本处理：

- **额度用尽**：报 `provider.quota` 时，用 `--session` 接上原会话，换备用供应商继续，模型和思考等级不变。
- **被当成限流的额度用尽**：`Allocated quota exceeded` 一类 429 可能被 OpenCode 当作限流反复重试，启动脚本从重试事件里识别出来，同样换供应商。
- **真正的限流和并发超限**：由 OpenCode 自己重试，受总时限约束。
- **其他错误**：直接报错，不换供应商，免得配置问题被掩盖。
- **用户指定模型**：不做切换。

### 进程与时限

OpenCode 在独立进程组里运行。到时限或启动脚本被终止时，整组进程一起结束，私有服务和 shell 子进程随之退出。

### 工作目录

- 始终在顶层仓库根目录运行。传入子仓库路径时自动上溯，`.scratch/` 不会落在子仓库里。
- `--worktree` 使用 OpenCode 自带的 worktree，从 `HEAD` 创建，处于分离头指针状态。产物在运行后复制回主检出的任务目录。
- `run.json` 记录会话、worktree 和权限模式，返工时沿用。

## 包内文件

| 文件 | 职责 |
|---|---|
| `SKILL.md` | 适用范围、派发、验收、返工 |
| `resources/deny.json`、`resources/deny-strict.json` | 权限规则 |
| `resources/code-task.md`、`resources/draft-task.md` | 任务单模板 |
| `scripts/run_opencode.py` | 启动脚本 |
| `scripts/worker_guard.py` | 改动检查，与 `dispatch-codex-worker` 里的副本逐字相同 |
| `scripts/self_check.py` | 在本机用真实 OpenCode 检查规则和两个供应商 |
| `tests/test_run_opencode.py` | 用模拟的 `opencode2` 测试启动脚本，不联网 |

## 必要验证

1. 改启动脚本后运行 `python3 -B skills/dispatch-opencode/tests/test_run_opencode.py`；改 `worker_guard.py` 后另外运行 `python3 -B scripts/test_worker_guard.py`。
2. 改权限规则、换模型或升级 OpenCode 后运行 `python3 skills/dispatch-opencode/scripts/self_check.py`。它会调用真实模型，消耗少量额度。
3. 扫描包内文件和本文，确认没有业务项目名称和个人主目录路径。
