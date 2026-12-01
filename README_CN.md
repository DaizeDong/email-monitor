# email-monitor

增量处理新邮件，记录处理状态，生成待审阅草稿。

[![Claude Code Skill](https://img.shields.io/badge/Claude%20Code-Skill-orange?style=flat)](https://docs.anthropic.com/en/docs/claude-code)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Languages](https://img.shields.io/badge/Languages-EN%20%2F%20CN-blue?style=flat)](README.md)
[![Roadmap](https://img.shields.io/badge/Roadmap-v0.2.0-purple?style=flat)](ROADMAP.md)
[![Built with skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet?style=flat)](https://github.com/DaizeDong/skill-smith)

[English](README.md) | [中文版](README_CN.md)

---

## ⭐ 设计哲学

email-monitor 使用 Gmail IMAP 工具链和 Discord relay，编排新邮件监控、分类、归档和回复草稿。
可选的 schedule-reminder 提供事务记录和每日摘要。复用这些服务可以避免重复建设存储、调度和通知系统；
每项已启用功能需要对应的服务可用。**回复只生成草稿，由你审阅后手动发送。**默认的 agent 分类会把
邮件内容（包括正文）放入提示词，交给已安装的 `llmcall` 按当前策略路由；它可能调用外部提供方。
Discord 提醒使用脱敏后的简短摘要。

若要求模型处理只能在本地进行，在私有配置中设置 `runtime.local_only=true`、
`classifier.mode="heuristic"` 和 `topic_labeling.enabled=false`。运行时会拒绝无法确认本地执行的
agent 分类与主题模型。邮箱访问和你配置的通知仍会连接各自的服务。

重要性分类、主题标签和归档分别作决定，避免添加标签时隐藏邮件。
本地启发式模式避免外部模型处理，同时放弃模型分类能力。

📜 **[完整设计理念 -> PHILOSOPHY.md](PHILOSOPHY.md)**

---

<a id="它是什么不是什么"></a>
## 功能范围

收件箱循环按 UID 水位线只读收取新邮件，使用选定的 agent 或启发式规则分类，
为重要邮件发送提醒，并按配置归档噪音邮件。调用会话可以按配置中的签名和语言起草回复。
批量收件箱清理直接使用 `skills/email-monitor/scripts/gmail-imap-label.py`。

## 邮件处理流程

配置和存储预检通过后，心跳任务规划已配置的邮件操作。一封邮件可以进入多个分支：默认对
URGENT/ACTION 发提醒，安装了 schedule-reminder 时为 URGENT/ACTION/FYI 记录事务，
主题标签则单独检查证据。虚线表示按需起草回复，由调用会话执行。
未安装 schedule-reminder 时仍会继续监控，只跳过事务池记录。

<p align="center">
  <a href="docs/diagrams/workflow-cn.png"><img src="docs/diagrams/workflow-cn.png" width="760" alt="邮件流程：读取分类、保存私有动作、执行已启用操作，再确认或核实；调用会话起草，由用户手动发送。"></a>
</p>

可编辑的 [DOT 源文件](docs/diagrams/workflow-cn.dot)和[渲染脚本](docs/diagrams/render.py)。

读取记录与动作完成状态分别保存。结果不明的动作先等待核实；只有证据表明动作未执行，
才能用同一个键重试。回执要求和当前限制见
[投递与恢复](skills/email-monitor/reference/delivery-state.md)，审阅步骤见
[起草回复](skills/email-monitor/reference/drafting.md)。心跳任务不会创建或发送回复。
可选的每日摘要使用独立流程。

## 安装

```
/plugin install github:DaizeDong/email-monitor
```

或手动克隆:

```bash
git clone https://github.com/DaizeDong/email-monitor.git ~/.claude/plugins/email-monitor
```

使用 Python 3.11 或更新版本，在心跳任务所选的解释器中安装依赖：

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install -r requirements.txt
```

llmcall 的 Git 来源需要通过主机已有的凭据或 SSH 配置获得访问权限。匿名访问可能返回
“Repository not found”。PyPI 上的 `llmcall` 属于另一个项目，不能用它替代这里的依赖。

如果主机提供了已批准的 llmcall wheel，可以改用下面的安装方式，不再运行上面的 requirements
命令。请把示例路径换成主机实际提供的文件：

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install --no-index "/path/to/llmcall-0.2.0-py3-none-any.whl"
python -m pip install "tzdata; sys_platform == 'win32'"
python -c "from llmcall import Result, active_chain, call; print('llmcall API imports successfully')"
```

即使已经装好 wheel，requirements 命令仍会访问其中声明的 Git 来源。配置 doctor 会检查所选解释器。
路由、凭据、超时和回退仍由已安装的主机包负责，安装 Email Monitor 不会替你配置这些内容。

还需一个私有 Git 伴生仓 `email-monitor-config`，存放账户、规则、模板、
纳入版本管理的运行 DATA 和凭据库引用，凭据单独保存。运行时不检查仓库可见性，由提交期闸门守住数据边界。
详见[摘要与部署说明](skills/email-monitor/reference/summary-and-deploy.md)。

## 快速开始

先确认上面的模型路由方式，并配置好私有伴生仓。dry tick 只规划操作，不执行通知、归档等写入，
但仍会读取邮件并按所选策略分类。先用可控的测试邮箱验证，再注册无人值守任务。

```bash
python skills/email-monitor/scripts/em_tick.py --config <路径>/registry.json --dry
```

计划任务随 skill 一起提供：[automation/tasks.json](automation/tasks.json) 声明每 5 分钟的 `EmailMonitorTick`
心跳和默认关闭的 `EmailClassificationReview`。读这份清单的任务注册工具负责安装（作者机器上是
background-task-core 的 `install-skill`）；本机的开关、换时间、控制台分类写在伴生仓的
`automation/tasks.local.json`。清单里的路径只用 `${SKILL_ROOT}` 和 `${COMPANION_ROOT}`
（即 `%EMAIL_MONITOR_CONFIG%`），安装前先设好这个变量。

## 配置

`email-monitor` 是**带 config 的 skill**, 它从一个**独立、私有**的伴随 config 仓
(`email-monitor-config`)读取每用户/每机状态(账户拓扑、分类规则、草稿模板、口令的凭据库引用)。
完整规范见 **[CONFIG.md](CONFIG.md)**。

- **挂载(发现顺序):** 经 fleet-guards 解析器依次查已存在的 `$EMAIL_MONITOR_DATA_DIR` →
  `$EMAIL_MONITOR_CONFIG` → 同级 `email-monitor-config`（主目录下没有默认位置），
  命中后读 `<dir>/registry.json`。
  DATA_DIR 末尾为 `data` 时取父目录；不存在的候选会被跳过。
  显式 `--config <registry.json>` 优先。找不到配置时，程序输出结构化错误并以非零状态退出，不发提醒。
- **首次配置:**先创建或克隆私有 Git 伴生仓，并让 `EMAIL_MONITOR_CONFIG` 指向它，
  再运行初始化。运行 DATA 留在这个私有仓内，纳入版本管理。写入路径解析到伴生仓，
  落在公开源码树或 Git 元数据里的路径会被拒绝；运行时不检查仓库可见性，由提交期闸门守住数据边界。
  ```bash
  export EMAIL_MONITOR_CONFIG=<private-companion>    # 或给 init 传 --out <dir>
  python scripts/init_config.py    # 在选定的私有仓生成配置骨架
  # 编辑 registry.json(cred_path 写 cv://<record>/app_password)、填 _personal_layer.json
  python scripts/verify_config.py   # doctor:逐项 PASS/FAIL,明确报缺什么
  ```
- **切换配置：**用 `EMAIL_MONITOR_CONFIG` 选择另一个 PRIVATE 伴生仓，例如
  `~/configs/work` 或 `~/configs/personal`，再运行对应的配置 doctor。
  `cred_path` 是凭据库引用；仍需检查选定的解释器、凭据和辅助脚本路径。
- **密钥:** Mode B, `secrets/*` 已 gitignore,永不入库;真实 app 口令放在两个仓之外的凭据库里,
  registry 只存伴生仓解析脚本能打开的 `cred_path` 引用(`cv://<record>/app_password`)。

## 主题打标(默认关闭,只加标签)

email-monitor 还可以给新邮件附加主题标签 -- 判断邮件"是关于什么的",而不只是重要程度。这是一个
独立的、默认关闭的能力:`registry.json` 里的 `topic_labeling.enabled`(默认 `false`),规范见
**[CONFIG.md](CONFIG.md)**。每条标签判定都必须从发件人或主题里逐字引用一段证据;证据核对不通过的
候选标签会被丢弃而不是硬猜,证据不充分的邮件干脆不打标签。标签只会被加到邮件上;写入路径永远不会
把邮件移出收件箱 -- 加标签和隐藏邮件是两个不同的决定。标签体系本身(有哪些标签、哪些发件人对应哪个
标签)属于 DATA 而非代码,只存在于私有配套 config 里,绝不进这个公开仓库。

## 如何触发

"监控我的邮箱"、"分诊收件箱"、"帮我起草回复"、"有什么重要邮件"、"每日邮件摘要"。注册心跳后无人值守运行。

## 示例输出

提醒使用脱敏摘要，草稿的签名和语言由私有配置决定，
发送前仍需你审阅。

## 局限

本 skill 不保证真实邮件分类质量、
通知送达效果或无人值守任务已经可用。

默认的重要性分类通过 llmcall 执行；启发式结果里的 `needs_l2` 不会触发额外的心跳模型调用。
回复文案由调用会话起草，须单独确认该会话的模型路由。仅支持 Gmail IMAP，
状态变更监控（已读、改标签、删除）仍在 roadmap v0.4 中。

## 致谢与引用

本仓库用 [skill-smith](https://github.com/DaizeDong/skill-smith) v0.2.0 构建。脚手架和规范检查来自 skill-smith（MIT）；email-monitor 使用自己的 [LICENSE](LICENSE)。引用 email-monitor 请用 [CITATION.cff](CITATION.cff)（GitHub 上的 "Cite this repository"）。

## 语言

中文 (`README_CN.md`) · English (`README.md`, 权威版)

## Roadmap · 贡献 · 许可

见 [ROADMAP.md](ROADMAP.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [LICENSE](LICENSE)(MIT)。
