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
