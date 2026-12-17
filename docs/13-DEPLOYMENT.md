# Docker 部署

本项目提供单机 Docker Compose 运行方式。`web` 容器使用 Nginx 托管前端构建产物，并将 `/api/`、`/health/`、`/docs`、`/docs-assets/`、`/openapi.json` 转发到内部 `api` 容器；`api` 容器运行 FastAPI 单 Worker，SQLite 数据保存在 `yiwu_data` 持久化卷中。

```mermaid
flowchart LR
    B[浏览器] -->|HTTP 80 / 配置端口| W[web · Nginx]
    W -->|Vue 静态文件| W
    W -->|/api/、/health/、/docs| A[api · FastAPI 单 Worker]
    A -->|读写| V[(yiwu_data · SQLite)]
    A -->|可选 HTTPS 请求| L[模型接口 / Mock]
```

## 首次部署

服务器需要 Linux、Docker Engine 和 Docker Compose 插件，并能访问 Docker Hub、npm 与 pip 源。仓库根目录执行：

> 仓库为私有仓库时，服务器需要先配置 GitHub 访问令牌、SSH Deploy Key 或其他只读凭据；不要将令牌或密钥写入代码。

```bash
git clone https://github.com/Liang701/ai-customer-service.git
cd ai-customer-service
cp .env.example .env
```

编辑服务器上的 `.env`。至少修改管理员密码；使用真实模型时，直接填写服务端密钥，不要把密钥提交到 Git：

```dotenv
ADMIN_USERNAME=admin
ADMIN_PASSWORD=替换为强密码
LLM_PROVIDER=openai
LLM_MODEL=deepseek-flash
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-替换为真实密钥
APP_PORT=8080
```

离线验收可以保持 `LLM_PROVIDER=mock`，不填密钥。若服务器可免密或已配置访问令牌，执行：

```bash
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8080/health/live
```

浏览器访问 `http://服务器IP:端口/chat`、`/admin/login` 和 `/docs`。需要在云厂商安全组或主机防火墙放行 `APP_PORT`。80 端口空闲时可把 `APP_PORT` 设为 `80`。部署在本机或内网且需 HTTPS 时，在外层再加 Nginx 或 Caddy 终止 TLS 即可。

## 更新、日志和备份

```bash
git pull --ff-only
docker compose up -d --build
docker compose logs -f api web
docker compose down
```

`docker compose down` 不会删除 `yiwu_data` 卷；`docker compose down -v` 会删除业务数据。备份时在运行中的容器内使用 SQLite 备份 API，再复制到宿主机：

```bash
docker compose exec -T api python -c "import sqlite3; s=sqlite3.connect('/app/var/app.db'); d=sqlite3.connect('/app/var/app.db.bak'); s.backup(d); d.close(); s.close()"
docker compose cp api:/app/var/app.db.bak ./app-backup.db
```

升级前先备份。回退应用镜像到旧版本前，也要确认数据库结构是否兼容；本项目启动时会自动执行 Alembic 迁移。

## 运行边界

- 只运行一个 `api` 容器、一个 Uvicorn Worker。客服登录会话、访客每分钟频率限制、模型并发信号量和每日调用额度都在进程内存中；横向扩容多个 API 实例会破坏这些约束。
- SQLite 使用单个数据库文件，适合当前原型和单实例演示；不要把多个 API 容器同时写入同一个卷。
- `.env` 不进入镜像，`.dockerignore` 已排除密钥、数据库和原始题面；请在服务器上限制 `.env` 的文件权限（如 `chmod 600 .env`）。
- 当前部署使用 HTTP 配置；公共网络访问时建议在外层配置 HTTPS，否则管理员密码和会话凭证会以明文传输。
- 访客限流按访客凭证计算，可绕过：重新注册访客即可获得新凭证；公开运营前应在代理层增加 IP 限速和登录节流。这是当前原型的已知限制。
