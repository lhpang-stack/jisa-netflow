# 返修数据身份、输入重叠与多重性审计

2026-11-24。适用于 the NetFlow study 的事后返修分析。使用投稿候选标签中的 fiwae 代码。恢复脚本调用原采样与变换函数，读取可核验的历史摘要。确认流程只恢复样本与输入，不加载模型。历史 artifact_manifest 原件不可用，新生成的 JSON 都保留各自的恢复身份。

独立工作目录可以替换。以下在含这些脚本的目录运行，先将 PAPER_ROOT 指向仓库，再将 SOURCE、DOMAIN、OUT 和 PY 设为对应源包、域名、独立产物目录和 Python 解释器。示例以 ToN 为例。

```sh
SNAPSHOT=$(mktemp -d)
git -C "$PAPER_ROOT" archive jisa-submission-candidate-20260901 src/fiwae configs | tar -x -C "$SNAPSHOT"
export PYTHONPATH="$SNAPSHOT/src"
EVID="$PAPER_ROOT/docs/submission_status/2026-11-24-recovery"
DOMAIN=nf_ton_iot_v2
"$PY" -m unittest -v test_identity
for STAGE in roles arrays confirmation; do
  "$PY" replay_identity.py "$STAGE" --dataset "$DOMAIN" --archive "$SOURCE" --work "$OUT" --configs "$SNAPSHOT/configs" --evidence "$EVID" || break
done
"$PY" overlap_audit.py --dataset "$DOMAIN" --domain-dir "$OUT/$DOMAIN" --evidence "$EVID" --output "$OUT/$DOMAIN/input-overlap"
"$PY" archive_multiplicity.py --dataset "$DOMAIN" --domain-dir "$OUT/$DOMAIN" --output "$OUT/$DOMAIN/source-frequency"
```

仅 CSE 与 ToN 有历史确认样本。BoT 和 UNSW 只执行 roles、arrays 与 overlap_audit。各输入应来自用户提供或官方归档，无需复制到 git。重复运行请使用新的输出目录或从已验证的阶段继续。公开包保留轻量审计摘要与清单；源流量、样本向量、分数和布尔掩码留在本地。

## 核验及解释

- `roles` 在采样前验证 ZIP 的原 SHA-256，由冻结分层配额、源行优先级和全模式分配函数生成六个角色。对比全部原角色大小，并检查原 grouped_roles.csv.gz 的 SHA-256。gzip 头的时间戳取自文件创建时刻，试验有限个历史写入时刻。只有整个文件摘要匹配才写入该时间戳。原时间线索与大小取自历史 Git blob `c3a911eb7576fee083f5010a7c956057ad2a0830` 内盘点记录，只保留相关文件名。未匹配时保存当前摘要与解压内容摘要。
- `arrays` 只用正常 ae_train 拟合变换器。四个域的原预处理文件绑定源 gzip 摘要和预处理配置。另逐项核对列名、顺序、分组、每个角色形状和未知类别率。historical-dev-sha256.json 含四域各 16 个原 NPY 文件摘要，取自 11 月 19 日机器结果归档内 netflow_v2_direction_cache 对应 manifest 的 roles.source_sha256。它们直接验证四个开发角色的 X、y、attack 和 source_row_index。数组即使复现，也须把本次拟合对象标明为重建版本。测试角色原 NPY 文件哈希未保存在这个清单中。
- `confirmation` 复用 0063 的选择与物化函数，在确认样本集合与归档配置 SHA-256 相同时才继续。CSE、ToN 的 selection.csv 冻结哈希及压缩 CSV 哈希见 docs/final_mainline_archive_manifest.md。重新检查排他性、逐行源编号、签名、二元标签、家族和配额。由重建预处理器得到 float32 确认输入。
- `overlap_audit` 包含历史 41 字段分割签名，然后逐层比较排除标识符后的工程特征、去除整个编码组无保留维的工程特征、最终 float32 向量以及五个种子的硬子空间。工程特征阶段保留未知类别原值。最终 float32 使用冻结配置的编码与保留掩码，同时包含未知类别归零、高精度数值舍入等实际合并原因。精确行键比较完整数值字节，正负零等价；Python 字典以完整键判断相等，即使其内部哈希冲突也不会把两行合并。历史分割签名单独沿用当时的 64 位定义。
- 对每对角色报告共同不同向量数、两侧含该向量的记录数与相应分母，按正常、攻击分开。二元标签不参与匹配，故允许跨标签同输入。分角色报告不同向量、单位多重数和重复涉及的记录总数。另生成“在开发角色均未出现”的探索测试掩码，以及“在全部六个旧角色均未出现”的确认掩码。将这些掩码用于各方法的冻结阈值敏感性或共同子集比较时，记录子群样本数、类别和家族构成变化。硬子空间天然使不同完整样本变得不可区分。
- `archive_multiplicity` 对选中的正常确认模式与全部旧正常模式逐个遍历源包计数，保存源行 ID 以验证与随后分数对齐。用这些计数对所抽中的合格新模式加权，可得到其覆盖记录的事后 FPR 诊断。均匀模式抽样后的比率加权仅用于估计，不能把它直接称为全源正常流量 FPR。旧模式与新模式的成员构成不同，重新加权本身不能消除入组选择的影响。

## 事后净化重复评价

purified_eval.py 可直接使用返修 allocation_controls.py 生成的三种主方法七个候选的全部检查点。传入六个角色的数组目录、一个种子的运行目录、原软分配模型配置和新的结果目录。确认矩阵存在时也评价该角色。先验证模型绑定使用相同开发数组与配置，各检查点逐一校验。

1. 保留训练与 RF 重要性估计的原始角色。AE 仍只拟合正常记录。AE 与 RF 的拟合角色之间可以在某种投影下共享输入。
2. 对每个候选，使用其实际 float32 输入表示。正常校准排除与任一拟合角色存在相同输入的行；以剩余正常行的 higher 分位数确定两档阈值。保留同角色重复行及其记录权重。
3. 验证角色排除与两拟合角色和原校准角色相同的表示。全部候选在其共有验证子集按名义 1% 阈值召回、平均精确度、较小强度/预算的原顺序选取；保留每个候选自身的资格与共有验证集的正常、攻击和家族分母。先写入 development-selection.json 才读取测试数组。
4. 探索测试排除任一四开发角色的表示，确认评价排除全部六个旧角色。三种入选方法在相同记录交集报告实际 FPR、攻击召回、家族分母与检出数、标准化 0–1% pAUC，另列每个方法自己可保留的人群。完整原始角色均作为排除参照，即便某行在早一级修正中已经被剔除。候选的归一化权重与检查点均取自原搜索预算，使用完整角色按原 batch 顺序评分再作掩码，避免分批尺寸改变边界并列。

这个重复评价改变了校准、选择和评价人群，属于返修期分析。校准与共同验证的剩余行数可因硬投影大幅减少，小样本阈值不确定性需随结果报告。各方法选中以后使用共同测试分母；该分母可随种子变化。

## 原结果的确定性界

historical_bounds.py 将归档混淆矩阵与严格新颖子集人数相结合。若原某类共 N 行、报警 k 行，去掉重合后保留 n 行，则原模型在新颖子集中的报警率在 max(0,k−(N−n))/n 与 min(k,n)/n 之间。分别取攻击与正常便得召回率、误报率的界。对任意方法与普通 AE，在同一子集取前者下界减后者上界、前者上界减后者下界得到差值界。五个模型的界逐种子平均；这些是确定性可行区间，无须重建原分数，也没有统计置信度解释。完整表示与全部表示共同新颖代表不同估计对象。测试按四个开发角色、确认按六个旧角色排除表示重合。n 为零时结果为空。test_purified.py 穷举小样本所有保留子集检查上述界。

assemble_identity.py 提供本轮原始 9 种表示和所有角色对的可读表。audit_membership.py 将各角色有序源行、签名、标签、攻击名规范为 UTF-8/LF CSV 后分别求 SHA-256。refine_encoding.py 进一步在 40 个原始无 DNS_QUERY_ID 字段、类别已编码但保留原数值、以及双精度编码数值层计算重合。再次分块通过已拟合转换器并核对所有单精度结果与已保存矩阵一致。类别独热组用无损活动列索引表示，零向量单独编码，避免比较双精度宽矩阵时的内存开销。
