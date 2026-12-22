# LocalBrain `v0.1.0` Release Pack (PyPI, Homebrew & MCP Directories)

> **Guardrail:** All packaging artifacts below have been verified locally. Do **not** upload to PyPI, create the `v0.1.0` git tag, or submit to external directories until explicit launch approval is given.

---

## 1. Local PyPI `sdist` + `wheel` Verification (Completed)

`packages/engine/pyproject.toml` was updated to be fully self-contained for PEP 517/639 builds:
- Local `packages/engine/README.md` and `packages/engine/LICENSE` (MIT) so `setuptools` never attempts to read outside the package root (`../../README.md` previously failed `sdist` builds).
- Full PyPI metadata: `authors`, `classifiers`, `keywords`, `license = "MIT"`, `license-files = ["LICENSE"]`, and `[project.urls]` (`Homepage`, `Repository`, `Documentation`, `Issues`, `Security`).
- Zero required runtime dependencies (`dependencies = []`); optional ONNX stack isolated under `[project.optional-dependencies].embeddings`.

### Verified Local Build & Smoke Test

```bash
# Build sdist + wheel into a temporary directory
uv build packages/engine --out-dir /tmp/lb-dist-check

# Observed artifacts:
#   localbrain-0.1.0.tar.gz              (50 KB)
#   localbrain-0.1.0-py3-none-any.whl    (48 KB)

# Smoke-test the built wheel in an isolated ephemeral venv
uvx --from /tmp/lb-dist-check/localbrain-0.1.0-py3-none-any.whl localbrain --version
# -> localbrain 0.1.0

uvx --from /tmp/lb-dist-check/localbrain-0.1.0-py3-none-any.whl localbrain init /tmp/lb-wheel-vault --json
uvx --from /tmp/lb-dist-check/localbrain-0.1.0-py3-none-any.whl localbrain --root /tmp/lb-wheel-vault search "hosted vector database"
# -> Found 4 hit(s) in 3.95 ms (ADR-002 ranked #1 above superseded ADR-001)

uvx --from /tmp/lb-dist-check/localbrain-0.1.0-py3-none-any.whl localbrain --root /tmp/lb-wheel-vault mcp --list
# -> Lists full JSON-RPC 2.0 MCP tool definitions
```

---

## 2. PyPI `v0.1.0` Publish Procedure (Run on Launch Go)

1. **Build fresh release artifacts from a clean `main` checkout:**
   ```bash
   rm -rf dist/
   uv build packages/engine --out-dir dist/
   ```
2. **Validate metadata & long description rendering:**
   ```bash
   uvx twine check dist/*
   ```
3. **Dry-run upload to TestPyPI first:**
   ```bash
   uv publish --publish-url https://test.pypi.org/legacy/ dist/*
   ```
   Verify installation from TestPyPI in a clean environment:
   ```bash
   uvx --index-url https://test.pypi.org/simple/ localbrain --version
   ```
4. **Publish to production PyPI (prefer PyPI Trusted Publishing via GitHub Actions OIDC or scoped token):**
   ```bash
   uv publish dist/*
   ```
5. **Post-publish smoke test:**
   ```bash
   uvx localbrain --version
   ```

---

## 3. GitHub `v0.1.0` Tag & Homebrew Tap Procedure (`eeschimosu/homebrew-tap`)

`packaging/homebrew/localbrain.rb` is staged and ready to copy into `eeschimosu/homebrew-tap` (`Formula/localbrain.rb`). It includes `Language::Python::Virtualenv`, installs cleanly from the monorepo subdirectory `buildpath/"packages/engine"`, symlinks both `localbrain` and `localbrain-mcp` into `bin`, and tests `--version`, `init`, `health`, and `mcp --list`.

### Steps Once Launch Go Is Given

1. **Create and push the annotated `v0.1.0` tag on `eeschimosu/localbrain`:**
   ```bash
   git tag -a v0.1.0 -m "LocalBrain v0.1.0"
   git push origin v0.1.0
   ```
2. **Create the GitHub Release:**
   ```bash
   gh release create v0.1.0 dist/* \
     --title "LocalBrain v0.1.0" \
     --notes "Initial open-source release: SQLite FTS5 + local ONNX hybrid search, ADR supersession & --as-of time-travel, merge=lines git sync, gitleaks guard, JSON-RPC 2.0 MCP server, and local Hono + React Explorer."
   ```
3. **Compute the exact tarball SHA-256:**
   ```bash
   curl -fsSL https://github.com/eeschimosu/localbrain/archive/refs/tags/v0.1.0.tar.gz | shasum -a 256
   ```
4. **Update `packaging/homebrew/localbrain.rb` and copy to `eeschimosu/homebrew-tap`:**
   - Replace `REPLACE_WITH_RELEASE_TARBALL_SHA256` with the SHA-256 from Step 3.
   - Copy into `eeschimosu/homebrew-tap/Formula/localbrain.rb`.
   - Verify on macOS/Linuxbrew:
     ```bash
     brew audit --strict eeschimosu/tap/localbrain
     brew install --build-from-source eeschimosu/tap/localbrain
     brew test eeschimosu/tap/localbrain
     ```
5. **End-user install command once live:**
   ```bash
   brew tap eeschimosu/tap
   brew install localbrain
   ```

---

## 4. MCP Directory Readiness Checklist (`https://localbrain.iglustar.io`)

| Requirement | Endpoint / File | Expected Status |
|---|---|---|
| Privacy Policy (required by Glama / Smithery / PulseMCP) | `https://localbrain.iglustar.io/privacy` | `HTTP 200` (`text/html`, canonical, light/dark) |
| Live Read-Only Demo Streamable HTTP MCP | `POST https://localbrain.iglustar.io/mcp` | `HTTP 200` (JSON-RPC 2.0) |
| MCP Discovery Manifest | `https://localbrain.iglustar.io/.well-known/mcp.json` | `HTTP 200` (`application/json`) |
| OpenAPI 3.1 Spec | `https://localbrain.iglustar.io/openapi.json` | `HTTP 200` (`application/json`) |
| LLM Discovery Index | `https://localbrain.iglustar.io/llms.txt` | `HTTP 200` (`text/markdown`) |
| Sitemap (includes `/` and `/privacy`) | `https://localbrain.iglustar.io/sitemap.xml` | `HTTP 200` (`application/xml`) |
| Robots | `https://localbrain.iglustar.io/robots.txt` | `HTTP 200` (`text/plain`) |
| Security Policy & Private Reporting | `SECURITY.md` | Public in repo root |
| Open-Source License | `LICENSE` + `packages/engine/LICENSE` | MIT |
