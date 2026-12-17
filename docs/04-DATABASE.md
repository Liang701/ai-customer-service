# SQLite 设计

|表|键与重要字段|约束|
|---|---|---|
|visitors|token_hash|主键，原凭证不入库|
|agent_configs|id，profile JSON|版本追加，旧会话固定引用|
|knowledge_items|key，kind，content JSON，version，active|商品 SKU 或规则、FAQ 编号唯一|
|conversations|id，visitor，agent_id，status，context JSON，version，active_request_id，updated|访客和配置外键，按更新时间排序|
|messages|id，conversation_id，role，content，citations，client_id，created|会话和客户消息 ID 唯一，会话和自增 ID 索引|
|llm_call_logs|request_id，attempt，duration_ms，result，conversation_id|请求和次数唯一，按会话和请求建立索引|
|seed_history|version|导入版本唯一|

```mermaid
erDiagram
 visitors ||--o{ conversations : owns
 agent_configs ||--o{ conversations : serves
 conversations ||--o{ messages : contains
 conversations ||--o{ llm_call_logs : traces
 messages }o..o{ knowledge_items : cites
```

初始化在同一事务读入 data/data.json，写入版本后重复启动跳过。每个请求使用独立短事务，网络调用不持锁。

## 存储边界

七张业务表之外，Alembic 独立维护 alembic_version。JSON 字段以 TEXT 存储，created 和 updated 为 Unix 秒。messages.citations 保存知识编号数组。0003 增加 messages.evidence_versions，记录本轮送入模型的资料编号与版本；旧消息为空。knowledge_items 增加 deleted_at 和 reference_versions，分别用于软删除和 FAQ 引用版本核对。回退 0003 会丢失这些新增字段，应先备份。llm_call_logs.result 表示单次模型调用结果，成功返回仍可能因人工接管而未投递。

## 迁移操作

本地单进程启动执行 migrate → seed。空库由 0001 建表。未纳管旧库应先停止写入并使用 SQLite 备份 API 制作副本，在副本上演练。0001 对照冻结的 migrations/0001.sql 比较 SQLite 存储的完整 DDL、校验外键与导入记录。不同的 DDL 文本即使语义相同也会拒绝，须人工核对，禁止直接 stamp head。0002 增加模型日志索引。

在项目根目录执行以下命令。先设 DB_PATH 指向演练副本，避免误操作默认库。命令行只改结构，首次启动服务才导入业务数据。

```powershell
$py = 'E:\Study_venv\python_venv\yiwu\.venv\Scripts\python.exe'
$env:DB_PATH = Join-Path $env:TEMP ("yiwu-" + [guid]::NewGuid() + ".db")
& $py -m alembic -c backend/alembic.ini upgrade head
& $py -m alembic -c backend/alembic.ini current
& $py -m alembic -c backend/alembic.ini downgrade 0001
& $py -m alembic -c backend/alembic.ini upgrade head
Remove-Item Env:DB_PATH
```

示例使用全新临时库。0002 可回退到 0001，禁止通过回退基线删表。灾难恢复使用已验证的备份。当前采用 SQLAlchemy Core 文本 SQL，新增 revision 用 alembic revision -m 后手写迁移并评审，未配置 ORM 自动生成。

## 0004 模型诊断

conversations 新增 simulation、expires，llm_call_logs 新增 created、scenario、outcome 与时间索引。字段均可为空，旧记录不补造时间。启动清理未消费模拟和中断状态。降级会丢弃这些新增字段，先备份数据库。

## 0005 客户移除会话

customer_deleted_at 是可空 Unix 时间。非空时会话关闭，版本递增，清除模拟及活动请求。旧 status 仅保留历史状态。回退 0005 会移除可见性控制字段，含已删除数据的实例不得直接回退上线。结构化明细、来源和待澄清项保存在会话 context JSON 内。旧会话无来源的历史字段不补造编号。
