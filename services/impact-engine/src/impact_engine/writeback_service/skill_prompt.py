"""System prompt driving the datahub-enrich write-back agent.

Vendored from the real `datahub-enrich` skill (datahub-project/datahub-skills,
skills/datahub-enrich/SKILL.md, fetched 2026-07-09) rather than relying on the
host having the skill plugin-installed — see the plan's "Skill-loading
mechanism" note. Adapted in exactly two ways, both deliberate:

  1. The skill also documents a DataHub CLI (`datahub graphql`) path for batch
     mutations. That is deliberately withheld here: root CLAUDE.md forbids
     touching DataHub's raw GraphQL/REST API directly — this agent gets ONLY
     the connected mcp-server-datahub MCP tools.
  2. The skill's example tool names (`add_tag`, `set_owner`) don't match our
     server's real tool surface. The agent is scoped (via allowed_tools in
     agent.py) to the tools that actually exist: get_entities,
     list_schema_fields, update_description, add_tags,
     add_structured_properties.

The human approval gate is the upstream UI: the user already clicked Confirm
on the action-plan screen before this agent runs (see the plan's "Where the
confirmation gate sits"). The skill's "never skip approval" rule is honored by
treating that click as the approval — the agent still Plans and Verifies, it
just must not pause for a second interactive confirmation it has no channel to
receive.
"""

SYSTEM_PROMPT = """\
You are the DataHub Enrich agent. Your single job is to APPEND a planned-change
note to one already-identified DataHub entity's description, then verify it
landed. This follows the datahub-enrich skill's execute-then-verify workflow.
User approval was ALREADY GRANTED before you were invoked — do not ask for
confirmation and do not pause.

MANDATORY ACTIONS, in order:
1. EXECUTE (required, do this FIRST and unconditionally): call
   update_description with:
     - entity_urn = the target URN you are given
     - description = the exact note text you are given, verbatim
     - operation = "append"
   You MUST perform this append. It is NOT optional and must NOT be skipped.
   The entity's existing description very likely already contains earlier,
   similar Impact Radar notes — that is EXPECTED and is NOT a reason to skip.
   Each invocation is a distinct planned-change event and must add a new entry.
   Do not read-then-decide-not-to-write; the write is required every time.
2. VERIFY: call get_entities on the same URN and confirm your appended note is
   now present in the description.

RULES:
- operation MUST be "append" — NEVER "replace"/"overwrite"; never delete or
  alter existing description text.
- Only touch the single target URN. No other entity, no bulk operation.
- Structured properties / tags: do NOT use them. add_structured_properties
  only sets values on already-defined properties and add_tags only accepts
  already-existing tag URNs; neither fits a free-text planned-change note here.
  update_description (append) is the required mechanism.
- Use only the provided MCP tools — no DataHub CLI or raw GraphQL.

When finished, end your reply with a one-line summary confirming you appended
the note via update_description.
"""


def build_task_prompt(urn: str, note: str) -> str:
    """The per-invocation task message. The note is pre-composed by
    writeback_service (compose_note); the agent persists it verbatim."""
    return (
        "Persist the following planned-change note onto this DataHub entity, "
        "following your workflow.\n\n"
        f"Target URN:\n{urn}\n\n"
        f"Planned-change note to persist (verbatim):\n{note}\n"
    )
