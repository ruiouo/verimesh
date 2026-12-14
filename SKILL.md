---
name: openweb-research-skill
description: Autonomous web research, multi-page content extraction, and cited structured brief generation via MCP or Python API.
---

# OpenWeb Research Skill

## Capabilities
1. `web_search(query, max_results)`: Searches public web sources and returns titles, URLs, and snippets.
2. `fetch_webpage(url, max_chars)`: Extracts clean main text from web pages while removing navigation, scripts, and boilerplate.
3. `research_and_brief(topic, urls, provider)`: Combines live search/fetching with DeepSeek or Gemini to produce a structured, cited research brief.

## Usage
Run as a standard stdio MCP server:
```bash
python -m src.mcp_server
```
