# LocalBrain

**One private, local-first, git-synced shared brain for Claude Code, Cursor, Codex, Antigravity, Gemini CLI, Windsurf, and T3 Code.**

Plain Markdown in your own git repository is the sole source of truth—no hosted vector database, no cloud lock-in, and zero third-party uploads. LocalBrain builds a disposable SQLite WAL index outside git (`~/.cache/localbrain/`) combining **SQLite FTS5 BM25** with **local embeddings** (optional quantized ONNX `bge-small-en-v1.5` over a Unix socket daemon, or a zero-dependency `hashed-256` fallback fused via Reciprocal Rank Fusion), exposes a **JSON-RPC 2.0 MCP server** (stdio and Streamable HTTP) with supersession-aware recall and `--as-of` time-travel, reconciles multi-machine edits with a custom `merge=lines` 3-way git driver, and scans writes with **gitleaks + built-in secret rules** before sync.

- **Website & Live Interactive Demo:** https://localbrain.iglustar.io
- **Source & Docs:** https://github.com/eeschimosu/localbrain
- **Privacy Policy:** https://localbrain.iglustar.io/privacy

## Quickstart

```bash
# Initialize a starter vault
localbrain init ~/brain

# Hybrid FTS5 + dense vector recall (supersession-aware)
localbrain --root ~/brain search "hosted vector database"

# Time-travel query before a decision was superseded
localbrain --root ~/brain search "hosted vector database" --as-of 2026-09-01

# Generate MCP configs for Claude Code, Codex, Gemini, and T3 Code
localbrain --root ~/brain connect --harness all

# Start the stdio MCP server directly
localbrain-mcp --root ~/brain
```

## Optional Local ONNX Embeddings

The core package has **zero third-party runtime dependencies** (Python 3.12+ standard library only). To enable local quantized ONNX `bge-small-en-v1.5` embeddings:

```bash
pip install "localbrain[embeddings]"
```

## License

MIT. See [LICENSE](https://github.com/eeschimosu/localbrain/blob/main/LICENSE).
