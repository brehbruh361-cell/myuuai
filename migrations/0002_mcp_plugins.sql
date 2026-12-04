CREATE TABLE IF NOT EXISTS mcp_plugins (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  url TEXT NOT NULL,
  auth_cipher TEXT,
  auth_iv TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  server_name TEXT,
  server_version TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mcp_plugin_tools (
  plugin_id TEXT NOT NULL,
  tool_name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  input_schema TEXT NOT NULL DEFAULT '{}',
  auto_enabled INTEGER NOT NULL DEFAULT 0,
  manual_enabled INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (plugin_id, tool_name),
  FOREIGN KEY (plugin_id) REFERENCES mcp_plugins(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_mcp_plugin_tools_auto ON mcp_plugin_tools(auto_enabled);
