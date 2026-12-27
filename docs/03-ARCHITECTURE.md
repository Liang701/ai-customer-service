# 系统边界

当前交付为本地单实例。Vue 经 Vite 代理访问 FastAPI，短轮询读取消息与状态。容器和 Nginx 留待部署阶段。

```mermaid
flowchart LR
 C[客户 Vue] -->|消息与访客凭证| P[Vite 代理]
 A[客服 Vue] -->|客服凭证与接管、回复或恢复指令| P
 P -->|REST| B[FastAPI 身份校验]
 B -->|会话归属与消息去重| S[会话服务]
 S -->|写客户或人工消息、状态与请求版本| D[(SQLite WAL)]
 D -->|本会话历史、采购信息、当前有效资料| R[本地检索与采购信息提取]
 R -->|人工期间仅更新采购摘要| D
 R -->|AI 状态且请求仍有效| G[模型网关]
 G -->|按请求选择| M[本地 Mock]
 G -->|提示与资料| L[兼容模型接口]
 M -->|结构化回答| G
 L -->|结构化回答| G
 G -->|脱敏尝试记录| D
 G -->|通过校验的回复或降级提示| S
 S -->|条件写回复与处理结果| D
 A -->|Agent 配置、业务资料和预期版本| P
 B -->|客服鉴权| K[资料管理与引用校验]
 K -->|写新版本并核对 FAQ 依赖| D
 B -->|模拟设置和日志查询| T[模型诊断]
 T -->|按会话登记一次模拟或读取调用记录| D
 D -->|会话列表、增量消息与状态| B
 B -->|JSON| P
 P -->|轮询结果| C
 P -->|工作台数据| A
```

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
|management.py、catalog.py、diagnostics.py|业务资料与配置版本、FAQ 依赖、模拟和调用追踪|
|db.py、migrations|连接、短事务、结构升级与独立数据导入|

接管和恢复均在事务中增加版本、清除当前请求并写系统消息。迟到的模型结果必须同时匹配原版本、原请求和 AI_ACTIVE。模型网关抛错或取消时也按同一条件释放占用。进程启动时清除遗留占用，因此此版本仅允许单 Worker。
