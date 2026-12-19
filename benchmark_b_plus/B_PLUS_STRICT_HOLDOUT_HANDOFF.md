# JSS B+ · 严格消融与独立留出

最终引擎锁定为 `f237a7d94b730c9893a67ff36244b0cec04eb3ce`，直接继承 `8ff6424`。既有 30 条、82 轮轨迹作为缺陷发现与修复回归集。新建 `holdout_8` 用于提交后的独立检验。原 `6939a66` 消融作为历史记录单独保留。 [提交及开关哈希](final_hardened_commit.json) · [引擎实现差异](retention_and_fail_closed.diff) · [历史 B2 审计](historical_b2_audit.json)

## Fail-closed 准入和不变量

选择性保留要求集成方同时提供最新累计变更路径与本轮真实触及路径。引擎用上一轮保存的文件记录和当前工作树字节交叉核验。任一范围缺失、触及路径不在新旧累计清单中、文件记录揭示漏报、旧案缺乏文件基线，或只有不透明的指纹变化而无触及路径，都会使旧证据和签认全量失效。调用方分类和义务清单不能缩小已知真实改动的失效范围。

四条不变量分别验证历史失效证据不能在后续修订复活、范围收窄与矛盾报告触发保守失效、普通证据义务／人工签认义务／独立核验均受编译角色表约束、后续路径与强制新策略进入同一义务闭包。缺失或矛盾的 diff 在三种模式中均有参数化测试；独立核验仍要求 maintainer 专属和参与人分离。TE05 双入案路径继续受回归保护。

最终工作树全量 **574 项通过**，其中 9 个新增测试实例覆盖四条不变量。旧演示通过明确的完整 diff 或明确的零改动输入继续检验局部重验语义。原先依靠不透明指纹标记保留签认的用例改为检查保守作废。公开 ZIP 的回归仍按原冻结提交验证，原演示快照与发布文件不变。

## 五臂各自回答的问题

| 对比 | 控制及唯一变化 |
| --- | --- |
| Hardened ↔ B1 | B1 是头提交 CI、静态清单和推送清除审批的平台模型。比较完整治理系统的工程增量。 |
| Hardened ↔ B2 | 同最终提交、策略、角色、生命周期和输入，算法设置为 `GovernanceService(retention_mode="none")`，实质修订全量失效证据与签认。 |
| Hardened ↔ B3 | 同最终提交与治理流程，算法设置为 `GovernanceService(retention_mode="path_intersection")`，用旧对象声明路径与真实触及路径的精确交集决定修订保留。过期、退休、强制迁移等公共绑定守卫继续生效。 |
| Hardened ↔ AGM-6939a66 | 直接执行冻结版本，衡量五类已发现失效模式的定向修复。 |

Hardened 显式使用 `retention_mode="semantic"`。两个消融都在同一服务内部走同一状态机，评测器不额外改写案卷状态。逐轮输出含模式、编译状态、作用域、门禁、强制迁移和保留记录 ID。三种模式在回归集中核对义务、提交绑定、策略指纹、独立核验状态和角色拒绝的一致性。 [运行器](run_benchmark.py) · [系统适配器](benchmark_systems.py)

## 留出锁定与取样

先锁定 Git 提交，再发起公开 API 采集，首次留出运行前写入独立真值及 SHA-256。真实留出沿用原公开筛选规则，在原三仓各取两条，风险面与 CI 各一个配额，按原路径覆盖和 PR 编号规则确定顺序。排除已纳入或上轮 API 校验拒绝的 PR，以及与旧样本重合的提交 SHA。每条均须为完整的 2–4 个连续单父提交，公开逐 SHA 清单与归档及公开 PR 聚合文件清单一致。 [采集器](lock_holdout.py) · [引擎后置取样时间与元数据](holdout_8/holdout_8.json) · [真值锁](holdout_8/holdout_lock.json)

| 留出 ID | 真实 PR | 修订轮数 |
| --- | --- | ---: |
| H01 | django/django #21208 | 2 |
| H02 | django/django #20587 | 3 |
| H03 | eslint/eslint #20327 | 2 |
| H04 | eslint/eslint #20547 | 4 |
| H05 | astral-sh/uv #19814 | 3 |
| H06 | astral-sh/uv #19487 | 2 |

H07 在三轮内改名并删除 PR 自身新增的测试文件；H08 用三轮刻画认证影响证据依赖声明范围外配置文件的情形。该额外依赖只进入独立真值，不作为被测引擎的路径或输入提示。真实留出使用与回归集相同的仓库和路径政策，因此检验的是同一抽样框内未见的 PR 和提交。 [留出真值 JSON](holdout_8/holdout_ground_truth.json) · [逐轮抽查表](holdout_8/holdout_ground_truth_summary.md)

## 2×2 与历史口径

一个共同证据机会要求五臂都在上一轮完成相应控制。没有共同旧对象的控制单列为排除数，仍参与阻塞义务漏检。每个可比较机会以本轮接受上轮原证据为预测保留，以独立真值为标签；已退休控制的旧记录属于应失效。`total_prior_evidence = safe_retainable + should_invalidate = TP+FN+FP+TN`。安全保留召回、精确率和证据错放率（FPR）分别为 `TP/(TP+FN)`、`TP/(TP+FP)`、`FP/(FP+TN)`。空分母保持未定义。

历史复活的主列按**证据记录 × 后续轮次**计数。CSV 另列按轨迹与记录 ID 去重的数量。回归和留出中，冻结 AGM 分别出现 37 次、13 次复活，恰对应 37、13 个不同记录。跨代精确率把持续错放或旧记录复活也纳入实际接受的记录，和 2×2 的相邻机会精确率分开列示。 [合并矩阵 CSV](strict_evidence_confusion_matrix.csv)

墙钟时间包含本地策略解析、案卷状态、证据校验及夹具补齐。B1 是本地模型，三种加固模式同走原生 YAML 持久化。计时不包含真实人工、上游 CI、GitHub 网络采集及旁路诊断。

## 结果文件与离线复现

- [回归 30 条五臂完整表](strict_five_arm/five_arm_metrics.md) · [逐轨迹 CSV](strict_five_arm/benchmark_results_by_trajectory.csv) · [逐轮观察](strict_five_arm/benchmark_round_observations.json)
- [留出 8 条五臂完整表](holdout_8/results/five_arm_metrics.md) · [逐轨迹 CSV](holdout_8/results/benchmark_results_by_trajectory.csv) · [逐轮观察](holdout_8/results/benchmark_round_observations.json)

回归集中，Hardened 相对 B2 保住 144/147 项安全证据与 35/35 项安全签认。相对 B3，Hardened 将错放由 67/232 降至 0/232，多余重验由 29/147 降至 3/147。三种同引擎模式均为 0/694 义务漏检。B3 与 Hardened 的签认结果相同，均为 0/17 错留和 0/35 多余重签。 [回归完整分层](strict_five_arm/benchmark_results_summary.csv)

留出集中，Hardened 相对同引擎 B2 正确保留 34/34 项安全证据，并保留 10/10 项安全签认。相对同引擎 B3，Hardened 将错放从 17/71 降到 1/71、多余重验从 7/34 降到 0/34。二者均为 0/189 漏检、0/4 签认错留、0/10 多余重签。真实 PR 留出上的证据错放分别为 10/51 和 0/51。 [留出分层与 2×2](holdout_8/results/five_arm_metrics.md)

唯一加固版错放发生在 H08 第 2 轮。认证影响证据实际依赖配置文件，旧证据声明只覆盖认证路径，引擎因此沿用首轮记录。第 3 轮该记录仍然有效，跨代精确率为 33/35，相邻 2×2 精确率为 34/35。记录持续错放，没有经历失效后复活。H07 的重命名与删除则完整进入路径与义务重算，两轮均没有加固版错放。引擎与两套真值在看到这些结果后保持原哈希。 [逐轮功能记录](holdout_8/results/benchmark_round_functional.json)

H08 提供了完整的累计文件与真实触及路径。遗漏发生在证据的依赖声明处，说明 fail-closed 的输入完整性检查无法推断未声明的跨文件依赖。实际集成也仍需可信 diff 提供者交付两个完整路径集合，案卷内的文件记录无法自己发现同时遗漏于旧、新清单的所有文件。

```powershell
python -B benchmark_b_plus/run_benchmark.py --dataset regression_30
python -B benchmark_b_plus/run_benchmark.py --dataset holdout_8
python -B benchmark_b_plus/selftest_b_plus.py --repeat
python -B benchmark_b_plus/verify_isolation.py
```

主基准和复跑均直接读取已锁定的两批数据。公开 API 只用于首次建集。13 项基准自测全部通过；两批完整离线复跑共 520 个系统轮次，逐轮功能状态和聚合非计时指标均逐字节一致。四份旧基准文件、留出锁、稿件 8 份文件、原提交对象和 142／151 项历史载荷均通过复核。 [最终复跑验证记录](strict_replay_verification.json)
