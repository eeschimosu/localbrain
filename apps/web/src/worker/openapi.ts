import { DEFAULT_SITE_URL } from "../config/site.ts";

export const BASE_URL = DEFAULT_SITE_URL;

export function buildOpenApiSpec(baseUrl: string = BASE_URL): Record<string, unknown> {
  const origin = baseUrl.replace(/\/+$/, "");
  return {
    openapi: "3.1.0",
    info: {
      title: "LocalBrain Live Demo & Agent API",
      version: "0.1.0",
      summary: "Read-only public demo REST and Streamable HTTP MCP surface for LocalBrain.",
      description:
        "Explore LocalBrain's supersession-aware hybrid search, wikilink knowledge graph, and JSON-RPC 2.0 Streamable HTTP MCP protocol against a synthetic developer engineering vault (zero private data).",
      license: {
        name: "MIT",
        url: "https://github.com/eeschimosu/localbrain/blob/main/LICENSE",
      },
    },
    servers: [{ url: origin, description: "Cloudflare Edge (Public Read-Only Demo)" }],
    paths: {
      "/mcp": {
        post: {
          operationId: "callDemoMcp",
          summary: "Streamable HTTP JSON-RPC 2.0 MCP endpoint (read-only demo vault)",
          description:
            "Accepts MCP JSON-RPC 2.0 methods (`initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/read`) exposing read-only `search`, `get`, and `graph` tools.",
          requestBody: {
            required: true,
            content: {
              "application/json": {
                schema: { $ref: "#/components/schemas/JsonRpcRequest" },
                example: {
                  jsonrpc: "2.0",
                  id: 1,
                  method: "tools/call",
                  params: {
                    name: "search",
                    arguments: { query: "hosted vector database", mode: "hybrid" },
                  },
                },
              },
            },
          },
          responses: {
            "200": {
              description: "JSON-RPC 2.0 MCP response",
              content: {
                "application/json": {
                  schema: { $ref: "#/components/schemas/JsonRpcResponse" },
                },
              },
            },
            "400": { description: "Malformed JSON-RPC payload" },
            "429": { description: "Rate limit exceeded (60 requests / minute per IP)" },
          },
        },
      },
      "/.well-known/mcp.json": {
        get: {
          operationId: "getMcpManifest",
          summary: "MCP server discovery manifest",
          responses: {
            "200": {
              description: "Machine-readable MCP endpoint and tool discovery document",
              content: {
                "application/json": {
                  schema: { type: "object" },
                },
              },
            },
          },
        },
      },
      "/api/health": {
        get: {
          operationId: "getHealth",
          summary: "Liveness check",
          responses: {
            "200": {
              description: "The Worker is answering",
              content: {
                "application/json": {
                  schema: {
                    type: "object",
                    required: ["ok", "service"],
                    properties: {
                      ok: { type: "boolean", const: true },
                      service: { type: "string", const: "localbrain" },
                    },
                  },
                },
              },
            },
          },
        },
      },
      "/api/demo/search": {
        get: {
          operationId: "searchDemoVault",
          summary: "Hybrid BM25 + semantic search over the public sample vault",
          parameters: [
            {
              name: "q",
              in: "query",
              required: false,
              description: "Search query text",
              schema: { type: "string", default: "hosted vector database" },
            },
            {
              name: "mode",
              in: "query",
              required: false,
              description: "Retrieval mode",
              schema: { type: "string", enum: ["hybrid", "bm25"], default: "hybrid" },
            },
            {
              name: "as_of",
              in: "query",
              required: false,
              description: "Optional YYYY-MM-DD date for supersession time travel",
              schema: { type: "string", format: "date", example: "2026-09-01" },
            },
          ],
          responses: {
            "200": {
              description: "Ranked search pointers and elapsed time in milliseconds",
              content: {
                "application/json": {
                  schema: { $ref: "#/components/schemas/SearchResponse" },
                },
              },
            },
            "429": { description: "Rate limit exceeded" },
          },
        },
      },
      "/api/demo/note": {
        get: {
          operationId: "getDemoNote",
          summary: "Read a single synthetic note from the public demo vault",
          parameters: [
            {
              name: "path",
              in: "query",
              required: true,
              description:
                "Vault-relative path (e.g. wiki/decisions/adr-002-local-sqlite-hybrid.md)",
              schema: { type: "string" },
            },
          ],
          responses: {
            "200": {
              description: "Matched demo note metadata and content",
              content: {
                "application/json": {
                  schema: { $ref: "#/components/schemas/DemoNote" },
                },
              },
            },
            "400": { description: "Missing path parameter" },
            "403": { description: "Invalid or traversal path rejected" },
            "404": { description: "Demo note not found" },
          },
        },
      },
      "/api/demo/graph": {
        get: {
          operationId: "getDemoGraph",
          summary: "Retrieve all nodes and wikilink/supersession edges in the demo vault",
          responses: {
            "200": {
              description: "Knowledge graph nodes and edges",
              content: {
                "application/json": {
                  schema: { $ref: "#/components/schemas/GraphResponse" },
                },
              },
            },
          },
        },
      },
      "/openapi.json": {
        get: {
          operationId: "getOpenApiSpec",
          summary: "OpenAPI 3.1.0 specification document",
          responses: {
            "200": {
              description: "OpenAPI 3.1 JSON document",
              content: { "application/json": { schema: { type: "object" } } },
            },
          },
        },
      },
    },
    components: {
      schemas: {
        JsonRpcRequest: {
          type: "object",
          required: ["jsonrpc", "method"],
          properties: {
            jsonrpc: { const: "2.0" },
            id: { type: ["string", "integer", "null"] },
            method: { type: "string" },
            params: { type: "object" },
          },
        },
        JsonRpcResponse: {
          type: "object",
          required: ["jsonrpc"],
          properties: {
            jsonrpc: { const: "2.0" },
            id: { type: ["string", "integer", "null"] },
            result: { type: "object" },
            error: {
              type: "object",
              properties: {
                code: { type: "integer" },
                message: { type: "string" },
              },
            },
          },
        },
        DemoNote: {
          type: "object",
          required: ["path", "title", "scope", "updated", "status", "body"],
          properties: {
            path: { type: "string" },
            title: { type: "string" },
            scope: { type: "string", enum: ["wiki", "memory", "tasks"] },
            updated: { type: "string" },
            validFrom: { type: "string" },
            status: { type: "string", enum: ["active", "superseded", "open"] },
            supersededBy: { type: ["string", "null"] },
            tags: { type: "array", items: { type: "string" } },
            links: { type: "array", items: { type: "string" } },
            snippet: { type: "string" },
            body: { type: "string" },
          },
        },
        SearchResponse: {
          type: "object",
          required: ["query", "mode", "elapsed_ms", "hits"],
          properties: {
            query: { type: "string" },
            mode: { type: "string", enum: ["hybrid", "bm25"] },
            as_of: { type: ["string", "null"] },
            elapsed_ms: { type: "number" },
            hits: {
              type: "array",
              items: {
                type: "object",
                properties: {
                  path: { type: "string" },
                  line: { type: ["integer", "null"] },
                  title: { type: "string" },
                  scope: { type: "string" },
                  updated: { type: "string" },
                  score: { type: "number" },
                  arms: { type: "array", items: { type: "string" } },
                  superseded_by: { type: ["string", "null"] },
                  snippet: { type: "string" },
                },
              },
            },
          },
        },
        GraphResponse: {
          type: "object",
          required: ["nodes", "edges"],
          properties: {
            nodes: {
              type: "array",
              items: {
                type: "object",
                properties: {
                  id: { type: "string" },
                  title: { type: "string" },
                  scope: { type: "string" },
                  status: { type: "string" },
                  superseded_by: { type: ["string", "null"] },
                },
              },
            },
            edges: {
              type: "array",
              items: {
                type: "object",
                properties: {
                  source: { type: "string" },
                  target: { type: "string" },
                  kind: { type: "string", enum: ["wikilink", "supersedes"] },
                },
              },
            },
          },
        },
      },
    },
  };
}
