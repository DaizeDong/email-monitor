# email-monitor

<!-- generated:badges -->
[![Claude Code: Skill](https://img.shields.io/badge/Claude%20Code-Skill-D97757)](https://docs.claude.com/en/docs/claude-code/skills)
[![Version: v2.0.0](https://img.shields.io/badge/Version-v2.0.0-blue)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Config Schema: v1](https://img.shields.io/badge/Config%20Schema-v1-informational)](CONFIG.md)
[![Built with: skill-smith](https://img.shields.io/badge/Built%20with-skill--smith-blueviolet)](https://github.com/DaizeDong/skill-smith)
<!-- /generated:badges -->

[English](README.md) | 中文

email-monitor 是一个 Claude Code skill，帮你盯着 Gmail 收件箱。它每五分钟跑一次心跳，按 UID 只读收取新邮件，判断重要程度，重要的发一条脱敏后的 Discord 提醒；你打开的话，它还会给邮件加主题标签、归档噪音邮件，装了 schedule-reminder 时再把要办的事记进任务池并出每日摘要。回复只会存成 Gmail 草稿，发不发由你自己点。

## 为什么这样设计

它不替你发信，不另建任务库和通知渠道，也不在公开仓里放任何真实邮件数据。默认的 agent 分类会把发件人、标题和正文交给已安装的 `llmcall`，可能走外部模型；只想在本地处理的话，在私有配置里打开 `runtime.local_only`，改用启发式分类并关掉主题标签。每条取舍的理由写在 [PHILOSOPHY.md](PHILOSOPHY.md)。

## 安装

用 `/plugin install github:DaizeDong/email-monitor` 安装，Python 需要 3.11 以上。依赖、私有配置仓的建法和第一次试跑，按英文 [README](README.md) 的安装一节做；每个配置项和初始化、升级步骤见 [CONFIG.md](CONFIG.md)，私有数据怎么初始化、保留和迁移见 [DATA.md](DATA.md)。

## 不做什么

它不是邮件客户端，不发信，不做批量整理旧邮件，也不跟踪旧邮件的已读、改标签和删除。计划中的工作见 [ROADMAP.md](ROADMAP.md)，版本变化见 [CHANGELOG.md](CHANGELOG.md)。

## 致谢与引用

本仓库用 [skill-smith](https://github.com/DaizeDong/skill-smith)（MIT）构建，email-monitor 使用自己的 [LICENSE](LICENSE)。引用 email-monitor 请用 [CITATION.cff](CITATION.cff)（GitHub 上的 "Cite this repository"）。
