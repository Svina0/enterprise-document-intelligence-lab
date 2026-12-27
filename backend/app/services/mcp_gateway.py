from dataclasses import dataclass
import time
from typing import Any, Callable, Dict, List, Optional

from app.database import get_connection, init_db
from app.services.classification import classify_document
from app.services.extraction import extract_fields
from app.services.rag import execute_readonly_tool, retrieve_hybrid
from app.services.validation import validate_document


class ToolAuthorizationError(PermissionError):
    """Raised when an agent or caller attempts to invoke an unapproved or mutating tool."""


class ToolExecutionError(RuntimeError):
    """Raised when an approved read-only tool fails during execution."""


@dataclass(frozen=True)
class MCPToolSpec:
    name: str
    description: str
    input_schema: Dict[str, Any]
    read_only: bool
    destructive: bool
    handler: Callable[[Dict[str, Any]], Dict[str, Any]]

    def to_mcp_descriptor(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {
                "readOnlyHint": self.read_only,
                "destructiveHint": self.destructive,
                "idempotentHint": self.read_only,
            },
        }


def _tool_classify(args: Dict[str, Any]) -> Dict[str, Any]:
    res = classify_document(args["document_id"], args["text"], args.get("domain", "insurance"))
    return res.model_dump()


def _tool_extract(args: Dict[str, Any]) -> Dict[str, Any]:
    res = extract_fields(
        args["document_id"],
        args["text"],
        args["document_type"],
        args["rule_version"],
        args.get("domain", "insurance"),
    )
    return res.model_dump()


def _tool_validate(args: Dict[str, Any]) -> Dict[str, Any]:
    res = validate_document(
        args["document_type"],
        args.get("extracted_fields", {}),
        bool(args.get("ambiguous", False)),
        args.get("domain", "insurance"),
    )
    return res.model_dump()


def _tool_retrieve_policy(args: Dict[str, Any]) -> Dict[str, Any]:
    return retrieve_hybrid(
        query=args["query"],
        domain=args.get("domain", "insurance"),
        top_k=int(args.get("top_k", 3)),
    )


def _tool_lookup_rules(args: Dict[str, Any]) -> Dict[str, Any]:
    return execute_readonly_tool(
        "lookup_domain_rules",
        {"domain": args.get("domain", "insurance"), "document_type": args["document_type"]},
    )


def _tool_check_duplicate(args: Dict[str, Any]) -> Dict[str, Any]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT document_id, document_type, created_at FROM documents WHERE document_id = ?",
            (args["document_id"],),
        ).fetchone()
    if row:
        return {
            "exists": True,
            "document_id": row["document_id"],
            "document_type": row["document_type"],
            "created_at": row["created_at"],
        }
    return {"exists": False, "document_id": args["document_id"]}


class MCPToolGateway:
    """
    Least-privilege Model Context Protocol (MCP) read-only tool gateway.
    Blocks all unapproved or state-mutating tools and emits structured execution traces.
    """

    def __init__(self, handler_overrides: Optional[Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]]] = None):
        specs = [
            MCPToolSpec(
                name="check_duplicate_document",
                description="Read-only lookup to check if document_id already exists in local SQLite.",
                input_schema={"type": "object", "required": ["document_id"], "properties": {"document_id": {"type": "string"}}},
                read_only=True,
                destructive=False,
                handler=_tool_check_duplicate,
            ),
            MCPToolSpec(
                name="classify_document",
                description="Read-only deterministic taxonomy classification for insurance or govtech.",
                input_schema={"type": "object", "required": ["document_id", "text", "domain"], "properties": {"document_id": {"type": "string"}, "text": {"type": "string"}, "domain": {"type": "string"}}},
                read_only=True,
                destructive=False,
                handler=_tool_classify,
            ),
            MCPToolSpec(
                name="extract_fields",
                description="Read-only OCR-resilient regex extraction for EN and Marathi fields.",
                input_schema={"type": "object", "required": ["document_id", "text", "document_type", "rule_version", "domain"], "properties": {"document_id": {"type": "string"}, "text": {"type": "string"}, "document_type": {"type": "string"}, "rule_version": {"type": "string"}, "domain": {"type": "string"}}},
                read_only=True,
                destructive=False,
                handler=_tool_extract,
            ),
            MCPToolSpec(
                name="validate_document",
                description="Read-only business-rule validation and mandatory GovTech review check.",
                input_schema={"type": "object", "required": ["document_type", "extracted_fields", "domain"], "properties": {"document_type": {"type": "string"}, "extracted_fields": {"type": "object"}, "ambiguous": {"type": "boolean"}, "domain": {"type": "string"}}},
                read_only=True,
                destructive=False,
                handler=_tool_validate,
            ),
            MCPToolSpec(
                name="lookup_domain_rules",
                description="Read-only taxonomy requirement lookup for a document type.",
                input_schema={"type": "object", "required": ["domain", "document_type"], "properties": {"domain": {"type": "string"}, "document_type": {"type": "string"}}},
                read_only=True,
                destructive=False,
                handler=_tool_lookup_rules,
            ),
            MCPToolSpec(
                name="retrieve_policy_clauses",
                description="Read-only ACL-enforced hybrid RAG policy clause retrieval.",
                input_schema={"type": "object", "required": ["query", "domain"], "properties": {"query": {"type": "string"}, "domain": {"type": "string"}, "top_k": {"type": "integer"}}},
                read_only=True,
                destructive=False,
                handler=_tool_retrieve_policy,
            ),
        ]
        self._registry: Dict[str, MCPToolSpec] = {s.name: s for s in specs}
        self._overrides = handler_overrides or {}

    def list_tools(self) -> List[Dict[str, Any]]:
        return [spec.to_mcp_descriptor() for spec in self._registry.values()]

    def call_tool(self, tool_name: str, arguments: Dict[str, Any], caller: str = "single_agent") -> Dict[str, Any]:
        t0 = time.perf_counter()
        spec = self._registry.get(tool_name)
        if spec is None or (not spec.read_only) or spec.destructive:
            raise ToolAuthorizationError(
                f"Blocked unauthorized or mutating MCP tool '{tool_name}'. "
                f"Approved read-only tools: {sorted(self._registry.keys())}"
            )

        required = spec.input_schema.get("required", [])
        missing = [k for k in required if k not in arguments or arguments[k] is None]
        if missing:
            raise ValueError(f"Tool '{tool_name}' missing required argument(s): {', '.join(missing)}")

        handler = self._overrides.get(tool_name, spec.handler)
        try:
            output = handler(arguments)
        except (ValueError, PermissionError):
            raise
        except Exception as exc:
            raise ToolExecutionError(f"Tool '{tool_name}' failed: {exc}") from exc

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "protocol": "mcp-readonly-v1",
            "tool_name": tool_name,
            "caller": caller,
            "read_only": True,
            "status": "ok",
            "latency_ms": latency_ms,
            "output": output,
        }


DEFAULT_MCP_GATEWAY = MCPToolGateway()
