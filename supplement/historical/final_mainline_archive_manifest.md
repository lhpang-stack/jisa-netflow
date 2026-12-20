# 主线实验闭环最终归档清单

- 归档日期：2026-08-30；
- 实验结果提交：`5630d4a`；
- 最终确认数据生成前提交：`7cfef7e`；
- 最终评分前提交：`637c5e3`；
- 本地里程碑标签：`archive-confirmation-20260830`；
- 状态：实验调整关闭，报告整理尚未启动；
- 远端状态：归档前本地`main`领先`origin/main` 97个提交，未执行推送。

## 1. Git内归档

Git提交包含代码、配置、自动测试、决策、协议、结果摘要和证据账本，不包含原始数据、
生成数组、模型检查点、确认CSV或分数NPZ。关键入口：

- 决策0063：`docs/decisions/0063-final-semantic-family-confirmation-prepare.md`；
- 决策0064：`docs/decisions/0064-close-experiments-and-archive-mainline.md`；
- 最终协议：`docs/confirmation_v3_preregistration.md`；
- 数据复核：`docs/confirmation_v3_prepare_review_findings.md`；
- 最终结果：`docs/confirmation_v3_score_findings.md`；
- 主证据账本：`docs/mainline_core_evidence_ledger.md`；
- 项目交接：`docs/project_handoff.md`。

## 2. 冻结配置与本机忽略工件

以下文件是复核最终主线所需的最小工件。配置文件受Git管理，其余数据/结果文件由
`.gitignore`排除并仅保存在本机。大小为字节。

| 工件 | 大小 | SHA-256 |
|---|---:|---|
| `configs/netflow_v2_confirmation_v3.toml` | 2,251 | `c261e4b281fcfb90941b66b8ef7227f631670a3a43b9f51ac3c8a269b4587cbc` |
| `results/netflow_v2_confirmation_artifacts/artifact_manifest.json` | 74,863 | `88c69d57123d3ba31f028a1fd637a1e0ff4df2fc3d5a4fc58d394df78258bb21` |
| `results/netflow_v2_confirmation_family_closure_capacity/family_closure_capacity.json` | 11,463 | `e9a9b1adf16dbc3e5d066514681e3568628ab8a698b2a365bf98de0142c4b600` |
| `data/processed/netflow_v2_confirmation_0063/confirmation_data_manifest.json` | 5,598 | `d404176e755723a01ee1f06293c9022e5bc34aa0d0737f87a249e26f7f670620` |
| CSE确认CSV | 1,138,193 | `173846f4e45ebb484eb23e4285cdb0110e9a22372b07a5c3ae165d418522a102` |
| CSE选择清单 | 1,176,674 | `7a30d4f323112058be6ae3ccb4b9a749e54991c9309ca06f426e91182395d1b0` |
| ToN确认CSV | 646,227 | `f176bd3e3b5c4787c9388df262e4d3decdb3195eb96a721ea6b2a49f00fadea9` |
| ToN选择清单 | 1,115,915 | `b9da7235b2eebc954c2b77ac7f199f494c1a69dd9480117491d004e82bee271a` |
| `results/netflow_v2_confirmation_0063/confirmation_metrics.json` | 128,328 | `ff8b9c857186ae2fc77d85c57d5a4ab4c79e3436a30740f1550f2a3fc680d342` |
| CSE分数NPZ | 1,458,161 | `8846a7f15035062b2bc7771b7aec6a43b38d5aa43289644bad8b36036054a587` |
| ToN分数NPZ | 1,442,650 | `fb7bed21530220d555eff1d8ef2d4c34c59a1396706b565bdf8481fe7c177b62` |

正式NPZ字符串数组的pickle格式和数据清单物化布尔值瑕疵已分别在最终评分与数据复核文档
中透明记录；不修改封存工件。数值分数、指标、样本、配额和哈希不受影响。

## 3. 暂停边界

- 当前不删除0059/0061空暂存目录，它们保留失败关闭痕迹；
- 当前不压缩、搬移或复制原始数据和忽略工件；
- 当前不推送远端，不声称远端已备份；
- 当前不生成新表、新图、新报告或新实验结果；
- 恢复前先重新计算本表SHA-256并核对本地标签所指提交。

## 4. 完成度说明

实验与独立确认层已经闭环；中文完整技术报告、自动主表/图、复现说明和答辩材料仍属于
待整理交付物。暂停不等于这些文稿已经完成，也不影响现有实验结果的冻结状态。

## 5. 后续本地目录整理

用户随后于2026-08-30单独授权整理本机项目目录。该操作没有重新开放实验，只把外部论文、
官方数据包和早期工作副本归并到正式项目根目录，并清理经哈希或patch-id核验的重复项。
最终确认工件、0059/0061空暂存目录及本清单中的路径和哈希均保持不变。完整记录见
`docs/local_workspace_consolidation.md`。
