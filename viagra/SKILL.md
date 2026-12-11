---
name: viagra
description: Maintain project-local agent memory when the user asks to initialize, retrieve, record or organize it (项目记忆、决策记录、整理 .agents), invokes viagra (伟哥), or a development task produces a verified durable decision or reusable workflow worth preserving. Run relevant completion checks in projects that already have a memory-maintenance entry. A missing AGENTS.md/.agents directory, a repeated question or a routine Git commit alone is not a trigger.
---

# viagra — 伟哥 · 项目记忆园丁

通过可检索的项目指南、决策记录和已验证工作流，减少后续会话重新理解项目的成本。

## 范围与共同约束

- 显式要求初始化时建立基础系统。开发中发现值得保留的知识时只补必要记录、维护指南和入口；仅缺少目录时不初始化。审查或修改本 Skill 时只处理技能及配套资源。
- 先读取适用的项目指令，保留已有有效规则、语言和结构。根 `AGENTS.md` 不强制标题、英文大纲或字数；篇幅是软预算，有效规则与清晰导航优先。
- 新增决策与经验需有证据、跨任务有价值且不能从代码或配置低成本直接获得；基础指南可保留必要导航和操作上下文。重复出现是候选信号，晋升条件见项目维护指南。
- 每项知识有一个权威来源。入口和工作流可保留执行所必需的简短上下文，并链接该来源；可变配置以代码或配置为准，取舍理由以决策记录为准。
- 不记录密钥、令牌或个人敏感数据；不自行提交、推送或改写 Git 历史。是否跟踪记忆文件沿用仓库约定。
- 本 Skill 没有 hook 或后台监听器。提交后检查依赖宿主加载与代理已知事件；在已有维护入口的项目中按相关改动检查，全部未命中则静默继续。
- `.agents/` 的发现能力因宿主而异。生成文件必须提供可访问的相对链接，不能依赖未来会话仍安装了本 Skill。

## 任务开始：先检索再修改

读取根及目标目录的项目指南；已有记忆时，根据任务模块、路径和关键词检索索引与记录，只读相关内容。已被替代或归档的记录仅提供历史背景，沿替代链接找到当前决定。具体方法见 [检索流程](references/retrieval.md)。

## 选择当前操作

只读取当前操作需要的参考文件；表中多项命中时共享检索结果，不重复扫描或写入。

| 场景 | 操作与参考 |
|---|---|
| 用户明确要求初始化；已有知识需要最小补齐 | 按 [初始化与增量接入](references/bootstrap.md) 创建必要入口 |
| 形成持久决策；用户要求记录；已有维护入口的任务完成或提交后检查 | 按 [决策维护](references/decisions.md) 查重、记录或建立替代关系 |
| 重复问题可能成为常设规则；工作流已有成功复用证据 | 按 [规则与工作流晋升](references/workflows.md) 验证门槛后沉淀 |
| 用户要求整理；发现过期内容、断链或入口阅读成本过高 | 按 [整理与兼容迁移](references/cleanup.md) 修复并保留历史 |
| 修改本 Skill；用户要求验证系统效果 | 按 [验证方法](references/validation.md) 做结构检查与真实场景评估 |

## 项目产物

| 位置 | 保存内容 |
|---|---|
| 根或目录级 `AGENTS.md` | 适用的贡献规则、必要操作上下文与记忆入口 |
| `.agents/notes/README.md` | 自包含维护指南、当前记录索引与工作流入口 |
| `.agents/notes/adr-NNNN-topic.md` | 稳定 ID 的决策；状态放元数据，状态变化不移动文件 |
| `.agents/skills/name/SKILL.md` | 可执行的项目工作流、必要参数、适用条件与依据链接 |

[可移植维护指南](assets/memory-guide.md)是生成项目指南的规范来源。初始化或晋升时读取它；已有项目日常维护先读项目自己的指南。

## 完成检查

确认写入有真实依据，重复检查无内容变化，相关索引和链接有效，当前规则指向仍生效的决定。修正描述、代码链接可以原位更新；实质改变取舍时新增记录并保留旧理由。只报告实际变更与验证结果；工具不可用时说明未验证的部分。
