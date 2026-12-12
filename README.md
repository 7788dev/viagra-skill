<p align="center">
  <img src="assets/lion.svg" width="144" height="144" alt="viagra 狮子图标" />
</p>

<h1 align="center">viagra</h1>

<p align="center">伟哥 · 为 AI 编码助手维护可持续的项目记忆。</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2563eb" alt="License: MIT" /></a>
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Format-Agent%20Skills-7c3eae" alt="Format: Agent Skills" /></a>
  <a href="viagra/SKILL.md"><img src="https://img.shields.io/badge/Skills-1-15803d" alt="Available skills: 1" /></a>
</p>

<p align="center">
  <a href="#功能">功能</a> · <a href="#安装">安装</a> · <a href="#使用">使用</a> · <a href="#工作原理">工作原理</a> · <a href="#贡献">贡献</a>
</p>

`viagra` 是一个采用 [Agent Skills](https://agentskills.io) 格式的技能包。它帮助编码助手在动手前找到项目现行决定，保留重要取舍和已验证的排障经验，再把反复验证过的操作整理成项目专属工作流。

**默认只读。** 普通开发不会自动给项目建档。可以只要求记录一件事，也可以初始化项目记忆，明确委托后续维护。查询时即使发现索引过期，也只报告，不顺手修改。

## 功能

本仓库提供一个 Skill：[viagra](viagra/SKILL.md)。下列模式由请求和项目指令决定，不需要输入模式名。

| 模式 | 适用场景 | 行为 |
|---|---|---|
| `read` 检索与检查 | 查询、评审、自查是否需要补记，或意图不明 | 按范围查索引和记录，沿替代关系核对现行决定，只报告问题 |
| `record` 单次记录 | 明确要求记录一项决定或经验 | 查重后写入该项和必要导航，不因此开启后续写入 |
| `maintain` 日常维护 | 项目指令已明确委托，且本次开发涉及相关内容 | 只维护有证据的变化；未命中不写文件、不刷新日期 |
| `init` 初始化 | 明确要求接入项目记忆或开启维护 | 保留原有协作约定，增量补充入口、索引与维护规则 |
| `cleanup` 整理 | 明确要求去重、修复、归档或迁移 | 限定在授权范围内，保护历史记录和未提交改动 |

用户规定的只读或文件范围优先。已有 `.agents/` 目录、普通提交、重复提问本身都不是写入依据。

## 安装

### 使用 Skills CLI

需要本地可用的 Node.js/npm 环境。在目标项目中运行：

```bash
npx skills add 7788dev/viagra-skill --skill viagra
```

按提示选择目标编码助手和安装方式。添加 `--global` 可安装到用户级目录。具体支持的助手和选项见 [Skills CLI 文档](https://github.com/vercel-labs/skills#install-a-skill)。

### 从本地源码安装

克隆本仓库后，在仓库根目录运行下面的命令，可安装当前本地版本：

```bash
git clone https://github.com/7788dev/viagra-skill.git
cd viagra-skill
npx skills add . --skill viagra
```

也可以将完整的 `viagra/` 文件夹复制到宿主工具支持的技能目录。安装路径、重新加载方式及自动发现机制以宿主文档为准。

## 使用

安装后，在项目会话中直接描述任务：

**初始化并开启日常维护**

```text
使用 viagra，为当前仓库初始化项目记忆，开启日常维护。
保留已有 AGENTS.md 规则，命令和约定以仓库实际内容为准。
```

**只记录一项决定**

```text
使用 viagra，记录刚批准的缓存保留期方案、备选方案和取舍。
方案还没实施，请保留当前规则，不要开启日常维护。
```

**记录已验证的排障经验**

```text
使用 viagra，把刚才确认的导入失败原因、适用环境、修复方法和验证结果记为一条经验。
```

**只读检索或检查**

```text
使用 viagra，查一下缓存保留期当前是多少、依据是哪条记录。发现冲突只报告。
```

```text
使用 viagra，检查最近一次提交是否需要更新项目记忆，先不要改文件。
```

**整理已有记忆**

```text
使用 viagra，合并项目记忆中的重复说明，修复失效的相对链接。保留历史记录，不迁移目录。
```

## 工作原理

开发前从适用的 `AGENTS.md` 进入[轻量索引](viagra/assets/memory-index.md)，按模块、路径和关键词选读。开发中收集真实取舍和验证结果，不写过程日志。只有获准写入时，才按项目自己的[维护规则](viagra/assets/memory-guide.md)查重、判断是否保留并同步导航。

下面是使用一段时间后的项目示例。初始化不创建示例记录或空工作流目录。

```text
your-project/
├── AGENTS.md                         # 项目约定、检索入口及可选的维护委托
└── .agents/
    ├── notes/
    │   ├── README.md                 # 现行与待定记录、工作流入口、历史记录
    │   ├── MAINTENANCE.md            # 写入、复核、晋升与归档规则
    │   ├── adr-0001-cache-retention.md
    │   └── lesson-0001-reindex.md
    └── skills/
        └── rebuild-index/
            └── SKILL.md
```

新项目采用 `Memory-Schema: 3`。索引通过相对链接指向同目录的维护规则，后续会话不依赖本 Skill 的安装位置。Schema 2 的合一指南和旧目录仍可使用；只有明确要求才[迁移](viagra/references/cleanup.md)。

### 何时记录、何时生效

- **[技术决定（ADR）](viagra/references/decisions.md)**：记录问题、取舍、真实备选和后果。`proposed` 表示提议，`accepted` 表示已采纳但待实施或验证，只有 `implemented` 才作为已落地依据。被否决或撤回用 `rejected`。例如保留期从 15 天改为 30 天，批准时仍按 15 天执行；新方案落地并验证后，旧记录才改为 `superseded`，双方互链，更新索引和现行规则。
- **[排障经验（Lesson）](viagra/references/lessons.md)**：原因已确认、解法已验证且有复用价值，首次成功即可记录为 `active`，注明范围和证据。无法复现的猜测不写成成功经验。
- **[常设规则与工作流](viagra/references/workflows.md)**：只有必须常驻的约束才进入适用的 `AGENTS.md`。工作流需在至少两个独立任务或样本上成功，且有明确触发条件、复用价值和可执行环境。重试、重复描述和失败均不计。受管工作流在前置元数据后用 `<!-- project-memory-workflow -->` 标记，并从索引链接；不接管第三方 Skill。
- **复核与归档**：遇到 `Review-when` 指定的变化或反例时重新核实，不按年龄自动作废。仅剩历史价值时标为 `archived`，保留原路径、理由与已有替代关系。可变参数以当前实现和配置为准。

维护依赖编码助手实际读取项目指令，没有 Git hook 或后台服务。提交后发现的遗漏只补到工作区，不自动提交或改写历史。

## 常见问题

**需要运行服务或配置 API Key 吗？**

Skill 本身是一份指令文档，没有独立运行时，也不要求配置专用 API Key。安装工具和编码助手各自的环境要求另计。

**记忆文件存在本地，是否就代表数据不会离开设备？**

产物保存在项目目录中，Skill 本身不提供上传服务。编码助手读取这些文件后的数据处理方式取决于宿主和模型配置；Git 同步也可能将文件推送到远端。不要把密钥或敏感信息写入记忆。

**会覆盖现有 AGENTS.md 吗？**

规则要求先读取已有内容并增量整合。已有有效指令需要保留，清理篇幅时保留必要的导航入口。

**支持所有编码助手吗？**

文件使用 Agent Skills 格式，但安装、调用和 `AGENTS.md` 自动加载能力因宿主而异。本仓库没有完成所有宿主的兼容性测试。

## 仓库结构

```text
viagra-skill/
├── viagra/
│   ├── SKILL.md       # 精简入口、触发边界与操作路由
│   ├── references/    # 按需读取的操作与验证说明
│   ├── assets/        # 轻量索引与可移植维护规则模板
│   ├── scripts/       # 只读检查与合成场景工具
│   └── tests/         # 工具回归测试
├── assets/
│   └── lion.svg       # 仓库狮子图标
├── README.md
└── LICENSE
```

## 贡献

欢迎通过 [Issue](https://github.com/7788dev/viagra-skill/issues) 报告问题，或提交 PR 改进规则与文档。

请描述触发场景、预期行为和实际行为。修改 Skill 时同步 README、索引和维护规则模板，保留已有项目的扩展与规则。不要把真实项目的私密记录提交为示例。

从仓库根目录运行工具检查与回归测试（Python 3.10+，仅标准库）：

```bash
python -B -X utf8 viagra/scripts/check_memory.py . --markdown viagra --markdown README.md
python -B -X utf8 -m unittest discover -s viagra/tests -v
```

[只读检查器](viagra/scripts/check_memory.py)核对本地链接、记录字段、替代关系、索引、现行规则与工作流入口。`--strict` 额外检查正文和旧版导航；目录级入口用 `--markdown` 指定。工具不创建、修复或提交项目记忆。

[评估工具](viagra/scripts/evaluate.py)提供 11 个合成场景，覆盖只读检索、初始化、决策落地与替代、经验记录和工作流晋升。先 `prepare`，在新会话中实际执行任务，再 `verify`；`--natural` 可省略提示中的技能路径。工具本身不调用模型或 API。具体方法与评估边界见[验证说明](viagra/references/validation.md)。

## 参考

仓库组织参考 [Anthropic Skills](https://github.com/anthropics/skills) 与 [Vercel Agent Skills](https://github.com/vercel-labs/agent-skills) 的公开文档。项目独立维护，与上述组织无隶属关系。

## 友情链接

- [LINUX DO](https://linux.do/) · 技术交流社区

## License

[MIT](LICENSE) · [7788dev](https://github.com/7788dev)
