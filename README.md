# pathway-evidence：可追溯生物机制与通路图 Skill

本仓库保存 challenge-83d4f050 的本轮作品源码。`pathway-v10-fidelity` 标签冻结本次快照。公开入口为 [outputs/SKILL.md](outputs/SKILL.md)，方法与限制见 [outputs/METHOD.md](outputs/METHOD.md)。

## 公开内容与提交包的对应关系

本次快照从提交 ZIP 的 `outputs/` 目录逐文件读取 21 个文本资源，并在仓库根目录、`outputs/`、`results/`、`skills/pathway-evidence/` 中提供相同字节的副本。另有本说明及 [publication.json](publication.json)，其中记录资源大小、SHA-256、Git blob 标识和实际 CLI 构建元数据。

提交 ZIP 的 SHA-256：

```text
67bb4a680f58d92625889fe10e1acb3172224a2cb26d8d7fac567d13f990c617
```

包内 `GITHUB_URL.txt` 指向这一标签，第二行指定 `outputs/SKILL.md`。公开载荷不包含开发日志、原生模型对话或凭据文件。构建元数据不是正式评分结果，也不代表已获得 GitHub 附加分。

## 功能与本轮修订

- 根据任务提供的科学材料形成可追溯的实体、关系、图例和图文输出；保留原始标识、引文、来源定位及不确定性。
- 表达显式并行支路、反馈、修饰和跨区室中间状态；不自动猜测实体类别或机制方向。
- 输出分层原生 SVG、真实 PDF/PNG、实体表、关系表、编码表、证据、来源版本和修改记录。
- 源 SVG 文本编辑只能指向已存在的唯一 `text`/`tspan`，或恰好包含一个可编辑 `text` 后代的组。替换选定文本域的实际内容，保留注释、无关图元和来源文件；无文本、多个候选文本和 `null` 替换值明确失败。
- `pdf_preview` 映射到真实 PDF。PDF/PNG 缺失时保留来源及已完成的文本修改，使用结构化缺失信息，不报告虚假完成状态。
- PyMuPDF 仅在内存转换副本上展开可忠实转换的虚线、解析明确等同实色的单停止线性渐变，并规范超过 SVG 有效半径的圆角。多停止渐变、链接渐变、未解析的 CSS 画刷等情形不由此后端近似处理；若没有可用替代渲染器，导出状态如实失败。

正式任务的科学判断仍以实际输入和逐条来源为限。本地运行不依赖外部模型服务或此 GitHub 仓库。

## 本地核验

当前工作副本的复合文本和单文本组编辑均生成可读标签；纯矢量组、多文本组和 `null` 替换不会误报修改成功。3 项导出正例、15 项圆角边界控制及 13 项不支持画刷条件均已验证。生成例包含 8 个实体、8 条关系和五种关系类型；原生 SVG 保持原图元，导出的 PDF 为 `%PDF-1.7`，PNG 文件头有效，已实际检查最终画面与图例。缺失 `case.json` 返回 `blocked`，不生成占位图。

这些测试使用标记为合成输入的样例，不代替科学判读，也不代表正式案例输出或实测评分。正式测试结果以平台返回为准。

## 调用

运行依赖和说明见 [outputs/METHOD.md](outputs/METHOD.md)。在包含 `SKILL.md` 的作品目录中可运行合成示例：

```powershell
python run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```

正式任务读取 `/input/case.json` 和 `/input/task.md`，将实际结果写入 `/app/output/`。所有原始输出契约字段和 `case_id` 必须保留；来源不充分、缺失输入和运行失败分别记录，不输出伪造完成结果。
