# 页面和授权

|页面|角色|允许操作|
|---|---|---|
|/chat|访客|左侧新建与切换本人的会话，中间查看增量消息、发送和转人工|
|/admin/login|未登录客服|输入管理员凭据|
|/admin/conversations|客服|按最近活动查看全部会话、搜索及筛选待处理会话，查看消息、采购摘要，接管、回复、恢复|
|/admin/knowledge、/admin/agent|客服|维护四类业务资料、核对失效引用、保存 Agent 新版本|
|/admin/calls|客服|查询脱敏调用和演示异常|

访客持随机 X-Visitor-Token，服务端按摘要查归属。客服使用独立 Bearer 会话，退出后失效。身份由服务端决定。未认证返回 401，跨访客查询返回 404。人工回复仅 HUMAN_ACTIVE 有效。

状态路径为 AI_ACTIVE → WAITING_HUMAN → HUMAN_ACTIVE → AI_ACTIVE。客服可从 AI_ACTIVE 直接接管，也可从等待状态恢复。
