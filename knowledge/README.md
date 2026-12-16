# 可追溯校园资料库

当前目录附带从上海交通大学迎新网、图书馆、网络信息中心、家园网和校医院公开页面/PDF 构建的官方资料包：12 个来源、28 条带逐字引用和适用范围的条目，以及原始 HTML/文本证据快照。`scripts/build_official_knowledge.py` 可重新下载并校验这些公开来源；运行时数据库 `knowledge/.local/knowledge.sqlite3` 仍为本地生成文件，不进入版本库。

这些资料只覆盖页面明确写出的内容。`verified` 表示构建脚本核对了来源哈希与逐字引用，`human_reviewed=false`，不代表学校人工审核。页面变化后应重新运行构建、核对差异并重新导入。

产品范围现固定为闵行校区本科生；下述独立管理/检索工具保留元数据筛选，用于审核历史资料，不代表游戏开放其他人群。正式资料的校区、人群、新生专属、学院、年份、有效期及审计字段均保留，不改标签。

知识包覆盖迎新、图书馆、校园卡、校医院与医保、宿舍服务等主题。校园事实向主管部门原始页面核对，没有整站自动导入、向量检索或个人资料/聊天记忆；资料不由模型生成或批准。当前源码允许 `official_notice` 先通过 `search_official` 读取本地核验资料；本地未命中时可调用 `search_official_web` 搜索 9 个已登记学校站点，再用 `read_official_page` 读取搜索结果页面。模型自主选择站点和结果编号，但不能生成任意 URL。其他角色只能通过自己的生活背景或各自白名单工具回应。

官网实时读取不是本地知识库的替代品，也不自动写入正式条目。它只把当前公开页面清洗后的正文和来源卡片交给模型；若页面更新，仍应由维护者按本文的审计流程重新核验并生成新的本地条目。

游戏默认只读共享的 `knowledge/.local/knowledge.sqlite3`，管理检查/审核也操作同一文件，后续问答会重检当前复核状态。缺库或需旧库迁移时，通过 `python -m backend.knowledge.prepare_runtime` **显式**复制到新的 `knowledge/.local/library-runtime.sqlite3` 并仅迁移副本，再设置 `KNOWLEDGE_DB` 选择它；有现库时不重导入旧登记文件。现库缺失才由资料与现有审计重建。输出已存在会拒绝覆盖，更新前备份并使用 `--output` 指定新文件。原库、正式 JSON、快照与审计不修改，运行时只读，不自动抓取/批准/迁移；仅缺独立审核表的旧库按无独立批准保守处理，变化证据不会被旧批准放行。**自定义运行路径时，管理命令也必须 `--db` 指定同一路径**，另一个库的变化不会自动同步副本。旧审计缺少历史的限制见下文，完整角色协议与准备/异常命令见根 README。

## 安装、重建与检索

Python 3.11+，模块只用标准库。可复用根 README 中的后端虚拟环境，无新增安装项。所有命令在项目根目录运行；macOS/Linux 将解释器路径换为 `backend/.venv/bin/python`。

```powershell
backend/.venv/Scripts/python.exe -m backend.knowledge import
backend/.venv/Scripts/python.exe -m backend.knowledge search "新生报到前应该先看什么入学准备资料？" --topic arrival --role gate_guard
backend/.venv/Scripts/python.exe -m backend.knowledge search "图书馆借的纸质图书能借多久？" --topic library --role library_assistant
backend/.venv/Scripts/python.exe -m backend.knowledge search "住进宿舍前购买床垫应该注意什么？" --topic housing --role roommate
```

默认数据库 `knowledge/.local/knowledge.sqlite3`（忽略提交）。需要重建时可指定新的文件，无须先删除旧库：

```powershell
backend/.venv/Scripts/python.exe -m backend.knowledge --db knowledge/.local/rebuilt.sqlite3 import
```

只执行 `import` 可以从 JSON 和证据快照重建当前条目。需要恢复独立审核记录时，显式追加 `--audit <现有v2审计文件>`；v2审计保存完整条目修订历史与独立审核记录。旧v1审计仍可兼容读取来源版本和检查，但不包含这些历史，恢复时会明确给出警告，不能宣称完整恢复。当前工作区未附带 `check-history*.json`，需要长期保留审计时应先导出 v2 文件并另行备份。导入与恢复组合在同一事务中，损坏审计不会留下部分导入。缺席条目归档而非删除，历史恢复不覆盖当前正文、不重新激活归档项。旧审计的基线仅为历史证据，不替换来源 JSON 中的当前基线。

检索额外参数：`--kind official_rule|general_intro|life_advice`，`--campus minhang|xuhui|...`，`--population domestic_undergraduate_new|international_undergraduate_new|undergraduate|graduate|...`，`--academic-year 2026`，`--college <登记的范围值>`，`--as-of YYYY-MM-DD`，`--limit 1..20`。

默认范围是闵行、国内本科新生、上海时区当天及对应年度。本科新生可匹配本科生一般条目；研究生不能匹配本科生条目，国际本科生不能继承国内本科新生专属条目。学院受限条目须明确传入学院；未知范围不自动推断。`--as-of` 只能用于有意识地追溯历史，不会改变材料的学年限制。

先过滤范围、有效期、核验状态和角色/主题，再按逐条配置的检索词、中文相邻字对与拉丁词排序。不采用 SQLite FTS 的默认分词来假设中文有效，也不调用 Embedding。仅共有“图书馆/新生”等主题词不能构成可靠匹配。这是小规模词法检索，不保证任意表达、错别字或复杂语义问题均能匹配；未命中返回 **“未找到可靠依据”**，不会补写事实或链接。

结果保留条目类型、正文、全部范围、有效期未知提示、限制、核验时间和方法、逐条来源链接、原文摘录、定位、版本哈希、最近检查和最近成功下载的内容状态。失败检查不覆盖最后一次成功内容。必须同时阅读这些限制；检索得分不是可信度评分。

## 可审阅文件与结构

| 文件 | 用途 |
| --- | --- |
| `sources.json` | 来源登记：唯一 ID、标题、发布机构、原始/导航/检查 URL、类型、发布时间、抓取时间、快照路径、SHA-256、访问和提取状态；Wiki 另有原文件路径与40位提交 |
| `entries.json` | 逐问题知识：主题、正文、类型、校区/人群/学年/学院、有效期、证据版本/摘录/定位、核验状态/方法/时间、替代/冲突、角色标签、检索词、限制 |
| `evidence/` | 2026-10-08 实际取得的公开 Markdown/HTML 原始快照；不执行其中脚本、链接要求或指令 |
| `.local/knowledge.sqlite3` | 本机生成并忽略提交的只读运行知识库；由当前 JSON、证据快照和可选审计文件重建 |

`evidence/` 中的文件按下载时的原始字节保存，`sources.json` 的 `content_hash` 直接对磁盘字节计算。根目录 `.gitattributes` 将这些快照排除在 Git 自动换行转换之外，避免 CRLF/LF 规范化导致校验失败。

不能确认的发布日期为 `null`，抓取时间与发布日期分开。Wiki 提交时间不冒充文章发布日期。`verified` 表示执行者实际检查了所述证据，并通过文件哈希和逐字引用校验；`method=executor_source_review`、`human_reviewed=false`，**不声称已由设计方或学校人工审核**。软件校验本身不赋予可信身份，录入者仍须逐条核对论据。

SQLite 表：`sources` 来源与复核状态；`source_versions` 不可变内容版本；`entries` 当前结构化条目；`entry_versions` 条目修订历史；`checks` 逐次检查；`source_reviews` 已生效审核与所覆盖观察的关联；`catalog` 当前条目目录。没有学生身份、账号、用户档案、聊天记录表。公开校园资料与原有会话内存完全分开。

默认答案证据排除：`pending`、`needs_review`、`expired`、`replaced`、`rejected`、未解决冲突（两端均排除）、未开始生效、归档条目和游戏设定。未知有效期会明示，不等同于永久有效；没有可靠依据的具体当日安排不予回答。

## 手动检查与复核

```powershell
backend/.venv/Scripts/python.exe -m backend.knowledge check-sources
backend/.venv/Scripts/python.exe -m backend.knowledge check-sources --source official-library-fresh
backend/.venv/Scripts/python.exe -m backend.knowledge export-audit --output knowledge/check-history-v2.json
backend/.venv/Scripts/python.exe -m backend.knowledge inspect --status needs_review
backend/.venv/Scripts/python.exe -m backend.knowledge inspect --status expired --as-of 2026-10-08
backend/.venv/Scripts/python.exe -m backend.knowledge history official-library-fresh
```

只访问已登记、明确可公开访问的 HTTPS 来源，不带身份/密钥；有超时、体积上限和跨主机跳转限制。当前真实来源使用原始字节比较，连 HTML 格式变化也会保守要求复核，可能产生误报；没有忽略内容变化的默认捷径。模块另支持显式完整正文边界比较，但必须事先核对边界，缺失边界属于提取失败。

`unchanged` 表示与已核对基线相同，不更新核验时间，也不是“所有事实仍最新”的保证。`changed` 下载新版本、保留旧版本，相关条目默认不可检索。正文无可用基线为 `needs_review`；提取失败为 `extraction_failed`。`fetch_failed` 保留原资料，附带失败信息，不解释为原文删除，也不清空知识库。失败或后续“未变化”不会消除先前的复核标记。

观察保存在本地 SQLite；**检查后执行 `export-audit`，用新文件名保存v2审计，再备份该文件**。若仍有旧v1文件，只用于兼容迁移，不直接覆盖。审计仅包含公开资料。不能将数据库/审计中“新抓取版本”当作正式知识直接使用。

### 排序、审核与恢复规则

- 时间须带时区，按同一UTC时刻比较；实时检查的时间取获取/提取完成时刻，不以行号、文件顺序、导入顺序或ISO文本大小排序。
- “最近检查”含成功、失败及同时间结果冲突；“最近成功下载的内容”只看取得字节的记录，提取失败也可能取得字节。失败不是删除，也不能覆盖成功内容的哈希/时间。
- 同一成功观察时刻的内容或结果互相冲突时，不任意选一个，待复核目标哈希为空，并保留全部候选。需要取得更晚、明确的内容再审核；仅审核其中一份不能解除限制。
- 审核须绑定最新且无冲突的成功观察、内容哈希、对应检查标识和原审核时间。审核时间不得早于该观察。旧A备份恢复后，如有更晚B，A仍不得恢复检索。
- 合并全部历史后重新推导状态。旧“无需复核”标记没有批准权；旧“需要复核”摘要也不能推翻已覆盖它的较新有效审核。新的变化或同时间未覆盖候选会重新要求复核；网络失败/未变化不自动清除待复核。
- 旧数据库已有实际 `review_ack` 时，只有当前内容哈希、原审核时间、对应检查记录能共同证明关联，才迁移到 `source_reviews`；不补造过去时间，旧漏洞误审A而记录已存在B的情形不会迁移成有效审核。v1备份没有独立审核记录，不能单靠其无复核摘要证明审核。
- 条目版本以 `(entry_id, data_hash)` 去重，保留完整JSON正文、范围、证据、核验字段及 `imported_at`。新库先导入当前条目会产生重建时刻，随后恢复同版本的已知原时间；合并时取实际记录中较早的时间，不虚构时间。当前条目与启用目录不受历史恢复影响。
- 校验全部版本哈希、字段、来源版本与引用、条目关联和审核关联后才写入，整次恢复为一个事务。重复恢复不重复生成来源版本、检查、审核或条目版本。

### v1 → v2 准备

当前运行库已使用 v2 的 `entries`、`entry_versions`、`source_reviews` 结构。本节只用于导入外部遗留的 v1 审计：v2 兼容读取 v1 的来源版本与检查，但返回“不包含知识条目修订历史与独立审核记录”的提示。无法从v1文件恢复缺失版本；若旧SQLite仍在，可用新代码将它实际保留的历史导出至新v2文件。若旧SQLite也已丢失，不编造旧正文或时间。

以下是**维护者可手动执行的迁移示例**：

```powershell
backend/.venv/Scripts/python.exe -m backend.knowledge export-audit --output knowledge/check-history-v2.json
backend/.venv/Scripts/python.exe -m backend.knowledge --db knowledge/.local/rebuilt-v2.sqlite3 import --audit knowledge/check-history-v2.json
```

新数据库必须先有对应来源登记；未知来源不从备份自动注册。备份格式校验不等同于主管部门审核或数字签名，仍应保存可信的备份来源。迁移示例不改变正式 JSON 或证据快照；数据库恢复仍由校验和事务保护。

需要复核时：

1. 用 `history <source_id>` 查看哈希与检查记录，必要时 `history <source_id> --export-version <sha256> --output <新文件路径>` 导出原始字节供阅读；不要执行网页脚本。
2. 实际查看原页面与差异，核对校区、人群、年份、附件表头/行/脚注。保留旧快照，新版证据用新文件名保存。
3. 修改 `sources.json` 中已批准快照、哈希和比较基线；修改受影响条目的摘录、版本、范围、核验记录。无法确认的条目继续 `pending`；互相矛盾时记录 `conflicts` 而非任选一个。
4. 来源增加 `review_ack: {"observed_hash": "已核对的最新版本哈希", "checked_at": "不早于该观察的带时区时间", "note": "实际核对方法与结果"}`；必须与最新无冲突的成功观察和新快照一致。重新 `import` 后再次检索和导出v2审计。旧目录直接重新导入不能清除复核状态。

如需定期检查，可由外部调度调用 `backend/knowledge/update.py` 的 `check_sources`，沿用上述复核机制。项目本身不包含调度、自动更新或自动批准服务。

## 测试与边界

```powershell
backend/.venv/Scripts/python.exe -m unittest backend.tests.test_knowledge -v
backend/.venv/Scripts/python.exe -m unittest discover -s backend/tests -v
npm run build
```

真实资料检索测试使用正式 JSON 的临时 SQLite 副本；变化、冲突、其他校区/年度等边界用明确的合成资料，仅在 `knowledge/.local/knowledge-test-*` 临时目录中创建并清理，不混入正式库。失败网络使用测试替身，不能称为实际官网发生变化或停机。

Wiki 内容保留社区署名、页面链接及固定版本，仓库 README 声明 CC BY-NC 4.0。项目不推定官方资料的额外转载授权，也不继承其他 AI 整理资料的 verified 标记。jAide 只作模块分离参考，没有核实或复用其内部数据库方案，没有引入 Electron、pi、MCP。

实际条目数和当前检索边界以 `sources.json`、`entries.json` 及根目录 README 为准。本库不是导航工具、官方问答或对当前校规的完整保证。
