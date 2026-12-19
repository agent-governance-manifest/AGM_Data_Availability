# 35 仓统一口径复核定案

依据独立审查定案，19 项候选修改采纳 16 项、驳回 3 项。原始编码与裁决数据保留，15 仓裁决后的维度值逐项锁定。
JSS 投稿唯一权威 50 仓数据源为 `figure3_repository_level_source_data_v2_final.csv`。
SHA-256 `d32848fcf8f4ebffdb077c5ab52bed2032139dbd711b38d70494d0706e23342f`。正例 E–L 依次为 25、14、5、5、13、7、27、0。Core-4（F/G/H/I）共现频数依次为 29、10、6、5、0。

| 仓库 | 维度 | 复核前 | 候选 | 终值 | 定案 | 理由 |
|---|---|---:|---:|---:|---|---|
| ClickHouse/ClickHouse | I | 0 | 1 | 0 | 驳回 | 生成代码责任与低投入 PR 关闭的条款不足以确定专门的 AI 审查门槛。保守边界与 astral-sh/uv 一致。 |
| denoland/deno | I | 0 | 1 | 0 | 驳回 | 模板中的披露警示不足以确定维护者面向 AI 的独立评审门控。保守边界与 astral-sh/uv 一致。 |
| google-gemini/gemini-cli | G | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| google-gemini/gemini-cli | H | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| google-gemini/gemini-cli | I | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| google-gemini/gemini-cli | J | 0 | 1 | 0 | 驳回 | 敏感改动的评估和额外审批工作流未实施 AI 贡献治理规则。编码边界与 openssl 的非 AI 专项高危工作流一致。 |
| OpenHands/OpenHands | J | 1 | 0 | 0 | 采纳 | 按冻结快照复核建议采纳。 |
| oven-sh/bun | E | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| oven-sh/bun | G | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| oven-sh/bun | H | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| oven-sh/bun | I | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| oven-sh/bun | J | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| pytorch/pytorch | I | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| run-llama/llama_index | G | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| systemd/systemd | I | 1 | 0 | 0 | 采纳 | 按冻结快照复核建议采纳。 |
| systemd/systemd | J | 1 | 0 | 0 | 采纳 | 按冻结快照复核建议采纳。 |
| torvalds/linux | F | unclear | 0 | 0 | 采纳 | 按冻结快照复核建议采纳。 |
| vercel/next.js | H | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
| vercel/next.js | I | 0 | 1 | 1 | 采纳 | 按冻结快照复核建议采纳。 |
