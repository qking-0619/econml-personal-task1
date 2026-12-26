# PROJECT_RULES.md　第一题　企业经营分析　项目规则

> 版本：v2（2026-12-27，经“规则理解核对”修订；修订记录见文末）
> 适用范围：本目录下的 Notebook 分析、脚本、另存结果与 HTML 报告。
> 使用方式：每次开始或恢复分析前，先读本文件；规则与题面冲突时以题面为准，并在 `process/迭代经验.md` 记录冲突与处理。

## 1. 工作目录与启动方式

- 工作目录固定为本文件所在目录 `第一题/`，所有路径均使用**相对路径**（`data/…`、`outputs/…`）。
- Notebook 必须从本目录启动（首个代码单元用 `assert DATA.is_dir()` 校验当前目录）。
- 运行环境：Python 3.11+，安装 `polars`、`pyarrow`、`fastexcel`、`openpyxl`、`matplotlib`、`nbformat`/`nbconvert`；Notebook 默认使用 `python3` 内核。

## 2. 目录结构与文件去向

| 路径 | 用途 | 读写 |
| --- | --- | --- |
| `data/` | 四份原始课程数据 | **只读，任何情况下不修改、不覆盖、不另存** |
| `第一题-企业经营分析.ipynb` | 主分析 Notebook（题面 + 代码 + 实际输出 + 文字作答） | 读写 |
| `PROJECT_RULES.md` | 本规则文件 | 读 |
| `scripts/build_notebook.py` | 由题面备份重建 Notebook 的脚本（不含任何输出） | 读写 |
| `scripts/make_report.py` | 由 `outputs/tables` 与 `outputs/figures` 生成独立 HTML 报告并自检 | 读 |
| `outputs/tables/*.csv` | 清洗表、企业年度表、指标表、覆盖与缺失、分布统计、算法对比、相邻年份对比、抽查、关键数字 | 写 |
| `outputs/figures/*.png` | 直方图、箱形图、折线图（matplotlib 保存） | 写 |
| `outputs/第一题-企业经营分析报告.html` | 独立 HTML 分析报告（图片以 base64 内嵌，不依赖外部资源） | 写 |
| `process/AI交互记录.md` | 与 AI 的交互、修改与检查记录（追加写） | 追加 |
| `process/迭代经验.md` | 踩坑、原因、修正方法与可复用经验（追加写） | 追加 |
| `process/规则理解核对.md` | 规则理解核对清单（8 问）与比对结果 | 追加 |
| `process/logs/` | 数据探查、重跑与报告核对的控制台日志 | 写 |
| `process/archive/` | 探索性草稿脚本与题面原件备份（仅留存，不参与运行） | 写 |

命名约定：`registry_clean.csv`、`profile_clean.csv`、`financial_batch_1_clean.csv`、`financial_batch_2_clean.csv`、`enterprise_year.csv`、`enterprise_metrics.csv`、`year_coverage_missing.csv`、`dist_stats_revenue.csv`、`dist_stats_profit_rate.csv`、`industry_profit_rate_compare.csv`、`adjacent_year_revenue_compare.csv`、`spot_check_reports.csv`、`key_numbers.json`、`key_numbers.csv`；图 `fig_revenue_hist.png`、`fig_revenue_box.png`、`fig_profit_rate_hist.png`、`fig_profit_rate_box.png`、`fig_adjacent_year_diff.png`。

## 3. 数据处理规则（R1—R12）

- **R1 读入**：一律按文本读入（CSV：`pl.read_csv(..., infer_schema_length=0, encoding="utf8")`；Excel：`pl.read_excel(..., sheet_name="data", infer_schema_length=0)`），第一行为列名。先输出前 10 行、行列数、字段类型、空值与空白文本数。
- **R2 文本整理**：NFKC 全角转半角 + 去除首尾空白；输出“规范化改动单元格数”。空单元、空白文本及 `--`、`NA`、`N/A`、`null`（不区分大小写）按缺失处理，**不填补**。
- **R3 类型**：`firm_id`、`report_id` 保持文本；`report_year` 转整数；日期转 `Date`；金额与 `employees` 转 `Float64`。转换后立即列出“非空但无法转换”的原值。
- **R4 数值符号**：去 `¥`、`￥` 与千分位逗号；括号负数 `(123)` 记 `-123`；无其他改写。
- **R5 金额单位（统一万元）**：`元`÷10 000，`万元`×1，`百万元`×100；单位缺失或无法确认时**五项金额全部记缺失**；换算后金额保留 6 位小数。
- **R6 取值约束**：`revenue`、`assets`、`liabilities` 不得为负；`employees` 须为非负整数；不符合者记缺失。`net_profit`、`equity` 允许为负。**亏损或收入高不构成删除理由。**
- **R7 会计恒等式**：在 R5、R6 之后，`assets`、`liabilities`、`equity` 三项均有值时，若 `|assets − liabilities − equity| > 0.03` 万元，列出记录并将该条三项金额记缺失。
- **R8 去重与键**：登记表按 `firm_id` 唯一；属性表按 `(firm_id, report_year)` 唯一；两表先展示完整重复再删完全一致重复行；若键不满足非空唯一则展示问题记录并 `assert` 停止关联。两批财报在各自清洗步**保留全部业务行**，第 3 小题上下拼接后再按**全部列完全一致**去重；`report_id` 必须唯一，`(firm_id, report_year)` 必须唯一；若去重后仍有同键多行，展示记录并核查，不得任取一行。
- **R9 连接**：以财报为左表，先按 `firm_id` 左连接登记表（取 `firm_name`、`established_date`、`exit_date`），再按 `(firm_id, report_year)` 左连接属性表（取 `industry`、`district`、`enterprise_type`）；未匹配保留财报行，加 `has_registry`、`has_profile` 标志列。每次连接核对行数不变（`assert`）。
- **R10 指标口径**（比率保留 6 位小数）：利润率 = 净利润 ÷ 营业收入（营业收入 > 0）；资产负债率 = 负债 ÷ 资产（资产 > 0）；人均营业收入 = 营业收入 ÷ 员工数（员工数 > 0，单位万元/人）；营业收入同比增长率 = 本年营业收入 ÷ **同一企业相邻上一年度**营业收入 − 1（上年营业收入 > 0，上年无报告即缺失）。
- **R11 统计口径**：分布统计只用非缺失记录；样本标准差 `ddof=1`；四分位数用线性插值（`interpolation="linear"`）。年度覆盖须区分“未匹配属性记录”与“已匹配但字段为空”。行业利润率对比只用“利润率有效且行业已知”的同一批企业，同时给出算术平均与汇总比率（Σ净利润 ÷ Σ营业收入）。相邻年份对比：全样本用当年全部收入非缺失企业；平衡样本只用两年收入均有值的共同企业。
- **R12 抽查回查**：按 `report_id` 回到原始文件（不经过清洗流程）读取原值与单位，再对照清洗后数值。

## 4. 结果检查方法（C1—C6）

- **C1 断言**：行数守恒、键唯一、`industry` 缺失 = 未匹配 + 已匹配但为空、指标 `assert` 复算一致等，直接写在单元格里，失败即中断。
- **C2 关键数字对照**：每步输出“清洗前后记录数”“缺失数”“异常数”，并与前一步输出互相印证（如报告数 6680 − 1655 = 5025）。
- **C3 抽查回查**：第 5 小题第三步对两份报告回查原始文件（R12）。
- **C4 从头重跑**：修改完成后用 `nbconvert --execute` 重启内核全量顺序执行，确认全部单元格无报错、输出与修改前一致，再保存 Notebook。
- **C5 HTML 对照**：`scripts/make_report.py` 只从 `outputs/tables` 与 `outputs/figures` 取数，运行后打印核对清单，逐项比对 HTML 中的数值、单位、结论与 Notebook 输出及 `key_numbers.json`；核对日志存 `process/logs/`。
- **C6 原件保护**：分析前后对 `data/` 做 MD5 校验（记录在 `process/logs/`），确认原始文件未被修改。

## 5. AI 交互、过程与迭代经验

- **交互记录**：`process/AI交互记录.md`，每次关键交互记录“时间 / 目标 / 提问或指令 / AI 建议 / 采纳与否及理由 / 核对结果”，追加写，不删改历史。
- **迭代经验**：`process/迭代经验.md`，格式为“现象 → 原因 → 处理 → 以后如何避免”，只记录有复用价值的问题（环境、API 差异、口径歧义、边界条件），不记录一次性报错。
- **规则核对**：开始分析前把本文件交给 AI 复述与核对（`process/规则理解核对.md`），发现歧义立即修订本文件并升版本号，修订说明写在第 6 节。

## 6. 修订记录

- v1 → v2（2026-12-27）：规则理解核对发现 3 处歧义并修订：① R5 明确“单位缺失或无法确认”包含空值与未知单位字符串，且只影响五项金额、不影响 `employees`；② R8 明确“同键多行”的处理为展示并停止，不允许排序后取首行；③ R10 明确同比必须使用相邻上一年度（`report_year − 1`），上年缺报告即缺失，不能用更早年度顶替。

## 7. 禁止事项

- 不修改 `data/` 中任何文件；不把 `data/` 提交到 Git 或上传 GitHub。
- 不手填、不编造运行输出；所有表格、数字、图必须来自实际执行。
- 不在未运行的情况下把代码输出写入 Markdown 作答；作答中的数字必须能在单元格输出或 `outputs/` 中找到。
- 不使用 Notebook 直接导出 HTML 充当分析报告。
