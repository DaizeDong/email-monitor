# email-monitor

<!-- generated:languages -->
[English](README.md) | **简体中文**
<!-- /generated:languages -->

增量分拣 Gmail 新邮件：脱敏提醒，可选的主题标签，回复只存草稿等你过目。

<!-- generated:badges -->
[![Claude Code: Skill](https://img.shields.io/badge/Claude%20Code-Skill-D97757)](https://docs.claude.com/en/docs/claude-code/skills)
[![Version: v2.0.1](https://img.shields.io/badge/Version-v2.0.1-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Config Schema: v1](https://img.shields.io/badge/Config%20Schema-v1-informational)](CONFIG.md)
[![Built with: skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet)](https://github.com/DaizeDong/skill-smith)
<!-- /generated:badges -->

## 它做什么，不做什么

email-monitor 是一个 Claude Code skill，每五分钟对一个或多个 Gmail 邮箱跑一次心跳。每次心跳按 UID 只读地收取新邮件，判断重要程度，重要的邮件往 Discord 发一条脱敏后的一行摘要；打开相应开关后，它还会归档噪音邮件，并在证据够的时候给邮件加主题标签。装了 schedule-reminder 的话，要办的事会记进任务池，每天再出一份摘要。调用它的会话可以按你配置的签名和语言起草回复。

<p align="center">
  <a href="docs/diagrams/workflow-en.png"><img src="docs/diagrams/workflow-en.png" width="760" alt="邮件流程：读取并分类邮件，保存私有意图，执行已开启的动作，再确认或对账；回复由调用方起草，手动发送。"></a>
</p>

它不是邮件客户端，也不替你发信：回复一直是 Gmail 草稿，发不发由你自己点。它不做旧邮件的批量整理（需要的话直接用 `skills/email-monitor/scripts/gmail-imap-label.py`），也只看新邮件，旧邮件的已读、改标签和删除它都不跟踪。

默认的 agent 分类会把发件人、标题和最多 12,000 个正文字符交给已安装的 `llmcall` 路由策略，可能会走外部模型。只想在本地处理的话，设 `runtime.local_only=true`、`classifier.mode="heuristic"` 和 `topic_labeling.enabled=false`。

用「monitor my email」「triage my inbox」「draft a reply to this」「daily email summary」这类说法就能调起它。每一步怎么做，写在 [SKILL.md](skills/email-monitor/SKILL.md)。

## 安装

<!-- generated:install -->
```text
/plugin install github:DaizeDong/email-monitor
```
<!-- /generated:install -->

Python 需要 3.11 或更高。依赖要装进心跳实际使用的那个解释器：

```bash
python -m pip install -e "$(git config --get fleet.guards)"
python -m pip install -r requirements.txt
```

`llmcall` 的 Git 源需要有仓库访问授权；PyPI 上同名的 `llmcall` 是另一个项目。如果你的环境提供了核准过的 llmcall wheel，就用 `python -m pip install --no-index <wheel>` 安装它，Windows 上再加装 `tzdata`，不用 requirements 文件。

接着建一个私有（PRIVATE）伴生仓，用来放账号、规则、模板和运行状态，把 `EMAIL_MONITOR_CONFIG` 指向它，再用 `config_cli.py init` 初始化。每个配置项以及初始化和升级步骤见 [CONFIG.md](CONFIG.md)，伴生仓怎么保留、迁移和恢复见 [DATA.md](DATA.md)。试跑（dry tick）只规划动作、不实际执行，但仍会读邮件，并按你的路由策略做分类：

```bash
python skills/email-monitor/scripts/config_cli.py init --config-dir <companion>
python skills/email-monitor/scripts/em_tick.py --config-dir <companion> --dry
```

[automation/tasks.json](automation/tasks.json) 声明了心跳任务 `EmailMonitorTick` 和需要手动开启的 `EmailClassificationReview`，供读取这份清单的任务注册工具使用。

## 局限

- 只支持通过 IMAP 访问 Gmail。
- 分类质量、提醒送达和无人值守的定时运行都不打包票；注册任务之前，先在一个可控的邮箱上验证一遍。
- 回复正文来自调用它的会话，那边的模型路由要单独审。

## 文档

<!-- generated:docs -->
- [CONFIG.md](CONFIG.md)（英文）
- [DATA.md](DATA.md)（英文）
- [PHILOSOPHY.md](PHILOSOPHY.md)（英文）
- [ROADMAP.md](ROADMAP.md)（英文）
<!-- /generated:docs -->

## 致谢与引用

本仓库用 [skill-smith](https://github.com/DaizeDong/skill-smith)（MIT）构建，email-monitor 使用自己的 [LICENSE](LICENSE)。引用 email-monitor 请用 [CITATION.cff](CITATION.cff)（GitHub 上的 "Cite this repository"）。
