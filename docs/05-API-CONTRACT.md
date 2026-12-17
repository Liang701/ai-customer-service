# HTTP 契约

前缀 /api/v1。成功返回 JSON 资源，应用错误返回 code、detail 和 request_id。类型定义见 backend/contracts.py，在线字段以 /docs 的 OpenAPI 为准。

|方法与路径|输入|输出|
|---|---|---|
|POST /visitors|无|token|
|POST /admin/login|username，password|token|
|POST /admin/logout|Bearer|ok|
|GET /conversations|访客或客服凭证|按权限过滤的会话数组|
|POST /conversations|访客|新会话|
|GET /conversations/{id}/messages|after_id 默认 0|conversation，messages|
|POST /conversations/{id}/messages|content，client_id|ok，客户消息幂等|
|POST /conversations/{id}/handoff|访客|ok|
|POST /admin/conversations/{id}/takeover 或 resume|客服|ok|
|POST /admin/conversations/{id}/reply|content，client_id|ok|

客服与访客共享读接口。冲突返回 409，参数错误 422。已支持 [Agent 与业务资料接口](11-V0.2-DESIGN.md)，更新资料时请求体还需带 key 和 kind。会话增加 agent_name 和 agent_role。/admin/llm-logs GET 留待后续。

## 请求约束

- 访客通过 X-Visitor-Token 传递凭证，客服使用 Authorization Bearer。共享读接口收到 Authorization 时优先验证客服身份，失败不降级。客服凭证有效期 8 小时，退出或进程重启后失效。
- 会话返回 id、title、status、version、updated、busy、context。采购摘要含可选 product_skus、quantity 和 expected_delivery。增量接口只接受非负 64 位有符号整数 after_id，按 id 升序返回严格大于游标的消息。无新消息时也返回当前状态。
- 发送时 content 去掉首尾空白后为 1–2000 字符，client_id 为 1–80 字符。禁止传 role。同会话、同编号、同角色及内容重试返回成功，不再调用模型。复用编号发送不同内容或更换角色返回 409。
- 每个 HTTP 请求有独立 X-Request-ID。产生模型调用时，该值与 llm_call_logs.request_id 一致，重试共享标识。重复提交会有新 HTTP 标识，但不会新建模型记录。

|状态|code|客户端处理|
|---|---|---|
|401|AUTH_REQUIRED|重新登录或创建访客凭证|
|404|NOT_FOUND|移除不可访问会话并刷新列表|
|409|CHAT_BUSY / STATE_CONFLICT|同步会话后再决定是否发送|
|409|MESSAGE_ID_CONFLICT|检查请求内容，新消息换新编号|
|422|INVALID_REQUEST|校验字段、长度和游标|
|500|INTERNAL_ERROR|保留请求 ID，先检查消息是否已入库|


## V0.3 增量字段

conversation.context 新增可选 unit、color 和 customization。messages 中新增 citation_versions，映射已引用编号到当时的版本。无历史快照时为空对象，客户端不得展示成当前知识版本。

## V0.4 客服诊断

以下接口仅接受客服 Bearer 身份，均以 /api/v1/admin 为前缀。

- PUT /conversations/{cid}/simulation 接收 scenario，可选 timeout、empty、timeout_once、empty_once、normal 或 null（取消）。仅空闲 AI 会话可设置，冲突返回 409。
- GET /calls 支持 conversation_id、request_id、errors_only 和 page。每页 20 条，返回 items、total 和指定会话尚未消费的 scenario、expires。result 表示模型结果，outcome 表示处理动作，时间为 Unix 秒。旧记录的时间、来源和处理动作可为空。

## V0.5 会话列表

GET /api/v1/conversations 的客服响应增加可选 preview（最近一条非系统消息前 48 字）和 needs_reply（等待接管，或人工模式下最近一条非系统消息来自客户）。访客列表和消息详情不携带这两个字段。待处理表示尚需客服动作，与是否读过无关。搜索基于列表中的标题、编号、款号、最近消息摘要，不检索全文。

## V0.5.3

- Agent 新增 welcome 和 reply_prefix，最多 160 和 40 字，默认空。新会话绑定配置版本 agent_version。
- 客服会话包含 sources、items、totals、clarification 和可选 customer_deleted_at。来源编号指向本会话客户消息，自动提取值仅供核实。多种单位分别汇总。
- DELETE /api/v1/conversations/{cid} 仅允许所属访客操作。请求成功返回 ok，后续访客访问返回 404。客服可查历史，接管、恢复、模拟与回复均返回 409。

## V1.0.0 交付契约

- 会话响应的 `change` 和 `clarification` 同时向访客和客服返回，访客可据此点击确认、取消、分配、追加或替换；`items`、`totals`、`sources` 仍只返回给客服。
- 待确认颜色拆分和改色在客户点击或输入确认前只保存为 pending，不计入采购合计；确认时校验当前有效商品资料，目标颜色或源颜色失效会清除 pending 并要求重新说明。
- `GET /api/v1/admin/usage`（仅客服）返回最近 24 小时的调用数、失败数、涉及会话数和每日额度。
- 后端的确定性回复（如待确认澄清、确认/取消、颜色匹配等）不调用模型，也不写入 `llm_call_logs`；涉及 Model 的请求仍按现有追踪接口记录每次尝试。
