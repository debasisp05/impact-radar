import json
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from impact_engine.config import Settings

DATAHUB_MCP_COMMAND = "uvx"
DATAHUB_MCP_ARGS = ["mcp-server-datahub@latest"]


def datahub_mcp_server_spec(settings: Settings) -> dict[str, Any]:
    """The single source of truth for how to spawn `mcp-server-datahub` over
    stdio: command, args, and env. Consumed by both `DataHubClient` (our own
    MCP client) and `writeback_service/agent.py` (the datahub-enrich agent's
    `mcp_servers` config), so the two connections can never drift on the
    mutation-enable flag or auth token. Shape matches both `mcp`'s
    `StdioServerParameters` and the Agent SDK's `McpStdioServerConfig`."""
    env = {
        "DATAHUB_GMS_URL": settings.datahub_gms_url,
        "TOOLS_IS_MUTATION_ENABLED": "true",
    }
    if settings.datahub_gms_token:
        env["DATAHUB_GMS_TOKEN"] = settings.datahub_gms_token
    return {
        "type": "stdio",
        "command": DATAHUB_MCP_COMMAND,
        "args": list(DATAHUB_MCP_ARGS),
        "env": env,
    }


class DataHubClient:
    """Thin async wrapper around the real `mcp-server-datahub` MCP server.

    Spawns `uvx mcp-server-datahub@latest` over stdio and exposes the
    read-only tools authorized by docs/specs/02-asset-resolver.md (`search`,
    `get_entities`, `list_schema_fields`) and docs/specs/03-impact-engine.md
    (`get_lineage`), plus the mutation tools authorized by
    docs/specs/06-writeback-service.md (`update_description`, `add_tags`,
    `add_structured_properties`), plus `search_documents` — used by
    writeback_service to independently verify its `save_document` write-back
    (the agent calls `save_document` itself; this client's `search_documents`
    is the separate, independent check). No other DataHub MCP tool is called
    from this module.

    Mutation tools are always unlocked on the spawned server
    (`TOOLS_IS_MUTATION_ENABLED=true`) — this only makes them *callable*, it
    doesn't call them. Per root CLAUDE.md, only writeback_service actually
    invokes them, and only after explicit user confirmation.
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    @property
    def settings(self) -> Settings:
        """Read-only access for callers that need the connection settings to
        spawn a parallel connection (e.g. writeback_service's enrich agent),
        without changing their own signatures to thread Settings through."""
        return self._settings

    async def __aenter__(self) -> "DataHubClient":
        spec = datahub_mcp_server_spec(self._settings)
        params = StdioServerParameters(
            command=spec["command"],
            args=spec["args"],
            env=spec["env"],
        )

        self._stack = AsyncExitStack()
        read, write = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack = None
        self._session = None

    async def _call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._session is None:
            raise RuntimeError("DataHubClient must be used as an async context manager")
        result = await self._session.call_tool(name, arguments)
        text = result.content[0].text
        return json.loads(text)

    async def search(
        self,
        query: str,
        filter: str | None = None,
        num_results: int = 10,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"query": query, "num_results": num_results}
        if filter is not None:
            args["filter"] = filter
        return await self._call_tool("search", args)

    async def get_entities(self, urns: list[str]) -> list[dict[str, Any]]:
        # Raw MCP payload is a bare JSON array, not {"result": [...]}.
        return await self._call_tool("get_entities", {"urns": urns})  # type: ignore[return-value]

    async def list_schema_fields(
        self,
        urn: str,
        keywords: list[str] | None = None,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"urn": urn}
        if keywords is not None:
            args["keywords"] = keywords
        return await self._call_tool("list_schema_fields", args)

    async def get_lineage(
        self,
        urn: str,
        max_hops: int = 3,
        column: str | None = None,
        max_results: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        # Real tool schema (confirmed live 2026-07-09): `upstream` is a bool,
        # not a direction string — downstream lineage means upstream=False.
        # `column` (not `field_name`) is the column-scoping param. Response
        # is a flat, degree-annotated node list under `downstreams` — no
        # edge/parent data (see impact_engine/compiler.py).
        args: dict[str, Any] = {
            "urn": urn,
            "upstream": False,
            "max_hops": max_hops,
            "max_results": max_results,
            "offset": offset,
        }
        if column is not None:
            args["column"] = column
        return await self._call_tool("get_lineage", args)

    async def update_description(
        self,
        entity_urn: str,
        description: str,
        operation: str = "replace",
        column_path: str | None = None,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {
            "entity_urn": entity_urn,
            "description": description,
            "operation": operation,
        }
        if column_path is not None:
            args["column_path"] = column_path
        return await self._call_tool("update_description", args)

    async def add_tags(
        self,
        entity_urns: list[str],
        tag_urns: list[str],
        column_paths: list[str | None] | None = None,
    ) -> dict[str, Any]:
        args: dict[str, Any] = {"entity_urns": entity_urns, "tag_urns": tag_urns}
        if column_paths is not None:
            args["column_paths"] = column_paths
        return await self._call_tool("add_tags", args)

    async def search_documents(
        self,
        query: str,
        num_results: int = 10,
    ) -> dict[str, Any]:
        """Used by writeback_service to independently verify a save_document
        call actually landed (search index, not primary storage — unlike
        get_entities — so callers should tolerate brief indexing lag)."""
        return await self._call_tool("search_documents", {"query": query, "num_results": num_results})

    async def add_structured_properties(
        self,
        entity_urns: list[str],
        property_values: dict[str, list[str | int | float]],
    ) -> dict[str, Any]:
        # Kept for completeness per docs/specs/06-writeback-service.md, but not
        # used by writeback_service's default path: `add_structured_properties`
        # only assigns *values* to already-defined structured properties, and
        # this MCP tool surface has no "define a new structured property" tool.
        # The 5 properties seeded in this environment (costCenter,
        # dataFreshnessSla, dataQualityScore, escalationContact,
        # retentionPeriod — confirmed live) have no semantic fit for a
        # planned-change note, so write-back leans on update_description +
        # add_tags instead. See docs/specs/06-writeback-service.md deviation
        # note in writeback_service/service.py.
        return await self._call_tool(
            "add_structured_properties",
            {"entity_urns": entity_urns, "property_values": property_values},
        )
