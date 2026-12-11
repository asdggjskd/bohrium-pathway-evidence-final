# pathway-evidence：可追溯生物机制与通路图 Skill

本仓库保存 challenge-83d4f050 的本轮作品。`pathway-v11-locators` 标签冻结本次快照。公开入口为 [outputs/SKILL.md](outputs/SKILL.md)，运行方法与范围限制见 [outputs/METHOD.md](outputs/METHOD.md)。

## 公开快照与提交包

本快照从提交 ZIP 的 `outputs/` 目录逐文件读取 21 个文本资源，并在仓库根目录、`outputs/`、`results/`、`skills/pathway-evidence/` 中提供相同字节的副本。另有本说明及 [publication.json](publication.json)，其中记录资源大小、SHA-256、Git blob 标识和实际 CLI 构建元数据。

提交 ZIP 的 SHA-256：

```text
61f0287a3e5ae60503b09af96ab4259ff549abdf8b019cb14eb7ee117368d90a
```

包内 `GITHUB_URL.txt` 指向该标签，第二行指定 `outputs/SKILL.md`。公开载荷不包含开发日志、原生模型对话或凭据文件。本次 CLI 构建记录为 `model=unknown`、`model_source=fallback`、`harness=harbor-lbg`、`harness_source=fallback`；这些字段不是模型身份推断、正式评分或附加分授予证明。

## 功能

- 由 Agent 根据实际科学材料撰写结构化机制图，再生成原生可编辑 SVG、PDF/PNG、实体表、关系表、编码表、证据和来源记录。
- 表达显式并行支路、反馈、修饰和跨区室中间状态；关系方向、实体类别及定量值必须有实际材料支持。
- 保留原输出契约、`case_id`、逐条引文、来源定位、版本及不确定性；缺失来源、导出失败和输入不完整分别记录。
- 源 SVG 文本编辑仅针对已存在的唯一 `text`/`tspan` 或单文本组，保留注释、无关图元和原始文件。

## 本轮定位修正

- 来源记录保留原声明路径和别名；精确声明引用、实际路径优先，basename/stem 仅用于唯一匹配。重名文件必须提供可消歧的路径。
- 唯一文件别名关联到已登记的文档，不再额外制造缺失来源。存在但文本为空的文件保持 `empty` 状态，不等同于文件缺失，也不表示材料已被阅读。
- CSV/TSV 的行列定位经过结构化验证。整数 `row` 按包含表头的 1 基逻辑记录编号，字符串 `row` 匹配首列唯一标识，`field` 要求唯一列名。选区外引文、错误行列、歧义或缺失列不再退回全文搜索后判为通过。
- `version`、`doi`、`citation`、`accession`、`role` 按唯一文档身份绑定，不向多个文件扩散，也不按列表顺序解决冲突。
- 非表格文本的额外 `row`/`field` 不解释为结构化位置；相关恢复记录明确保留该限制，不泛化为通用 JSON 或对象字段校验。

## 核验边界

封包前独立重放了 **141/141 项通过的合成控制**，包括 34 个直接引文定位控制、7 次完整 CLI 流程、源编辑、13 项不支持画刷负例、15 项圆角控制、缺失输入和资源约束。空 Markdown 与空白 PDF 的来源别名、版本绑定和完整流程另行验证。实际生成的完整图与源编辑后的 PNG 已直接检查。

这些结果只覆盖标记为合成的软件夹具，不是正式案例输出、生物学发现或官方分数。正式主评分和可能的 GitHub 附加分以平台返回为准，公开文件本身不证明已获奖分。

## 调用

依赖和示例说明见 [outputs/METHOD.md](outputs/METHOD.md)。在包含 `SKILL.md` 的作品目录中可运行随包合成示例：

```sh
python3 run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```

正式任务读取 `/input/case.json` 和 `/input/task.md`，由 Agent 依据实际材料撰写 `/app/work/graph.json`，最后将结果写入 `/app/output/`。可执行脚本不依赖外部模型服务、此 GitHub 仓库或联网推断。
