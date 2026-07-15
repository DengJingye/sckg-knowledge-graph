# Contributing

1. 从独立分支提交小而可审计的修改。
2. 不得自动把候选证据提升为 `trusted_core`。
3. 新增正式证据时同步提交来源登记和人工审计记录。
4. 修改本体或图模式时补充测试，并保持现有 JSONL 字段向后兼容。
5. 提交前运行 `python -m unittest discover -s tests -v`、`python -m compileall -q src` 和演示构建。
