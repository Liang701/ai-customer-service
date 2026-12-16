# HTTP 契约

前缀 /api/v1。成功返回 JSON 资源，错误返回 detail 和 request_id。在线字段以 /docs 的 OpenAPI 为准。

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

客服与访客共享读接口。冲突返回 409，参数错误 422。后续增加 /admin/agent GET、PUT，/admin/knowledge GET、POST 及按编号 PUT、DELETE，/admin/llm-logs GET。
