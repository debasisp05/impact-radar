from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    datahub_gms_url: str
    datahub_gms_token: str | None = None

    # Order in which same-named datasets on different platforms are
    # collapsed to a single auto-resolve candidate. See
    # docs/specs/02-asset-resolver.md Ambiguity #1 — DataHub's MCP tools
    # don't expose sibling/isPrimary data, so this is an owned heuristic.
    platform_priority: list[str] = ["postgres", "snowflake", "s3"]

    # get_lineage traversal depth. docs/specs/03-impact-engine.md calls this
    # an open PRD question ("default to something like depth 3 and revisit
    # only if the demo graph is too sparse or too cluttered") — an owned
    # default, tunable without a code change.
    lineage_depth: int = 3
