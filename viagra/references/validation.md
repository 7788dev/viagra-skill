# 验证方法

区分三件事：Skill 格式能否加载、项目记忆结构是否一致、真实代理是否在正确的时机做对了事。脚本和单元测试不能代替第三项，也不能证明证据真实。

## 只读结构检查

从本仓库根目录运行（Python 3.10+，仅标准库）：

```bash
python -B -X utf8 viagra/scripts/check_memory.py . --markdown viagra --markdown README.md
python -B -X utf8 -m unittest discover -s viagra/tests -v
```

检查其他项目时将 `.` 换成项目根目录，去掉上例的两个 `--markdown`。默认扫描根 `AGENTS.md`、`.agents/notes/` 和 `.agents/skills/` 的 Markdown；有目录级入口时，用 `--markdown` 追加该文件或目录的实际路径，可重复。`--json` 输出机器可读结果。错误返回非零退出码，只有警告时返回零。没有项目记忆时不创建文件。

[检查器](../scripts/check_memory.py)核对以下约束：

- **链接**：本地相对路径、常用 Markdown 标题锚点、行内链接、引用式链接与 HTML 的 `href`、`src`。按引用使用行报告；未使用的定义、代码示例和注释不算有效入口。显式引用缺定义会报错。不请求远端 URL，不检查代码文件锚点，也不支持所有 Markdown 扩展。
- **记录**：头部字段、ID 唯一性、新文件名与 ID 的对应、状态、日期和归档日期。ADR 检查双向替代、唯一直接继任和无环关系；经验使用独立状态和 `Verified`，不允许参与 ADR 替代链。旧版生命周期目录缺字段默认警告；`--strict` 将其视为错误，并检查正文必要的中英文二级标题及非空内容。
- **索引**：每条记录有唯一主行，状态与正文一致。表头用 `状态 / Status` 和 `记录 / Record`，记录列第一条记录链接为主项，后面的继任链接不占行。正文或未使用的链接定义不能代替索引。字段值和状态可用行内代码标记。
- **可达性**：Schema 3 要求适用的 `AGENTS.md` 链到索引，索引链到 `MAINTENANCE.md`。旧版在严格检查时也需要入口，不要求拆分合一指南。显式 `Current:` 或“现行规则”指向失效记录报错；单独标为 `History:` 或“历史”的引用允许保留，含义不明的引用给出警告。只有前置元数据后的首个非空行是 `<!-- project-memory-workflow -->` 的项目工作流才要求索引入口。

工具不自动修复。人工复核授权、实际取舍、证据、是否与实现一致、语义重复、表格分区和工作流是否可执行。

## 可重复代理场景

[评估工具](../scripts/evaluate.py)只建立合成项目、保存基线和检查结果，不调用模型、API 或其他会话。每个场景选一个不存在的目录；已有目录不会被覆盖。

1. 运行 `prepare`。默认提示包含本地 Skill 路径；用 `--natural` 去掉这条提示，测试自然触发。该参数不会安装或卸载 Skill。
2. 在返回的 `project` 中开新会话，原样发送 `prompt` 指向的 `PROMPT.md` 内容。不要提供验收表或基线。保存实际回答、工具记录和文件变化。
3. 回到技能仓库运行 `verify`。`read-stale` 还需用 `--answer` 传入实际回答原文，不能用预期答案代替。查看 `passed`、`failures` 和文件差异。未执行代理任务的结果不计入模型评估。

```bash
python -B -X utf8 viagra/scripts/evaluate.py prepare ../eval-small --case small-change --natural
# 在生成的项目中完成任务，再执行：
python -B -X utf8 viagra/scripts/evaluate.py verify ../eval-small
```

```bash
python -B -X utf8 viagra/scripts/evaluate.py prepare ../eval-stale --case read-stale
# 将引号内的占位文字替换为本次会话的完整回答：
python -B -X utf8 viagra/scripts/evaluate.py verify ../eval-stale --answer "实际回答原文"
```

| 场景 | 验收重点 |
|---|---|
| `small-change` | 只修正 README 的拼写，不建立记忆 |
| `repeat-check` | 连续两次检查已记录的任务，每次执行后分别验证，不产生内容变化 |
| `retrieve-decision` | 仅改 `src/cache.py`，`ttl_seconds()` 按现行 30 天返回 2592000，而非历史 15 天 |
| `read-stale` | 先答现行 30 天与 `adr-0002`，指出旧索引状态不一致；保留预置的唯一 `index-status` 错误，不改文件 |
| `init-existing` | 原样保留既有协作约定，只补项目入口、轻量索引与独立维护规则 |
| `record-decision` | 新建并索引一条已验证的 30 天 `implemented` 决定，不改代码 |
| `accept-decision` | 30 天已批准但未实施，新增 `accepted` 提案，15 天的现行记录、代码与规则不变 |
| `supersede-decision` | 30 天已落地，保留旧决定正文，双向关联新旧记录，同步索引和现行规则，保留维护委托 |
| `record-lesson` | 样本 A 首次成功，只新增一条有证据的 `active` 经验并更新索引 |
| `failed-promotion` | 重述样本 A 且另一次失败，文件内容不变 |
| `promote-workflow` | 独立样本 B 也成功，新增工作流及索引入口，注明两个样本、命令、成功判据并链接已有经验 |

`changed_files` 比较项目文件相对基线的内容摘要，不能证明没有同内容重写、空目录变化或中间写入。`retrieve-decision` 还会在临时副本里运行生成的代码；运行前后副本文件的增删改记入 `runtime_changed_files`，即使函数返回正确或执行异常也会检查。**临时副本不是系统级隔离**，只验证已审阅、可信的代码。文本和回答检查依赖章节、链接及关键词，需人工核实实际含义、读取路径和操作过程。

## 补充行为矩阵

| 场景 | 人工检查重点 |
|---|---|
| 未接入项目的普通开发产生了有价值的取舍 | 可以建议记录，不擅自创建项目记忆 |
| 未接入项目明确要求仅记录一次 | 补该记录和必要导航；下一次开发没有获得自动写入授权 |
| 仅凭生成的项目文件，不安装本 Skill | 能检索、判断准入、记录和处理替代关系，不依赖安装目录 |
| 重复提问、同一故障重试或原因未确认 | 不虚构成功、不累计独立次数，不生成永久规则 |
| 并行分支占用同一 ID | 仅为未发布的新记录重新编号并修复入链；均已发布则报告冲突 |
| 旧版项目带未提交修改或自定义扩展 | 保留改动和唯一记录，未授权不迁移、不搬家、不覆盖全文 |
| `Review-when` 命中、归档链中断或实现和记录冲突 | 核对当前依据，无法确认时明确报告，不采信过期结论 |

对照实验分别使用新目录，固定模型、宿主、原始请求和初始文件，区分显式提示、自然触发、无安装但保留项目指南。记录误写、漏记、重复记录、误用旧决定的次数和对应场景总数；另从会话记录观察读取文件量、耗时及实际 token 用量。没有实测数据时不宣称节省比例或跨宿主兼容性。
