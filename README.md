# 交大新生校园探索

一个面向上海交通大学闵行校区本科新生的校园探索小游戏。玩家通过地图探索和 NPC 对话了解选课、校园卡、迎新、图书馆、校医院、医保和宿舍生活。

项目采用 TypeScript、Vite、Phaser 3、Python 和 FastAPI。模型使用 DeepSeek 的 OpenAI 兼容接口；选课社区、水源社区和学校公开资料均通过后端访问，密钥不会进入浏览器构建。

## 当前能力

- 标题、单页介绍、校门探索、WASD 或方向键移动、E 交谈、M 全图、Esc 菜单。
- 游戏内时钟从第一天 08:00 开始：走动 8×、站定 120×、对话 4×，暂停、全图和后台 0×。
- 对话分页、输入草稿、回答回看、来源面板、同角色未读恢复。
- 校门入校登记使用本地表单：选择称呼、学生/参观访客/教职工和学院；访客可从页面打开保卫处官网核对入校流程，修改和清除也都在本机完成。
- 新生第一天清单：通过完成校门登记、到访一餐和图书馆、查询课程及官方资料完成六项目标，暂停菜单可查看进度。
- 记忆检索：每条角色记忆记录时间轮次和重要性，按关键词、新近度与重要性综合排序后送入模型。
- 连接诊断：首次交谈前检查本地后端；页面残留而后端已关闭时显示明确启动/重试提示。
- SSE 流式对话：先显示资料检索状态，再分片显示已经校验的回答。
- DeepSeek 工具代理：除陈师傅外的六位 NPC 由模型决定人设、话题判断、闲聊/表白/情绪切换和工具选择；陈师傅的入校登记完全由本地表单处理，不调用模型。后端只提供固定、只读的校园数据与官网检索工具。
- 随机人设：每局第一次交谈时，模型为六位模型角色根据身份、当前日程和随机种子确定气质、说话习惯、个人牵挂与日常小仪式；同一局内保持不变，重开后可不同。陈师傅不生成模型台词。
- 角色生活：每位 NPC 有独立目标、人际关系、六至七段日程、固定活动地点和道路约束路线；跨地点时按道路掩码寻路，并将三帧走路精灵组合成连续步态。逻辑位置由游戏时间驱动，屏幕位置以受限速度跟随，避免瞬移和抽动。模型角色会结合游戏时间、当前位置、正在做的事、关系和记忆回应。
- 提示词分层：角色文件只描述身份、性格、说话方式和职责；话题切换、工具证据与安全边界由一份共享规则提供。校园规定不写进人物提示词，只从知识库工具读取。
- 首次接触模型角色时，招呼由模型结合当前日程生成；陈师傅则进入固定的本地入校登记。
- DeepSeek 自然总结：基于课程点评、水源讨论或官方资料生成回答，而不是直接拼接固定字段。
- 结构化证据结论：每条结论返回 `text` 和真实的 `evidence_ids`，后端拒绝不存在的证据编号。
- 证据支持守卫：结论必须与所引证据词面相关，数字、单位和对象需一起匹配，并拦截明显冲突的适用条件与否定要求。
- 官方知识库：12 个公开来源、28 条可追溯条目，覆盖迎新、图书馆、校园卡、校医院与医保、宿舍服务。
- 官网在线兜底：本地知识库未命中时，小布可自主选择 9 个学校官网站点，实时发现页面并读取正文；模型不能访问任意 URL。
- 六位模型角色的回答由 DeepSeek 生成；模型或数据服务连接失败时显示可重试提示。正式校园事实若未完成工具核对，服务端只返回不能给出具体结论的安全提示。

## NPC

| NPC | 功能 | 主要边界 |
| --- | --- | --- |
| 陈师傅 `gate_guard` | 本地入校登记、身份分流、访客入口和资料修改入口 | 不调用模型、不自由回答校规；访客和车辆按保卫处现行流程核对 |
| 小田 `senior_guide` | 学习与新生适应、课程/教师风评、水源社区搜索和校园生活经验 | 学生社区内容非官方；正式通知引导找小布，不提供未经依据的学分、毕业或选课政策 |
| 小雨 `roommate` | 情绪和生活适应、宿舍相处、官方宿舍维修/门禁/网络/服务信息 | 不推断具体楼栋分配和个人住宿政策 |
| 小孙 `library_assistant` | 图书馆使用经验、新生适应和日常聊天 | 具体开放时间、借阅与续借规则引导玩家找官方通知员小布 |
| 小布 `official_notice` | 专门核对校园卡、迎新、图书馆、校医院与医保、宿舍服务，并可按需在线检索学校官网 | 只依据后端核验或实时读取的官方页面回答；学生社区内容不作为官方通知 |
| 周阿姨 `canteen_staff` | 一餐口味、用餐高峰、生活观察和日常聊天 | 不发布食堂收费、营业时间或投诉政策 |
| 王师傅 `repair_worker` | 宿舍日常维修经验、安全排查和沟通建议 | 不发布报修入口、费用、时效、门禁、网络或用电规定 |

示例问题：

```text
帮我看看张跃辉老师在选课社区上的风评
查《高等数学》的评价
水源搜一下 校园卡丢了怎么办
新生报到需要带什么材料？
校园卡丢了怎么挂失、补办和充值？
校医院在哪里，大学生医保怎么就医结算？
宿舍维修、门禁和网络怎么处理？
图书馆可以借多久？
上海交通大学教务处的校历在哪里看？
宿舍空调怎么租赁？
```

## 系统结构

```text
前端对话
  -> 陈师傅本地登记 / DeepSeek Agent（读取模型角色的人设、关系、日程、位置、短期记忆与反思）
  -> 模型自主选择固定工具
  -> 选课 API / 水源 API / 官方知识库 / 学校官网
  -> 服务端证据校验
  -> DeepSeek 生成自然回答与结构化证据结论
  -> claims + sources + 回答状态
  -> SSE 分片返回前端
```

路由与证据边界的核心原则是：

- 陈师傅只走前端本地登记；不会把身份选择交给模型。除他之外的模型角色中，DeepSeek 决定是否查资料、查哪一个工具，以及小布应进入哪个已登记官网站点；不能绕过固定工具白名单。小田负责课程与水源，小布负责官方通知，小雨和小孙侧重生活聊天。
- 服务端工具决定“能查到什么”。
- 模型只负责“怎么自然表达”。
- 来源、适用范围、有效期和状态始终由后端维护。

## 官方知识库与官网在线检索

官方资料由 [build_official_knowledge.py](scripts/build_official_knowledge.py) 生成，当前包括：

| 来源 | 覆盖内容 |
| --- | --- |
| 上海交大迎新网 `welcome.sjtu.edu.cn` | 报到注册、jAccount、交我办清单、绿色通道、校园卡与银行卡、宿舍钥匙与代办用品 |
| 上海交大图书馆 `lib.sjtu.edu.cn` | 开放时间、借阅周期、续借、预约、馆藏布局、咨询与资源检索 |
| 上海交大网络信息中心 `net.sjtu.edu.cn` | 校园卡挂失、补办、充值、校园无线网和服务入口 |
| 交大家园网 `ourhome.sjtu.edu.cn` | 宿舍门卫、网络、维修、水电缴费和网络申请入口 |
| 上海交大校医院 `hospital.sjtu.edu.cn` | 闵行院区时间、医保参保缴费、就医结算、新生体检和医疗保障规则 |

结构化数据位于：

- [knowledge/sources.json](knowledge/sources.json)：来源、URL、发布时间、证据哈希和比较边界。
- [knowledge/entries.json](knowledge/entries.json)：主题、正文、适用范围、有效期、逐字引用和限制。
- [knowledge/evidence](knowledge/evidence)：公开页面或 PDF 提取文本的证据快照。
- [knowledge/README.md](knowledge/README.md)：知识库维护、审计和检索说明。

重建并导入知识库：

```powershell
backend/.venv/Scripts/python.exe -X utf8 scripts/build_official_knowledge.py --download
backend/.venv/Scripts/python.exe -X utf8 -m backend.knowledge import
```

已知边界：

- 官方页面变化后，需要重新构建并核对差异。
- `verified` 表示程序和逐字引用校验通过，`human_reviewed=false`，不声称学校人工审核。
- 2026 年入学资料有明确有效期，过期后不会继续作为当前规则返回。

本地知识库未命中时，小布还可以调用：

- `search_official_web`：根据问题自行选择一个已登记站点，搜索官网公开页面。
- `read_official_page`：继续读取搜索返回的结果编号对应页面，不能使用任意 URL。

当前接入 9 个站点：

| 站点 | 覆盖内容 |
| --- | --- |
| 上海交大主页 `www.sjtu.edu.cn` | 学校总览、新闻、院系和公共服务 |
| 迎新网 `welcome.sjtu.edu.cn` | 新生报到与入学准备 |
| 图书馆 `www.lib.sjtu.edu.cn` | 开放、借阅、续借、预约和馆藏 |
| 网络信息中心 `net.sjtu.edu.cn` | 校园卡、网络和信息化服务 |
| 家园网 `ourhome.sjtu.edu.cn` | 学生社区、宿舍、水电、网络申请和维修指引 |
| 校医院 `hospital.sjtu.edu.cn` | 门诊、体检和医保通知 |
| 教务处 `jwc.sjtu.edu.cn` | 学籍、教学、校历、考试和教务通知 |
| 学生事务 `affairs.sjtu.edu.cn` | 奖助、助学贷款和学生事务入口 |
| 保卫处 `bwc.sjtu.edu.cn` | 校园安全、门禁和保卫服务 |

官网读取只允许 HTTPS、指定主机和默认 443 端口；禁止跨站跳转、脚本执行、任意 URL、超大响应和非 HTML/文本文件。正文清洗后才会交给模型，来源 URL 由服务端生成。

## 课程与教师风评

课程查询支持两种模式：

1. 指定课程：`查《课程名》的评价`。
2. 指定教师：`帮我看看某位老师在选课社区上的风评`。

同名课程会先要求用户确认教师；教师查询会聚合最多 3 门高相关课程及有限点评，再由 DeepSeek 总结课程差异、共同评价、分歧和适用条件。

课程查询使用：

- 固定上游：`https://course.sjtu.plus`。
- 只读端点：课程搜索、课程详情、点评列表。
- 鉴权：后端 `Authorization: Bearer <COURSE_COMMUNITY_API_KEY>`。
- 缓存：5 分钟。
- 禁止重定向、任意 URL、身份接口和环境代理。

学生评价属于社区资料，不是官方规则，也不能保证给分或适合个人。

## 水源社区

小田支持显式水源搜索：

```text
水源搜一下 校园卡丢了怎么办
水源社区上 食堂怎么样
```

后端只访问固定端点：

```text
GET https://shuiyuan.sjtu.edu.cn/search.json?q=...
```

鉴权优先使用完整 Cookie 请求头；只配置 `_t` 时仍兼容：

```text
Cookie: <SHUIYUAN_COOKIE 完整请求头>
```

结果经过清洗、去重和数量限制后交给 DeepSeek 归纳。帖子内容是学生讨论，不代表学校官方规定。

## 回答状态与结构化证据

`POST /api/chat` 返回：

- `reply`：自然语言回答。
- `provider`：固定为 `openai_compatible`。
- `answer_type`：Agent 使用工具后为 `agent_answer`；纯聊天为 `null`。
- `answer_status`：`supported`（全部有依据）、`partial`（部分资料来自学生社区）或 `ungrounded`（普通交谈）。
- `grounded`：是否有当前有效依据。
- `sources`：来源链接、发布方、类型、适用范围和限制。
- `evidence_claims`：结构化结论列表。
- `expression_path`：服务端诊断信息，不属于角色台词。

`evidence_claims` 示例：

```json
{
  "evidence_claims": [
    {
      "text": "课程点评多次提到作业需要投入时间。",
      "evidence_ids": [
        "review-43381",
        "review-43585"
      ]
    }
  ]
}
```

后端会拒绝：

- 不存在的证据编号。
- 不在证据中出现的数字。
- Markdown 标题、表格或链接。
- 通过伪造来源、角色、状态或 `grounded` 绕过协议的回答。

## 流式输出

前端优先调用：

```text
POST /api/chat/stream
Content-Type: application/json
```

SSE 事件顺序：

```text
event: stage  -> 正在识别问题、检索和核对资料
event: delta  -> 分片发送已经通过验证的回答文本
event: done   -> 最终 JSON，包括 sources 和 evidence_claims
event: error  -> 可展示的错误信息
```

流式实现采用“先完成证据和回答校验，再分片发送”的策略，避免浏览器先显示最终会被判定为不合规的内容。

## 安装

要求：

- Node.js 20.19+ 或 22.12+
- Python 3.11+

在项目根目录执行：

```powershell
npm ci
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
```

macOS/Linux 将虚拟环境解释器路径改为 `backend/.venv/bin/python`。

## 配置

复制配置模板：

```powershell
Copy-Item backend/.env.example backend/.env
```

编辑 `backend/.env`：

| 配置项 | 用途 |
| --- | --- |
| `LLM_BASE_URL=https://api.deepseek.com/v1` | DeepSeek OpenAI 兼容接口基础地址 |
| `LLM_API_KEY` | DeepSeek API Key |
| `LLM_MODEL=deepseek-chat` | DeepSeek 模型名 |
| `COURSE_COMMUNITY_API_KEY` | `jc` 开头的选课社区后端 Key |
| `SHUIYUAN_COOKIE_T` | 水源社区 Cookie `_t` 的值，不带 `_t=` |
| `SHUIYUAN_COOKIE` | 可选；登录水源后的完整 `Cookie` 请求头，适合同时需要 `_t`、`_forum_session` 和 `keepalive` 的会话，优先级高于 `SHUIYUAN_COOKIE_T` |
| `KNOWLEDGE_DB` | 可选的自定义只读知识库路径 |

不要在浏览器变量 `VITE_*` 中放任何密钥。`backend/.env` 已被 Git 忽略。

## 启动

推荐 Windows 统一入口：

```powershell
powershell -ExecutionPolicy Bypass -NoProfile -File .\scripts\start_demo.ps1 -CheckOnly
powershell -ExecutionPolicy Bypass -NoProfile -File .\scripts\start_demo.ps1 -OpenBrowser
```

也可以直接运行：

```powershell
backend/.venv/Scripts/python.exe -X utf8 scripts/demo_launcher.py --open-browser
```

默认地址：

- 前端：http://127.0.0.1:4173/
- 后端：http://127.0.0.1:8000/
- 健康检查：http://127.0.0.1:8000/api/health

停止当前服务时，在启动终端按 Enter 或 Ctrl+C。不要关闭不属于本项目的端口进程。

## 开发模式

后端：

```powershell
backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

前端：

```powershell
npm run dev
```

Vite 将 `/api` 代理到 `http://127.0.0.1:8000`。

## API

### `GET /api/health`

返回后端状态和当前模型模式。

### `POST /api/chat`

请求字段：

```json
{
  "session_id": "session-id",
  "npc_id": "senior_guide",
  "message": "查《高等数学》的评价",
  "profile": {
    "nickname": "新同学",
    "major": "工科试验班",
    "interests": "摄影",
    "concern": "时间管理"
  },
  "request_id": "optional-idempotency-id"
}
```

相同失败请求应复用 `request_id`，避免重试产生重复对话。

### `POST /api/chat/stream`

请求体与 `/api/chat` 相同，返回 `text/event-stream`。

## 主要模块

| 路径 | 职责 |
| --- | --- |
| `src/game/`、`src/data/` | Phaser 地图、人物、碰撞和位置 |
| `src/ui.ts`、`src/dialogue.ts`、`src/panelViews.ts` | 游戏交互、对话分页、来源和流式预览 |
| `src/chat.ts` | 请求去重、SSE 解析、迟到响应隔离和协议校验 |
| `src/game/gameClock.ts`、`src/game/pathfinding.ts` | 游戏时钟倍率和基于碰撞地图的 NPC 寻路 |
| `src/data/npcRoutes.ts` | NPC 活动地点和地图坐标 |
| `backend/agent.py` | DeepSeek 工具调用、LLM 人设生成、工具白名单和证据校验 |
| `backend/official_web.py` | 9 个官网站点注册、页面发现、正文提取和受限官网读取 |
| `backend/evidence_guard.py` | 结论—证据支持、数字单位绑定、范围与否定冲突检查 |
| `backend/source_cards.py` | Agent 使用的课程/水源来源卡片 |
| `backend/agent_life.py`、`public/data/npc-life.json` | NPC 关系、日程、目标与当前生活状态 |
| `backend/chat.py` | 会话、LLM 人设、短期记忆、反思和重试缓存 |
| `backend/memory.py` | 角色记忆的时间、重要性和关键词综合检索 |
| `src/data/dayGoals.ts` | 新生第一天目标定义与完成状态 |
| `backend/course_client.py` | 选课社区只读访问、缓存和数据校验 |
| `backend/water_client.py` | 水源社区只读访问和结果清洗 |
| `backend/knowledge/` | SQLite 知识库、检索、范围过滤、审计和恢复 |
| `backend/providers.py` | DeepSeek OpenAI 兼容 Provider |
| `backend/models.py` | 请求、响应、来源和证据结论结构 |

## 测试

统一检查：

```powershell
npm run check
```

运行后会执行后端测试、证据守卫消融、前端回归测试、TypeScript 检查和正式构建。

单项示例：

```powershell
backend/.venv/Scripts/python.exe -m unittest backend.tests.test_agent -v
backend/.venv/Scripts/python.exe -m unittest backend.tests.test_community_clients -v
backend/.venv/Scripts/python.exe -m unittest backend.tests.test_stream -v
node --test scripts/test_chat.mjs
```

测试环境不读取个人 `.env`，并使用替身阻止外部网络请求。

可选的模型功能检查：

```powershell
backend/.venv/Scripts/python.exe -X utf8 scripts/evaluate_demo.py
```

## 进一步文档

- [本地运行指南](LOCAL_DEMO_GUIDE.md)
- [项目目录结构](docs/PROJECT_STRUCTURE.md)
- [知识库维护说明](knowledge/README.md)
- [素材与授权说明](ASSETS.md)
- [代码许可证](LICENSE)
