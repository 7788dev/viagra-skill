---
name: viagra
description: >-
  Retrieve or maintain project-local agent memory when asked to initialize, look up, record, review or organize it (项目记忆、决策记录、排障经验、整理 .agents), or when the user invokes viagra (伟哥). In projects with an explicit maintenance entry, check relevant development changes for durable decisions, verified lessons and reusable workflows. Missing files, repeat questions and routine commits alone do not trigger enrollment.
---

# viagra — 伟哥 · 项目记忆园丁

先确定这次任务允许对**项目记忆**做什么。编辑本 Skill 时只处理技能及配套资源，按[验证方法](references/validation.md)检查，不在技能仓库初始化记忆。

## 选择操作

先读适用的项目指令。用户限定只读、只检查或只改指定文件时，严格遵守范围。没有明确写入依据时默认 `read`。普通开发任务对代码的授权不等于允许接入记忆系统。

| 模式 | 何时使用 | 允许的记忆操作 |
|---|---|---|
| `read` | 查询、审查、自查是否需要补记、只调用技能名但意图不明 | [定向检索](references/retrieval.md)，报告冲突和断链，不写文件 |
| `record` | 明确要求记录某项知识 | 查重后仅写该记录和必要导航。未接入时按[最小接入](references/bootstrap.md)处理，不开启自动维护 |
| `maintain` | 适用项目指令明确要求维护，且本次开发改动相关 | 仅维护本次有依据的变化及关联链接。未接入时可提议接入，不创建入口、目录或记录 |
| `init` | 明确要求初始化或开启维护 | 按[初始化](references/bootstrap.md)增量接入，保留已有规则和项目扩展 |
| `cleanup` | 明确要求整理、修复或迁移 | 按[整理流程](references/cleanup.md)处理指定范围，保护未提交修改，迁移和删除需单独有依据 |

## 开发任务中的三个时点

1. **开始前**：从适用的 `AGENTS.md` 进入 `.agents/notes/README.md`，按模块、路径和关键词选读记录。只检索不加载维护全文。只有 `implemented` 是已落地决定，沿替代链核对现行依据。
2. **进行中**：留意真实取舍、已验证的排障方法和独立复用证据。先在本次上下文中收集，不把过程日志写进项目。
3. **结束时**：仅在有写权限且命中保留条件时，按项目自己的维护指南增量写入。无变化不重写、不刷新日期。尽量在相关提交前检查，已知提交后的补记留在工作区。没有 hook 或后台监听，不假定宿主会再次加载此 Skill。

## 选择知识载体

只读当前分支需要的参考。新知识须有证据、可跨任务复用，且不能从现有权威来源低成本获得。配置和实现以项目现状为准，历史取舍保留当时的理由。

- 为什么做此选择 → [决策 ADR](references/decisions.md)，稳定路径 `adr-NNNN-topic.md`。
- 什么症状、原因和解法已验证 → [经验 Lesson](references/lessons.md)，稳定路径 `lesson-NNNN-topic.md`。
- 必须常驻的约束或已独立成功复用的步骤 → [规则与工作流](references/workflows.md)，分别放适用的 `AGENTS.md` 或 `.agents/skills/name/SKILL.md`。

生成项目使用[轻量索引](assets/memory-index.md)和[可移植维护指南](assets/memory-guide.md)。已有项目优先沿用其规范，旧版合一指南无需强制拆分。

## 写入后

核对证据、重复项、相关索引、相对链接及现行规则目标。可用[只读检查器](scripts/check_memory.py)验证结构。仅报告实际变更和验证范围。禁止记录密钥、令牌和个人敏感数据，不自行提交、推送或改写历史，跟踪方式沿用仓库约定。
