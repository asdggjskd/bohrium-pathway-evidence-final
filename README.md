# pathway-evidence：可追溯生物机制与通路图 Skill

本仓库保存 challenge-83d4f050 的本轮作品。`pathway-v13-metadata` 标签冻结本次快照。公开入口为 [outputs/SKILL.md](outputs/SKILL.md)，运行方法与范围限制见 [outputs/METHOD.md](outputs/METHOD.md)。

## 公开快照与提交包

本快照从提交 ZIP 的 `outputs/` 目录取得 22 个文本资源，并在仓库根目录、`outputs/`、`results/`、`skills/pathway-evidence/` 中提供相同字节的副本。另附 [publication.json](publication.json)，记录资源大小、SHA-256、Git blob 标识和实际 CLI 构建元数据。

提交 ZIP 的 SHA-256：

```text
b1bdeb726110d7f694ef702285667adb088b29dee881310c859fce00a946b981
```

包内 `GITHUB_URL.txt` 指向该标签，第二行指定 `outputs/SKILL.md`。公开载荷不包含开发日志、原生模型对话或凭据文件。本次 CLI 构建记录为 `model=unknown`、`model_source=fallback`、`harness=harbor-lbg`、`harness_source=fallback`；这些字段不是模型身份推断或正式评分、附加分授予证明。

## 功能与本轮限定修正

- 由 Agent 根据实际科学材料撰写结构化机制图，再生成原生可编辑 SVG、PDF/PNG、实体表、关系表、编码表、证据和来源记录。
- 保留原输出契约、`case_id`、逐条引文、来源定位、版本及不确定性；缺失来源、导出失败和输入不完整分别记录。
- 有真实输入的 `case_version` 直接保留，未提供版本时不推断；显式案例标识/版本覆盖与源元数据不一致时保留该值并给出失败检查，不静默改写，也不能标为完成。
- 非文件生物学 `aliases` 仅映射已有的 `graph.aliases` 对象，不把声明的数组或自由字符串强制转换；`entity_aliases_path`、`source_files_path` 解析到真实 sidecar，生物学同义名与交付文件别名不混用。
- 逐字段转发契约规范，支持平铺、`fields`、`properties`、字段列表及受支持的 JSON 字符串形式，不把对象或数组误改成文件路径。
- 文件字段只指向实际存在、非空且可定位的 SVG/PDF/PNG 或已识别 JSON sidecar；规范 envelope 类型不替换为字符串。
- 显式结构化 `filename`、`file_name`、`path`、`file` 可在实际输出目录内请求经过校验的字节相同副本；结果与验证别名在最终内容写入后刷新。通用 `provenance_path` 不以证据数组或虚构文件替代。
- 本轮没有纳入任何正式隐藏案例、预填机制、推断引文或自动全来源审核分支。

## 核验边界

v13 已完成 **143/143 项回归重放断言**和 **31/31 项版本/元数据/同义名专项断言**；五个源编辑预期通过，冻结源的哈希保持不变。八个 JSON 和九个 Python 文件通过解析/编译，22 个资源共 222913 字节，包内三个镜像与工作副本逐字节一致。

这些结果只覆盖明确标记为合成的软件夹具，不是正式案例输出、生物学发现或官方分数。没有据此推断 v12 的分数原因，也没有宣称已完整重跑旧版全部 141 项控制；写失败注入和全部旧输入构造路径尚未覆盖。正式主评分和可能的 GitHub 附加分以平台返回为准，公开文件本身不证明已获奖分。

## 调用与安装边界

依赖和示例说明见 [outputs/METHOD.md](outputs/METHOD.md)。在包含 `SKILL.md` 的作品目录中可运行随包合成示例：

```sh
python3 run.py --case examples/example_case.json --graph examples/example_graph.json --out /tmp/pathway-example --work-dir /tmp/pathway-work
```

正式任务读取 `/input/case.json` 和 `/input/task.md`，由 Agent 依据实际材料撰写 `/app/work/graph.json`，最后将结果写入 `/app/output/`。可执行脚本不依赖外部模型服务、此 GitHub 仓库或联网推断。此处为独立公开快照，不表示 Skill 已安装到用户全局目录，也不替代新会话发现验证。
