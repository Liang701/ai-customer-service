# 青屿 · 企业礼品采购客服

**V1.0.0 最终交付版。** 面向企业礼品采购场景的 AI 客服原型：客户在线选款、追问采购规则和转人工；客服可以维护 Agent 配置与业务资料，查看会话与采购明细，接管回复并交回 AI。前端 Vue 3 + Element Plus，后端 FastAPI + SQLAlchemy Core + SQLite，支持离线 Mock 和 DeepSeek 等 OpenAI 兼容接口。

## 快速开始（Docker）

需要 Docker Engine、Docker Compose 插件，并能够访问 Docker Hub、npm 与 pip 源。仓库根目录执行：

```bash
cp .env.example .env
# 编辑 .env：至少设置 ADMIN_PASSWORD；真实模型时设置 LLM_PROVIDER=openai 并填写 LLM_API_KEY
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8080/health/live
```

打开 [客户聊天](http://localhost:8080/chat)、[客服工作台](http://localhost:8080/admin/conversations) 和 [接口文档](http://localhost:8080/docs)。默认对外端口是 `APP_PORT=8080`，可在 `.env` 中修改。客服账号由 `ADMIN_USERNAME` 指定（默认 `admin`），密码由 `ADMIN_PASSWORD` 指定。首次启动自动升级结构并从 `data/data.json` 导入业务资料。

服务器上线、更新、备份、日志和运行边界见 [Docker 部署说明](docs/13-DEPLOYMENT.md)。**部署由使用者执行，仓库只提供可构建的运行配置；不要把 `.env` 或密钥提交到 Git。**

## 本地开发启动

需要 Python 3.12、uv、Node 22 和 npm。以下提示符命令从仓库根目录执行：

```powershell
if (!(Test-Path .venv)) { uv venv .venv --python 3.12 }
$py = ".\.venv\Scripts\python.exe"
uv pip install --python $py -r backend/requirements-dev.txt
npm.cmd ci --prefix frontend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

第二个终端执行 `npm.cmd run dev --prefix frontend`，然后打开 [客户聊天](http://localhost:5173/chat)、[客服工作台](http://localhost:5173/admin/conversations) 和 [接口文档](http://127.0.0.1:8000/docs)。已有独立环境可参考[环境说明](docs/00-ENVIRONMENT.md)。离线演示使用 `LLM_PROVIDER=mock`，无需 API Key。真实模型联调设置 `LLM_PROVIDER=openai`、模型地址与密钥；修改配置后重启服务。

## 业务演示

1. 客户问“200 个带拉链的帆布袋有哪些颜色？”，核对 B203、米色、深蓝色；追问“改成 350 个，周五能到吗？”，核对款式保留、数量更新及交期人工核实提示。
2. 客户说“C101 白色 48 个，C102 薄荷绿 72 个”，再问“可以把 C101 的一半换成深蓝色吗”。第一次只给出待确认方案，回复“确认”或点击“确认”后采购明细变为 C101 白色 24 个、深蓝色 24 个，总数不变。
3. 客户点击“转人工”，客服在会话中心接管、回复并恢复 AI；客户继续发送消息时只有人工回复，恢复后由 AI 接着处理。
4. 在“Agent 配置”修改名称、欢迎语或回复前缀后新建会话验证；在“业务资料”新增、编辑、停用或删除商品、规则和 FAQ，下一轮咨询即按最新有效资料回答。
5. 在“模型诊断”或会话右侧“本会话调用记录”设置一次性 Mock 场景，可重复演示超时、空响应和首次异常后重试恢复。调用日志只记录请求标识、次数、耗时、场景和结果。

## 验证

```powershell
& $py -m pytest backend -q
& $py -m ruff check backend
& $py -m ruff format --check backend
npm.cmd run lint --prefix frontend
npm.cmd run build --prefix frontend
& $py -m backend.browser_test
```

当前基线：**后端 114 项测试、Chrome 17 项测试通过，Ruff、ESLint 和前端生产构建通过**。自动化浏览器和异常测试使用隔离的临时数据库与 Mock，不会产生真实模型费用；真实 DeepSeek 使用需在本地 `.env` 或系统环境变量中配置密钥。

## 交付文档

| 类型 | 文档 |
|---|---|
| 产品需求 | [需求基线](docs/01-PRD.md) · [页面与权限](docs/02-PAGES-AND-RBAC.md) |
| 开发文档 | [系统边界与架构图](docs/03-ARCHITECTURE.md) · [数据库与 ER 图](docs/04-DATABASE.md) · [HTTP 契约](docs/05-API-CONTRACT.md) · [AI 回答策略](docs/06-AI-DESIGN.md) · [故障边界与恢复](docs/07-RELIABILITY.md) · [工程约定](docs/10-CODING-STANDARDS.md) · [V0.2 设计](docs/11-V0.2-DESIGN.md) |
| 两项技术实验 | [检索对比实验](docs/12-RETRIEVAL-EXPERIMENT.md) · [并发接管竞态实验](docs/07-RELIABILITY.md#并发实验) |
| 两类异常与恢复日志 | [超时、空响应的复现、处理与恢复](docs/07-RELIABILITY.md#v04-可重复演示) · [验收与回归记录](docs/08-TEST-PLAN.md) |
| 部署 | [Docker Compose 部署](docs/13-DEPLOYMENT.md) |
| 版本与过程 | [版本记录](CHANGELOG.md) · [发布计划](docs/09-ROADMAP.md) |

交付仓库链接：https://github.com/Liang701/ai-customer-service 。原始需求 Word 文件只保留在本地，不提交到仓库；`data/data.json` 为原始业务资料，初始化后不修改。密钥、数据库、虚拟环境和构建产物均被 `.gitignore` 排除。

## 已知限制

- 单机原型只允许一个 `api` 容器、一个 Uvicorn Worker；客服登录态、访客消息限流、模型并发信号量和每日调用额度保存在进程内存中，不适合横向扩容。
- SQLite 是单文件数据库，适合当前原型；多容器同时写入同一数据文件不在支持范围内。
- 访客限流按访客凭证计算，重新注册访客可获得新凭证；登录接口也没有失败次数节流，公网运营前需要代理层限速和访问控制。Docker 默认只提供 HTTP，公共访问建议在外层配置 HTTPS。
- 采购解析由规则和模型协作完成，已覆盖数量、追加、替换、颜色拆分、多款颜色选择、箱数换算、待确认与取消等常见路径；无法可靠结构化的复杂表达会先澄清或拒绝“已修改”声明，不会在明细未变更时声称已经落库。
- 真实模型的自然语言效果依赖所配置的供应商和密钥；Mock 用于稳定演示与自动化测试，不等同于真实模型质量。Docker 首次构建需要服务器能拉取基础镜像和依赖。
