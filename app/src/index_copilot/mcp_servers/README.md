# MCP servers

`server.py` exposes three tools over MCP: `fetch_document`,
`lookup_index_register`, `search_internal_policies`. Each wraps a single
real implementation in `../tools/` — the graph nodes call those functions
directly and in-process; this server exposes the same functions to any
other MCP client without a second copy of the logic.

## Run standalone (stdio transport)

```
python -m index_copilot.mcp_servers.server
```

## Connect from Claude Desktop

Add to Claude Desktop's MCP config (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "index-copilot": {
      "command": "/absolute/path/to/index-copilot/.venv/bin/python",
      "args": ["-m", "index_copilot.mcp_servers.server"],
      "cwd": "/absolute/path/to/index-copilot"
    }
  }
}
```

Restart Claude Desktop; the three tools then appear alongside any other
connected MCP server's tools, with no code changes on either side — this
is the concrete demonstration of docs/design/brief.md's Phase 5 justification: the
same tool implementation works from this agent's own graph and from a
completely different MCP client.

## Notes

- `search_internal_policies` has no fixed relevance threshold — it always
  returns up to `top_k` matches, sorted by distance (lower is more
  relevant). See `5-evaluation-report.md`'s Limitations section for
  why one hasn't been added yet (the eval data available so far doesn't
  support a threshold that wouldn't also reject genuine matches).
- `fetch_document` accepts local paths or `http(s)` URLs; a missing local
  file or failed request raises rather than returning empty text.
