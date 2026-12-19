# AGM 冻结源码语义核查

核查对象为 Git 提交 `6939a6602652acc1493658e0fc93125824df7cb0`。原工作树 HEAD 指向该提交，工作树已有配置、测试及未跟踪文件差异。探针从 Git 对象逐文件导出并验证冻结 blob，所有动作在本地测试案卷中执行。用 `python -B benchmark_b_plus/audit_semantics.py` 可重跑最小探针，输出 [semantic_audit_probes.json](semantic_audit_probes.json)。

## 1. TE05 的高风险回退与入案

对单一路径 `unknown/runtime.py`，`risk.py:89–94, 125–140` 先规范化并找出没有显式路径匹配的文件，然后创建 `unclassified-surface` 命中。`risk_rules.yml:2–13` 定义风险 `high` 和 6 项证据义务，省略 `case_required`，由 `risk.py:139` 读成 `false`。最高风险和是否必须建案由 `risk.py:145–163` 分开聚合，入案取规则 `case_required` 的逻辑或。 [risk.py:125](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/risk.py#L125-L163) · [risk_rules.yml:2](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/policies/risk_rules.yml#L2-L13)

两条路径使用同一文件、`human_direct` 和 `standard`。`simulate` 在任何入案模式下计算诊断义务，`open_case` 在决定无需入案时于编译和持久化前返回。六项均为阻塞证据义务，分别为 `O-SUMMARY`、`O-CHANGED-FILES`、`O-RATIONALE`、`O-TEST-COMMAND`、`O-ARTIFACT`、`O-LIMITATIONS`。 [policy.py:83](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/policy.py#L83-L125) · [service.py:102](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L102-L173)

| 请求模式 | 风险与路由 | `open_case` 实测 | 约束 |
| --- | --- | --- | --- |
| `ordinary` | `high`，有效模式 `ordinary`，`case_required=false`，`no_agm_package_submitted` | 返回 `None` 与 intake；无案卷 | AGM 入案关口允许继续普通流程。六项只在 `simulate` 诊断输出中可见。调用不授予合并许可，也不判断实际作者。 |
| `declared_agent_mediated` | `high`，有效模式同请求，`case_required=true`，`agm_case_opened` | 持久化案卷，状态 `evidence_incomplete`，六项阻塞义务未满足 | 已声明的 AGM 流程必须满足证据约束才能进入其后续核验。 |

若同一文件集另有 `case_required=true` 的命中，`policy.py:86–96` 在 ordinary 和 declared 分支前将有效模式置为 `policy_required`。这里的 ordinary 结论限于这组只触发回退的输入。 [policy.py:83](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/policy.py#L83-L125)

## 2. 角色取并集与真正执行的守卫

`obligations.py:32–81` 将单路径、交互、档位来源按义务 ID 聚合。编译值以定义表的角色集合起步（104 行），再将每一合法覆盖的角色加入（133–143 行），最终去重排序（182 行附近）。如果 A 声明 `[maintainer]` 而 B 声明 `[maintainer_verifier]`，编译出的角色集合至少包括两者和定义表中其他角色。代码未赋予角色优先级，也未做交集。 [obligations.py:97](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/obligations.py#L97-L188)

`service.py:1049–1089, 1143–1168` 的直接 `verify` 路径检查全局 `verify_evidence` 权限、请求 ID、证据与签认状态、独立核验特例及状态转换。普通义务没有逐项读取 `verifier_roles`。因此实际权限也不限于编译并集的成员。最小测试用 `.agm/replay/audit.yml` 编译出 `O-POLICY-IMPACT`，填齐测试证据并提出该单项核验。声明角色只有 `maintainer` 和 `policy_steward`，处于正确状态的 `maintainer_verifier` 实测得到 `verified`。 [service.py:1049](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L1049-L1089) · [permissions.yml:24](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/roles/permissions.yml#L24-L51) · [定义表:59](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/policies/evidence_profiles.yml#L59-L65)

`O-INDEPENDENT-REVIEW` 有独占守卫（1073–1089 行）。包含它的核验请求要求 `maintainer`，且核验者字符串不得出现在证据来源者或签认者集合中。S02 对两项守卫均得到拒绝。人工签认由 `service.py:462–513` 和 `attestations.py:16–65` 单独约束，要求真实角色配置中的 `accountable_human` 以及显式覆盖范围。 [verify 守卫](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L1073-L1089) · [attestations.py:16](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/attestations.py#L16-L65)

### 当前规则中所有可合并对

下表列出 29 对。缩写 D、T、C、X、A、P、R、U 分别对应 `documentation-low`、`task-logic-medium`、`configuration-high`、`test-strategy-high`、`authentication-critical`、`governance-policy-high`、`governance-runtime-high`、`unclassified-surface`。I1 是 `governance-self-modification`，I2 是 `authentication-configuration`。任意两个不同单路径来源都可由两个各自的代表路径触发，回退需要另一个无匹配路径；两交互可通过同时纳入四条先决风险规则触发。 [risk_rules.yml:3](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/policies/risk_rules.yml#L3-L129) · [interaction_rules.yml:2](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/policies/interaction_rules.yml#L2-L20)

集合名称仅压缩表格。**S** = `O-SUMMARY`、`O-CHANGED-FILES`。**M** = S + `O-RATIONALE`。**H** = M + `O-ARTIFACT`、`O-LIMITATIONS`、`O-TEST-COMMAND`。

| 规则对 | 重复义务 |
| --- | --- |
| D、T | S |
| D、C | S |
| D、X | S |
| D、A | S |
| D、P | S |
| D、R | S |
| D、U | S |
| T、C | M |
| T、X | M |
| T、A | M |
| T、P | M |
| T、R | M |
| T、U | M |
| C、X | H |
| C、A | H |
| C、P | H |
| C、R | H |
| C、U | H |
| X、A | H |
| X、P | H |
| X、R | H |
| X、U | H |
| A、P | H |
| A、R | H |
| A、U | H |
| P、R | H + `O-POLICY-IMPACT` |
| P、U | H |
| R、U | H |
| I1、I2 | `O-INDEPENDENT-REVIEW` |

规则对没有逐来源 `verifier_roles` 覆盖，故冻结策略中没有由并集合成导致角色集合扩大的组合。若把档位作为第三类来源，`autonomous_agent` 可与 A 合并 `O-HUMAN-ATTEST`，`heightened` 可各与 I1、I2 合并 `O-INDEPENDENT-REVIEW`，仍共用单一义务定义。普通核验忽略角色清单的问题在单一来源上即成立。 [evidence_profiles.yml:2](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/policies/evidence_profiles.yml#L2-L86) · [autonomy_profiles.yml:22](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/profiles/autonomy_profiles.yml#L22-L32) · [assurance_profiles.yml:6](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/.agm/profiles/assurance_profiles.yml#L6-L10)

## 3. `resubmit` 的保留依赖申报

- `service.py:841–911` 接受 `affected_obligation_ids`，不接受独立的 `affected_scope` 参数。空列表、未知 ID、超出当前开放修复范围的 ID，以及越界的显式证据 ID 会被拒绝。引擎从所选义务的既有 `affected_scope` 计算并集。默认分类是 `material`。 [service.py:841](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L841-L911)
- `service.py:912–947` 用原 `case.changed_files`、原 base、标签、语义目标和可选 `diff_material` 算新全局指纹。指纹变化时，`unrelated` 和 `non_material` 给每项旧证据写入保留绑定；`material` 仅清除关联所选义务的证据的保留绑定。判定用义务 ID 交集，它没有逐比较证据绑定路径与本轮真实差异。随后验证类型、范围合法性、策略绑定、制品哈希等；可用的保留绑定能通过全局指纹检查。已被拒收、过期或有其他验证失败的证据仍可被相应检查拦截。 [service.py:912](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L912-L952) · [policy.py:47](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/policy.py#L47-L80) · [evidence.py:205](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/evidence.py#L205-L273)
- `service.py:953–964` 对 `unrelated/non_material` 显式传空范围，对 `material` 传义务范围并集。`attestations.py:124–154` 遇到指纹或证据集变化时只对交集签认作废；传 `None` 才回退至所有案卷文件，传 `[]` 会保留已确认签认。注意这里对文件和 `tag:/symbol:` 范围做字面集合交集。`attestations.py:68–92` 允许具备当前贡献指纹保留标记和理由的签认满足义务。 [service.py:953](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L953-L964) · [attestations.py:68](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/attestations.py#L68-L92) · [attestations.py:116](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/attestations.py#L116-L154)

最小输入先用 `demo_app/auth.py`、`demo_app/tasks.py` 开案，填齐测试证据，签认只覆盖 `demo_app/auth.py`。各行从独立的已核验测试案卷开始。

| 后续改动与申报 | 指纹变化 | 旧认证证据 | 旧认证签认 |
| --- | --- | --- | --- |
| 改认证文件，省略分类，只选任务逻辑的 `O-TEST-EXPLANATION` | 有 | `valid`，获保留绑定 | 仍有效 |
| 改认证文件，`non_material`，选 `O-AUTH-IMPACT` | 有 | `valid`，获保留绑定 | 仍有效 |
| 改认证文件，`material`，选 `O-AUTH-IMPACT` | 有 | `stale` | 失效 |
| 只增加案卷外的 `docs/new-file.md`，`unrelated`，不传新 `diff_material` | 无 | `valid`，沿用原绑定 | 仍有效 |
| 改认证文件，传空义务列表 | 请求被拒绝 | 无修订结果 | 无修订结果 |

录入不完整、跨文件修改或未更新案卷的路径清单均可能保留失效绑定。反向边界也存在，合并义务的宽路径范围可使实际未触及的签认失效。之后的 resubmit 还会遍历全部历史证据；S11 的旧证据代在一次失效后可重新变成有效。审计应以实际验证状态为准：`retained_evidence_ids` 报告额外排除了所选义务，而 `non_material/unrelated` 下所选义务的证据仍可能被验证为有效。 [service.py:924](https://github.com/agent-governance-manifest/agent-governance-manifest/blob/6939a66/src/agm/vnext/service.py#L924-L982)
