# 青屿 · 企业礼品采购客服

V0.5.0 待验收版。客户在线选款、追问和申请人工，客服在工作台查看采购摘要、接管回复和恢复 AI。前端 Vue 3 + Element Plus，后端 FastAPI + SQLAlchemy Core + SQLite。支持离线 Mock 和 DeepSeek 兼容接口。

## 本地启动

需要 Python 3.12、uv、Node 22 和 npm。以下 PowerShell 命令从仓库根目录执行。已有独立环境可按[环境说明](docs/00-ENVIRONMENT.md)直接使用其 python.exe。

```powershell
if (!(Test-Path .venv)) { uv venv .venv --python 3.12 }
$py = ".\.venv\Scripts\python.exe"
uv pip install --python $py -r backend/requirements-dev.txt
npm.cmd ci --prefix frontend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

在本地 .env 中填写 ADMIN_PASSWORD，账号默认 admin。示例配置 LLM_PROVIDER=mock，无需 API Key。已有 .env 不会被覆盖。首次运行自动升级结构并从 data/data.json 导入公司、12 款商品、12 条规则及 12 组 FAQ。升级已有库前先备份，详见[迁移说明](docs/04-DATABASE.md)。

```powershell
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

第二个终端在仓库根目录运行 `npm.cmd run dev --prefix frontend`。打开[客户聊天](http://localhost:5173/chat)、[客服工作台](http://localhost:5173/admin/conversations)和[接口文档](http://127.0.0.1:8000/docs)。

## 双端演示

1. 客户问“200 个带拉链的帆布袋有哪些颜色？”，检查 B203、米色、深蓝色。
2. 追问“改成 350 个，周五能到吗？”，查看交期核实提示以及客服端数量。
3. 客户点击转人工，客服接管。客户继续发消息，此时仅人工回复。客服点击恢复 AI 后，客户追问样品费用。
4. 新建会话，确认采购信息隔离。切回原会话查看完整历史。切换时未发送的文字按会话保留在页面内存里。
5. 客服点击「待处理」，输入 b203 查找待接管及待回复会话。人工期间客户修改数量后，查看采购信息变化。窄屏点击「详情」打开摘要。更多步骤见[分版本验收](docs/08-TEST-PLAN.md#v05-工作台验收)。

真实联调需要系统环境变量 DEEPSEEK_API_KEY。使用示例中的 DeepSeek 地址、模型和密钥映射，将 LLM_PROVIDER 改为 openai 后重启。会向供应商发送相关业务资料与对话并产生费用。离线模拟可将 MOCK_SCENARIO 设置为 timeout、empty、timeout_once 或 empty_once，恢复时改回 normal 并重启。

## 验证

```powershell
& $py -m pytest backend -q
& $py -m ruff check backend
npm.cmd run lint --prefix frontend
npm.cmd run build --prefix frontend
& $py -m backend.browser_test
```

最后一项需要本机 Chrome，使用 18081 和 15174 端口、临时数据库及 Mock。真实接口探测单独执行 `python -m backend.check_model`，仅在确认可外发样例数据和接受 API 费用时使用。

## 交付范围

原型只支持单 Worker，客服凭证存于进程内。客服可在 [Agent 配置](http://localhost:5173/admin/agent) 修改新会话身份，在 [业务资料](http://localhost:5173/admin/knowledge) 维护四类资料。当前支持商品比较、上轮指代、中文双字分词 BM25、规则路由及 FAQ 引用展开。见[检索对比实验](docs/12-RETRIEVAL-EXPERIMENT.md)。进入会话中心，点击右侧「本会话调用记录」设置一次性 Mock，或进入[模型诊断](http://localhost:5173/admin/calls)按请求追踪重试与降级。Docker 和公网部署留待后续版本。

[产品需求](docs/01-PRD.md) · [角色权限](docs/02-PAGES-AND-RBAC.md) · [系统架构](docs/03-ARCHITECTURE.md) · [接口契约](docs/05-API-CONTRACT.md) · [AI 设计](docs/06-AI-DESIGN.md) · [异常处理](docs/07-RELIABILITY.md) · [测试记录](docs/08-TEST-PLAN.md) · [迭代计划](docs/09-ROADMAP.md) · [工程约定](docs/10-CODING-STANDARDS.md)
