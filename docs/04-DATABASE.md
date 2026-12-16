# SQLite 设计

|表|键与重要字段|约束|
|---|---|---|
|visitors|token_hash|主键，原凭证不入库|
|agent_configs|id，profile JSON|版本追加，旧会话固定引用|
|knowledge_items|key，kind，content JSON，version，active|商品 SKU 或规则、FAQ 编号唯一|
|conversations|id，visitor，agent_id，status，context JSON，version，active_request_id，updated|访客和配置外键，按更新时间排序|
|messages|id，conversation_id，role，content，citations，client_id，created|会话和客户消息 ID 唯一，会话和自增 ID 索引|
|llm_call_logs|request_id，attempt，duration_ms，result，conversation_id|请求和次数唯一|
|seed_history|version|导入版本唯一|

```mermaid
erDiagram
 visitors ||--o{ conversations : owns
 agent_configs ||--o{ conversations : serves
 conversations ||--o{ messages : contains
 conversations ||--o{ llm_call_logs : traces
 messages }o..o{ knowledge_items : snapshots
```

初始化在同一事务读入 data/data.json，写入版本后重复启动跳过。每个请求使用独立短事务，网络调用不持锁。
