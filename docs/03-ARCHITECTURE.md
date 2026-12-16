# 系统边界

单实例 FastAPI 提供 REST 接口。Vue 使用短轮询，开发时经 Vite 代理，容器经 Nginx 转发。业务服务管理权限、事务、接管。Python 编排器负责检索、提示、模型和校验。

```mermaid
flowchart LR
 C[客户 Vue] -->|文本与消息ID| P[Nginx 或 Vite]
 A[客服 Vue] -->|接管或恢复| P
 P -->|REST| B[FastAPI]
 B -->|写消息和会话版本| D[(SQLite WAL)]
 D -->|同会话历史和知识| G[Python 编排]
 G -->|提示与资料| M[Mock 或 OpenAI 兼容模型]
 M -->|结构化回答| B
 B -->|条件写回复与采购信息| D
 B -->|增量消息与状态| P
 A -.->|后续知识更新| P
 B -.->|校验后写知识版本| D
```

仅部署一个后端进程。无需共享缓存，SQLite 数据目录挂载本地卷。虚线是计划能力。

## 当前代码边界

|模块|职责|
|---|---|
|main.py、contracts.py|身份校验、请求标识、HTTP 错误映射与响应白名单|
|domain.py|客服身份标识、会话状态及合法流转，不依赖 FastAPI|
|repository.py|按归属查询会话、增量读取消息、保存消息|
|service.py|消息去重、状态切换、读取采购上下文、条件写回。写事务仍包含部分 SQL|
|retrieval.py、prompt.py|采购信息提取、商品筛选和真实模型消息构建|
|ai.py、providers.py、settings.py|模型调用预算、错误分类、引用校验、独立 Provider 与环境配置|
|frontend/src/views、components|角色页面、登录页、共享布局和聊天消息流|
|frontend/src/composables、api.ts|增量轮询、会话切换、消息去重与 HTTP 凭证|
|db.py、migrations|连接、短事务、结构升级与独立数据导入|

接管和恢复均在事务中增加版本、清除当前请求并写系统消息。迟到的模型结果必须同时匹配原版本、原请求和 AI_ACTIVE。模型网关抛错或取消时也按同一条件释放占用。进程启动时清除遗留占用，因此此版本仅允许单 Worker。
