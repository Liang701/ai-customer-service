CREATE TABLE IF NOT EXISTS visitors(token_hash TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS seed_history(version TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS agent_configs(id INTEGER PRIMARY KEY, profile TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS knowledge_items(
 key TEXT PRIMARY KEY, kind TEXT NOT NULL, content TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS conversations(
 id TEXT PRIMARY KEY, visitor TEXT NOT NULL REFERENCES visitors(token_hash),
 agent_id INTEGER NOT NULL REFERENCES agent_configs(id), title TEXT NOT NULL DEFAULT '新会话',
 status TEXT NOT NULL DEFAULT 'AI_ACTIVE' CHECK(status IN ('AI_ACTIVE','WAITING_HUMAN','HUMAN_ACTIVE')),
 context TEXT NOT NULL DEFAULT '{}', version INTEGER NOT NULL DEFAULT 0,
 active_request_id TEXT, updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS owner_time ON conversations(visitor,updated);
CREATE TABLE IF NOT EXISTS messages(
 id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL REFERENCES conversations(id),
 role TEXT NOT NULL CHECK(role IN ('customer','ai','human','system')),
 content TEXT NOT NULL, citations TEXT NOT NULL DEFAULT '[]', client_id TEXT,
 created REAL NOT NULL, UNIQUE(conversation_id,client_id)
);
CREATE INDEX IF NOT EXISTS history ON messages(conversation_id,id);
CREATE TABLE IF NOT EXISTS llm_call_logs(
 request_id TEXT NOT NULL, attempt INTEGER NOT NULL, duration_ms INTEGER NOT NULL,
 result TEXT NOT NULL, conversation_id TEXT NOT NULL REFERENCES conversations(id),
 PRIMARY KEY(request_id,attempt)
);
