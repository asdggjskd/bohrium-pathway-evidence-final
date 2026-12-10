# pathway-evidence：可追溯生物机制与通路图 Skill

本仓库保存 challenge-83d4f050 的本轮作品源码。`pathway-v9-evidence` 标签用于冻结本次快照，公开入口为 [outputs/SKILL.md](outputs/SKILL.md)，方法说明见 [outputs/METHOD.md](outputs/METHOD.md)。

## 公开内容与提交包对应关系

本次快照包含从提交 ZIP 的 `outputs/` 目录逐文件读取的 21 个文本资源，在仓库根目录、`outputs/`、`results/` 和 `skills/pathway-evidence/` 中提供相同字节的副本。另有本说明及 [publication.json](publication.json)，后者记录各资源的大小、SHA-256、Git blob 标识和对应构建元数据。

提交 ZIP 的 SHA-256：

```text
56214cf66da96c4c2cdbcb7ba7832dbfeae2c533c4429e3e0f06cd0b6857fc19
```

本次发布不加入开发日志、原生模型对话或凭据文件。`publication.json` 的元数据来自实际 CLI 构建，不是正式评分结果。

## 功能范围

- 处理生物机制或通路结构，建立来源可追溯的实体、关系和图文输出。
- 区分基因、蛋白、复合物、细胞和区室，并保留源标识或 ID。
- 表达显式的并行支路、正反馈或负反馈，以及修饰和跨区室转位等中间状态；不把已陈述的过程折叠为笼统的激活。
- 输出带有定量状态、方向、颜色、虚线和箭头语义及图例的原生 SVG，并生成真正的 PDF、PNG 及关系数据。
- 对没有附属图字段的源 SVG，优先进行受约束的标签编辑，保留原始几何、曲线和无关元素。
- 区分输入缺失、来源不充分、执行失败与完成状态；不用未经来源支持的机制猜测冒充实测结果。

附图和文本中的生物学关系以当前任务提供的来源及逐条引文为限。Skill 运行不依赖网络、外部大模型服务或此 GitHub 仓库；GitHub 仅用于公开作品溯源。

## 本地核验

随包提供的合成示例覆盖 8 个实体、8 个关系实例及 16 条关联证据记录。工作副本上的本地回归覆盖五种实体图元、关系终点、负反馈标记、修饰与运输编码、真实 PDF/PNG、图例越界与折叠检测、虚线转换失败、缺失输入以及源 SVG 的无关元素保留。

这些检查验证软件行为和输入样例，不代替生物学判定，也不代表隐藏案例或平台实测得分。仓库内的 `examples/` 是运行示例，不是预设的正式答题结果。

## 运行

安装和依赖要求见 [outputs/METHOD.md](outputs/METHOD.md)。在包含 `SKILL.md` 的作品目录中，可运行所附合成示例：

```powershell
python run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```

正式任务仍以 `/input/case.json` 和 `/input/task.md` 为准，将结果写入 `/app/output/`。遇到缺失来源或无法如实完成输出时，保留结构化状态与错误信息，不输出伪造的完成结果或文件。
