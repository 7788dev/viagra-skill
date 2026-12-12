# 任务前检索（只读）

1. 先读根和目标目录适用的 `AGENTS.md`。区分只提供导航的入口与明确委托日常维护的指令。没有入口时可先找已有 `.agents/notes/README.md`；检索不创建目录。
2. 以模块、路径和术语匹配索引。先读现行与待定表和相关工作流，必要时再看历史。日常读取无需加载独立维护指南；旧版合一指南按章节选读。
3. 索引不全、已过期或主题未命中时，限定在已有记忆目录中搜索，包括被忽略的 Markdown。按实际任务替换关键词：

```bash
rg --files --no-ignore -g '*.md' .agents/notes
rg -n -i --no-ignore -g '*.md' -- 'cache|缓存|src/cache' .agents/notes
```

4. 仅在需要执行相关流程时查对应 `.agents/skills/` 子目录。不递归扫描全仓、依赖目录或敏感文件。缺少 `rg` 时列举已知目录并定向读取。
5. 读匹配记录的 `Scope`、`Status`、`Evidence` 和 `Review-when`。`implemented` 是已落地决定；`accepted` 待实施或验证，不能用它覆盖现行规则。`proposed`、`rejected` 仅提供背景。`superseded` 和有继任者的 `archived` 沿 `Superseded-by` 找到生效终点。遇到断链、循环、多继任或无有效终点，报告不确定性。
6. `active` 经验仅在前提匹配时参考。命中复核条件、出现反例或与当前代码配置冲突时，先核实依据，避免用历史值覆盖当前实现。只读时报告问题和位置，不顺手修复。后续获准维护时复用已读结果。
