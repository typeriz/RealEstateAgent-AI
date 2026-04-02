from __future__ import annotations

import json
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import click

from . import __version__
from .api import APIClient, APIError
from .core.session import SessionState, default_session_path, load_session_state, save_session_state
from .utils.repl_skin import ReplSkin


DEFAULT_BASE_URL = "http://127.0.0.1:8000/api"
DEFAULT_LOGIN_EMAIL = "riz@northstarrealty.ai"
DEFAULT_LOGIN_PASSWORD = "Password123!"


def _json_dump(data: Any) -> str:
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True)


def _load_json_value(raw: str | None, file_path: str | None) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if file_path:
        payload = json.loads(Path(file_path).read_text(encoding="utf-8"))
    if raw:
        raw_payload = json.loads(raw)
        if not isinstance(raw_payload, dict):
            raise click.ClickException("Context JSON must decode to an object.")
        payload.update(raw_payload)
    return payload


def _merge_context(
    base: dict[str, Any],
    *,
    route: str | None,
    entity_type: str | None,
    entity_id: int | None,
) -> dict[str, Any]:
    merged = dict(base)
    if route is not None:
        merged["route"] = route
    if entity_type is not None:
        merged["entity_type"] = entity_type
    if entity_id is not None:
        merged["entity_id"] = entity_id
    return merged


def _render_key_values(payload: dict[str, Any], ordered_keys: list[str]) -> None:
    for key in ordered_keys:
        if key in payload and payload[key] is not None:
            click.echo(f"{key}: {payload[key]}")


def _format_price(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"${value:,.0f}"
    return str(value or "")


@dataclass
class CLIContext:
    json_mode: bool
    base_url: str
    timeout: float
    session_path: Path
    session: SessionState
    api: APIClient

    def persist(self) -> None:
        self.session.base_url = self.base_url
        save_session_state(self.session, self.session_path)

    def emit(self, payload: Any) -> None:
        if self.json_mode:
            click.echo(_json_dump(payload))
            return
        if isinstance(payload, str):
            click.echo(payload)
            return
        click.echo(_json_dump(payload))


pass_cli = click.make_pass_decorator(CLIContext)


def _human_sessions(items: list[dict[str, Any]]) -> None:
    if not items:
        click.echo("No assistant sessions found.")
        return
    click.echo("id                                    title                           route             active_run")
    click.echo("------------------------------------  ------------------------------  ----------------  ----------")
    for item in items:
        click.echo(
            f"{str(item.get('id', ''))[:36]:<36}  "
            f"{str(item.get('title') or '')[:30]:<30}  "
            f"{str(item.get('route') or '')[:16]:<16}  "
            f"{str(item.get('active_run_status') or '')[:10]}"
        )


def _human_action_cards(actions: list[dict[str, Any]]) -> None:
    if not actions:
        return
    click.echo("\nActions:")
    for action in actions:
        status = action.get("status") or "unknown"
        click.echo(f"- [{status}] {action.get('title')}: {action.get('description')}")


def _human_agent_run(run: dict[str, Any]) -> None:
    goal = run.get("goal") or {}
    state = run.get("state") or {}
    summary = run.get("summary") or {}
    click.echo("\nAgent run:")
    click.echo(f"  goal: {goal.get('type')} - {goal.get('goal')}")
    click.echo(f"  status: {state.get('status')}")
    if summary.get("title"):
        click.echo(f"  summary: {summary.get('title')}")
    for section_name in ("completed", "auto_actions", "pending_approval", "insights", "next_steps"):
        values = summary.get(section_name) or []
        if values:
            click.echo(f"  {section_name.replace('_', ' ')}:")
            for value in values:
                click.echo(f"    - {value}")


def _render_assistant_message(message: dict[str, Any], *, json_mode: bool) -> None:
    if json_mode:
        click.echo(_json_dump(message))
        return
    click.echo(message.get("content", ""))
    suggested_prompts = message.get("suggested_prompts") or []
    if suggested_prompts:
        click.echo("\nSuggested prompts:")
        for prompt in suggested_prompts:
            click.echo(f"- {prompt}")
    _human_action_cards(message.get("actions") or [])
    agent_run = message.get("agent_run")
    if agent_run:
        _human_agent_run(agent_run)


def _stateful_session_id(ctx: CLIContext, provided_session_id: str | None, new_session: bool) -> str | None:
    if provided_session_id:
        return provided_session_id
    if new_session:
        return None
    return ctx.session.current_assistant_session_id


@click.group(invoke_without_command=True)
@click.option("--base-url", default=DEFAULT_BASE_URL, show_default=True, help="Backend API base URL.")
@click.option("--session-file", type=click.Path(dir_okay=False, path_type=Path), default=default_session_path, show_default=True, help="CLI session state file.")
@click.option("--timeout", type=float, default=30.0, show_default=True, help="HTTP timeout in seconds.")
@click.option("--json", "json_mode", is_flag=True, help="Emit machine-readable JSON.")
@click.version_option(__version__)
@click.pass_context
def cli(click_ctx: click.Context, base_url: str, session_file: Path, timeout: float, json_mode: bool) -> None:
    session = load_session_state(session_file)
    effective_base_url = session.base_url if base_url == DEFAULT_BASE_URL and session.base_url else base_url
    api = APIClient(effective_base_url, token=session.access_token, timeout=timeout)
    click_ctx.obj = CLIContext(
        json_mode=json_mode,
        base_url=effective_base_url,
        timeout=timeout,
        session_path=session_file,
        session=session,
        api=api,
    )
    if click_ctx.invoked_subcommand is None:
        click_ctx.invoke(repl)


@cli.command()
@pass_cli
def repl(ctx: CLIContext) -> None:
    skin = ReplSkin("cli-anything-realestateagent-ai", version=__version__)
    skin.print_banner()
    skin.help(
        {
            "auth login --email ...": "Authenticate and save the API token",
            "auth me": "Show the current authenticated user",
            "health": "Check backend health",
            "assistant ask \"...\"": "Send a prompt using the saved assistant session",
            "assistant sessions": "List assistant sessions",
            "assistant runs active": "Show the active agent run for the current session",
            "leads list": "List CRM leads",
            "listings list": "List listings",
            "tasks list": "List tasks",
            "downloads list": "List managed downloads",
            "mail status": "Show connected mail providers",
        }
    )
    prompt_session = skin.create_prompt_session()
    while True:
        try:
            line = skin.get_input(prompt_session, project_name=ctx.session.current_assistant_session_id, modified=False).strip()
        except (EOFError, KeyboardInterrupt):
            click.echo()
            skin.print_goodbye()
            return
        if not line:
            continue
        if line.lower() in {"exit", "quit"}:
            skin.print_goodbye()
            return
        if line.lower() == "help":
            skin.help(
                {
                    "auth login --email ...": "Authenticate and save the API token",
                    "assistant ask \"...\"": "Send a prompt",
                    "assistant sessions": "List assistant sessions",
                    "leads list": "List leads",
                    "listings list": "List listings",
                    "tasks list": "List tasks",
                    "downloads list": "List downloads",
                    "mail status": "Show mail providers",
                }
            )
            continue
        try:
            args = ["--base-url", ctx.base_url, "--session-file", str(ctx.session_path)]
            if ctx.json_mode:
                args.append("--json")
            args.extend(shlex.split(line))
            cli.main(args=args, standalone_mode=False)
        except SystemExit as exc:
            if exc.code not in {0, None}:
                skin.error(f"Command exited with status {exc.code}")
        except click.ClickException as exc:
            skin.error(exc.format_message())
        except APIError as exc:
            skin.error(str(exc))
        except Exception as exc:  # pragma: no cover - interactive fallback
            skin.error(str(exc))


@cli.command()
@pass_cli
def health(ctx: CLIContext) -> None:
    payload = ctx.api.get("/health")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"status: {payload.get('status', 'unknown')}")


@cli.group()
def auth() -> None:
    """Authentication commands."""


@auth.command("login")
@click.option("--email", default=DEFAULT_LOGIN_EMAIL, show_default=True, prompt=False, help="User email.")
@click.option("--password", default=DEFAULT_LOGIN_PASSWORD, show_default=False, prompt=False, hide_input=False, help="User password.")
@pass_cli
def auth_login(ctx: CLIContext, email: str, password: str) -> None:
    payload = ctx.api.post("/auth/login", json_body={"email": email, "password": password})
    ctx.session.access_token = payload.get("access_token")
    ctx.session.user = payload.get("user")
    ctx.api.set_token(ctx.session.access_token)
    ctx.persist()
    if ctx.json_mode:
        ctx.emit(payload)
        return
    user = payload.get("user") or {}
    click.echo(f"Logged in as {user.get('full_name') or user.get('username') or user.get('email')}.")


@auth.command("me")
@pass_cli
def auth_me(ctx: CLIContext) -> None:
    payload = ctx.api.get("/auth/me")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    user = payload.get("user") or {}
    _render_key_values(
        {
            "id": user.get("id"),
            "username": user.get("username"),
            "full_name": user.get("full_name"),
            "email": user.get("email"),
            "team_id": user.get("team_id"),
            "role": user.get("role"),
        },
        ["id", "username", "full_name", "email", "team_id", "role"],
    )


@auth.command("logout")
@pass_cli
def auth_logout(ctx: CLIContext) -> None:
    payload = ctx.api.post("/auth/logout", json_body={})
    ctx.session.clear_auth()
    ctx.persist()
    ctx.api.set_token(None)
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo("Logged out.")


@cli.group()
def assistant() -> None:
    """Assistant and runtime commands."""


@assistant.command("sessions")
@pass_cli
def assistant_sessions(ctx: CLIContext) -> None:
    payload = ctx.api.get("/assistant/sessions")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _human_sessions(payload)


@assistant.command("session-new")
@click.option("--title", default=None, help="Optional session title.")
@click.option("--route", default=None, help="Optional route hint.")
@click.option("--entity-context-json", default=None, help="Raw entity context JSON object.")
@click.option("--entity-context-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="Path to entity context JSON.")
@pass_cli
def assistant_session_new(ctx: CLIContext, title: str | None, route: str | None, entity_context_json: str | None, entity_context_file: Path | None) -> None:
    entity_context = _load_json_value(entity_context_json, str(entity_context_file) if entity_context_file else None)
    payload = ctx.api.post(
        "/assistant/sessions",
        json_body={
            "title": title,
            "route": route,
            "entity_context": entity_context,
        },
    )
    ctx.session.current_assistant_session_id = payload.get("id")
    ctx.persist()
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Created assistant session {payload.get('id')}.")


@assistant.command("session-show")
@click.argument("session_id", required=False)
@pass_cli
def assistant_session_show(ctx: CLIContext, session_id: str | None) -> None:
    target_id = session_id or ctx.session.current_assistant_session_id
    if not target_id:
        raise click.ClickException("No session id provided and no current assistant session is saved.")
    payload = ctx.api.get(f"/assistant/sessions/{target_id}")
    ctx.session.current_assistant_session_id = target_id
    ctx.persist()
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Session: {payload.get('title') or payload.get('id')}")
    click.echo(f"Route: {payload.get('route') or ''}")
    messages = payload.get("messages") or []
    click.echo(f"Messages: {len(messages)}")


@assistant.command("ask")
@click.argument("prompt")
@click.option("--session-id", default=None, help="Assistant session id.")
@click.option("--new-session", is_flag=True, help="Start a new session for this prompt.")
@click.option("--title", default=None, help="Title for a newly created session.")
@click.option("--route", default=None, help="Route hint for the prompt context.")
@click.option("--entity-type", default=None, help="Entity type for prompt context.")
@click.option("--entity-id", type=int, default=None, help="Entity id for prompt context.")
@click.option("--provider", default=None, help="Selected assistant provider.")
@click.option("--model", default=None, help="Selected assistant model.")
@click.option("--context-json", default=None, help="Raw AssistantContext JSON object.")
@click.option("--context-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="Path to AssistantContext JSON.")
@pass_cli
def assistant_ask(
    ctx: CLIContext,
    prompt: str,
    session_id: str | None,
    new_session: bool,
    title: str | None,
    route: str | None,
    entity_type: str | None,
    entity_id: int | None,
    provider: str | None,
    model: str | None,
    context_json: str | None,
    context_file: Path | None,
) -> None:
    session_id = _stateful_session_id(ctx, session_id, new_session)
    context = _merge_context(
        _load_json_value(context_json, str(context_file) if context_file else None),
        route=route,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    if not session_id:
        session_payload = ctx.api.post(
            "/assistant/sessions",
            json_body={
                "title": title,
                "route": context.get("route"),
                "entity_context": context,
            },
        )
        session_id = session_payload["id"]
    payload = ctx.api.post(
        f"/assistant/sessions/{session_id}/messages",
        json_body={
            "content": prompt,
            "context": context or None,
            "selected_provider": provider,
            "selected_model": model,
            "attachment_ids": [],
        },
    )
    ctx.session.current_assistant_session_id = session_id
    agent_run = payload.get("agent_run") or {}
    if agent_run.get("id"):
        ctx.session.last_agent_run_id = agent_run["id"]
    ctx.persist()
    _render_assistant_message(payload, json_mode=ctx.json_mode)


@assistant.group("runs")
def assistant_runs() -> None:
    """Inspect and decide agent runs."""


@assistant_runs.command("active")
@click.argument("session_id", required=False)
@pass_cli
def assistant_runs_active(ctx: CLIContext, session_id: str | None) -> None:
    target_id = session_id or ctx.session.current_assistant_session_id
    if not target_id:
        raise click.ClickException("No session id provided and no current assistant session is saved.")
    payload = ctx.api.get(f"/assistant/sessions/{target_id}/runs/active")
    if payload and payload.get("id"):
        ctx.session.current_assistant_session_id = target_id
        ctx.session.last_agent_run_id = payload["id"]
        ctx.persist()
    if ctx.json_mode:
        ctx.emit(payload)
        return
    if not payload:
        click.echo("No active agent run.")
        return
    _human_agent_run(payload)


@assistant_runs.command("get")
@click.argument("run_id", required=False)
@click.option("--session-id", default=None, help="Assistant session id.")
@pass_cli
def assistant_runs_get(ctx: CLIContext, run_id: str | None, session_id: str | None) -> None:
    target_session = session_id or ctx.session.current_assistant_session_id
    target_run = run_id or ctx.session.last_agent_run_id
    if not target_session or not target_run:
        raise click.ClickException("A session id and run id are required unless both are already saved in session state.")
    payload = ctx.api.get(f"/assistant/sessions/{target_session}/runs/{target_run}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _human_agent_run(payload)


@assistant_runs.command("decide")
@click.argument("decision", type=click.Choice(["confirm", "edit", "skip", "cancel", "safe_only"]))
@click.option("--run-id", default=None, help="Agent run id.")
@click.option("--session-id", default=None, help="Assistant session id.")
@click.option("--target-step-id", default=None, help="Optional target step id.")
@click.option("--updates-json", default=None, help="Raw updates JSON object.")
@click.option("--updates-file", type=click.Path(exists=True, dir_okay=False, path_type=Path), default=None, help="Path to updates JSON.")
@pass_cli
def assistant_runs_decide(
    ctx: CLIContext,
    decision: str,
    run_id: str | None,
    session_id: str | None,
    target_step_id: str | None,
    updates_json: str | None,
    updates_file: Path | None,
) -> None:
    target_session = session_id or ctx.session.current_assistant_session_id
    target_run = run_id or ctx.session.last_agent_run_id
    if not target_session or not target_run:
        raise click.ClickException("A session id and run id are required unless both are already saved in session state.")
    updates = _load_json_value(updates_json, str(updates_file) if updates_file else None)
    payload = ctx.api.post(
        f"/assistant/sessions/{target_session}/runs/{target_run}/decision",
        json_body={
            "decision": decision,
            "target_step_id": target_step_id,
            "updates": updates,
        },
    )
    if payload.get("id"):
        ctx.session.last_agent_run_id = payload["id"]
        ctx.persist()
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _human_agent_run(payload)


@cli.group()
def leads() -> None:
    """Lead commands."""


@leads.command("list")
@click.option("--limit", type=int, default=20, show_default=True)
@pass_cli
def leads_list(ctx: CLIContext, limit: int) -> None:
    payload = ctx.api.get("/leads", params={"limit": limit})
    if ctx.json_mode:
        ctx.emit(payload)
        return
    if not payload:
        click.echo("No leads found.")
        return
    click.echo("id   name                        stage         heat   email                           next action")
    click.echo("---  --------------------------  ------------  -----  ------------------------------  ------------------------------")
    for item in payload[:limit]:
        click.echo(
            f"{str(item.get('id', '')):<3}  "
            f"{str(item.get('name', ''))[:26]:<26}  "
            f"{str(item.get('stage', ''))[:12]:<12}  "
            f"{str(item.get('heat_score', ''))[:5]:<5}  "
            f"{str(item.get('email') or '')[:30]:<30}  "
            f"{str(item.get('next_best_action') or '')[:30]}"
        )


@leads.command("get")
@click.argument("lead_id", type=int)
@pass_cli
def leads_get(ctx: CLIContext, lead_id: int) -> None:
    payload = ctx.api.get(f"/leads/{lead_id}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _render_key_values(
        {
            "id": payload.get("id"),
            "name": payload.get("name"),
            "stage": payload.get("stage"),
            "email": payload.get("email"),
            "phone": payload.get("phone"),
            "budget": payload.get("budget"),
            "property_address": payload.get("property_address"),
            "next_best_action": payload.get("next_best_action"),
        },
        ["id", "name", "stage", "email", "phone", "budget", "property_address", "next_best_action"],
    )


@cli.group()
def listings() -> None:
    """Listing commands."""


@listings.command("list")
@click.option("--limit", type=int, default=20, show_default=True)
@pass_cli
def listings_list(ctx: CLIContext, limit: int) -> None:
    payload = ctx.api.get("/listings")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    if not payload:
        click.echo("No listings found.")
        return
    click.echo("id   address                       price        status       city")
    click.echo("---  ----------------------------  -----------  -----------  ----------------")
    for item in payload[:limit]:
        click.echo(
            f"{str(item.get('id', '')):<3}  "
            f"{str(item.get('address', ''))[:28]:<28}  "
            f"{_format_price(item.get('price')):<11}  "
            f"{str(item.get('status', ''))[:11]:<11}  "
            f"{str(item.get('city') or '')[:16]}"
        )


@listings.command("get")
@click.argument("listing_id", type=int)
@pass_cli
def listings_get(ctx: CLIContext, listing_id: int) -> None:
    payload = ctx.api.get(f"/listings/{listing_id}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _render_key_values(
        {
            "id": payload.get("id"),
            "address": payload.get("address"),
            "price": _format_price(payload.get("price")),
            "property_type": payload.get("property_type"),
            "beds": payload.get("beds") or payload.get("bedrooms"),
            "baths": payload.get("baths") or payload.get("bathrooms"),
            "sqft": payload.get("sqft") or payload.get("square_feet"),
            "city": payload.get("city"),
            "status": payload.get("status"),
        },
        ["id", "address", "price", "property_type", "beds", "baths", "sqft", "city", "status"],
    )


@cli.group()
def tasks() -> None:
    """Task commands."""


@tasks.command("list")
@click.option("--status", default=None, help="Filter by status.")
@click.option("--due-today", is_flag=True, help="Only show tasks due today.")
@click.option("--related-entity-type", default=None, help="Filter by related entity type.")
@click.option("--related-entity-id", type=int, default=None, help="Filter by related entity id.")
@pass_cli
def tasks_list(
    ctx: CLIContext,
    status: str | None,
    due_today: bool,
    related_entity_type: str | None,
    related_entity_id: int | None,
) -> None:
    payload = ctx.api.get(
        "/tasks",
        params={
            "status": status,
            "due_today": "true" if due_today else None,
            "related_entity_type": related_entity_type,
            "related_entity_id": related_entity_id,
        },
    )
    if ctx.json_mode:
        ctx.emit(payload)
        return
    if not payload:
        click.echo("No tasks found.")
        return
    click.echo("id   title                         status       priority  due date")
    click.echo("---  ----------------------------  -----------  --------  ------------------------")
    for item in payload:
        click.echo(
            f"{str(item.get('id', '')):<3}  "
            f"{str(item.get('title', ''))[:28]:<28}  "
            f"{str(item.get('status', ''))[:11]:<11}  "
            f"{str(item.get('priority', ''))[:8]:<8}  "
            f"{str(item.get('due_date') or '')[:24]}"
        )


@tasks.command("get")
@click.argument("task_id", type=int)
@pass_cli
def tasks_get(ctx: CLIContext, task_id: int) -> None:
    payload = ctx.api.get(f"/tasks/{task_id}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _render_key_values(
        {
            "id": payload.get("id"),
            "title": payload.get("title"),
            "status": payload.get("status"),
            "priority": payload.get("priority"),
            "due_date": payload.get("due_date"),
            "related_entity_type": payload.get("related_entity_type"),
            "related_entity_id": payload.get("related_entity_id"),
            "notes": payload.get("notes"),
        },
        ["id", "title", "status", "priority", "due_date", "related_entity_type", "related_entity_id", "notes"],
    )


@tasks.command("create")
@click.option("--title", required=True, help="Task title.")
@click.option("--due-date", default=None, help="ISO due date.")
@click.option("--priority", default="medium", show_default=True)
@click.option("--status", default="open", show_default=True)
@click.option("--notes", default=None)
@click.option("--related-entity-type", default=None)
@click.option("--related-entity-id", type=int, default=None)
@pass_cli
def tasks_create(
    ctx: CLIContext,
    title: str,
    due_date: str | None,
    priority: str,
    status: str,
    notes: str | None,
    related_entity_type: str | None,
    related_entity_id: int | None,
) -> None:
    payload = ctx.api.post(
        "/tasks",
        json_body={
            "title": title,
            "due_date": due_date,
            "priority": priority,
            "status": status,
            "notes": notes,
            "related_entity_type": related_entity_type,
            "related_entity_id": related_entity_id,
        },
    )
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Created task {payload.get('id')}: {payload.get('title')}")


@tasks.command("update")
@click.argument("task_id", type=int)
@click.option("--title", default=None)
@click.option("--due-date", default=None)
@click.option("--priority", default=None)
@click.option("--status", default=None)
@click.option("--notes", default=None)
@pass_cli
def tasks_update(
    ctx: CLIContext,
    task_id: int,
    title: str | None,
    due_date: str | None,
    priority: str | None,
    status: str | None,
    notes: str | None,
) -> None:
    update_payload = {
        "title": title,
        "due_date": due_date,
        "priority": priority,
        "status": status,
        "notes": notes,
    }
    payload = ctx.api.put(f"/tasks/{task_id}", json_body={key: value for key, value in update_payload.items() if value is not None})
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Updated task {payload.get('id')}: {payload.get('title')}")


@cli.group()
def downloads() -> None:
    """Managed download commands."""


@downloads.command("list")
@click.option("--query", "query_text", default=None, help="Search term.")
@click.option("--category", default=None, help="Download category.")
@click.option("--source", default=None, help="Download source label.")
@click.option("--limit", type=int, default=20, show_default=True)
@pass_cli
def downloads_list(ctx: CLIContext, query_text: str | None, category: str | None, source: str | None, limit: int) -> None:
    payload = ctx.api.get("/downloads", params={"q": query_text, "category": category, "source": source, "limit": limit})
    items = payload.get("items", [])
    if ctx.json_mode:
        ctx.emit(payload)
        return
    if not items:
        click.echo("No downloads found.")
        return
    click.echo("id                                    filename                         category      source")
    click.echo("------------------------------------  ------------------------------  ------------  ----------------")
    for item in items:
        click.echo(
            f"{str(item.get('id', ''))[:36]:<36}  "
            f"{str(item.get('filename', ''))[:30]:<30}  "
            f"{str(item.get('category', ''))[:12]:<12}  "
            f"{str(item.get('source_label', ''))[:16]}"
        )


@downloads.command("get")
@click.argument("download_id")
@pass_cli
def downloads_get(ctx: CLIContext, download_id: str) -> None:
    payload = ctx.api.get(f"/downloads/{download_id}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _render_key_values(
        {
            "id": payload.get("id"),
            "filename": payload.get("filename"),
            "mime_type": payload.get("mime_type"),
            "file_size": payload.get("file_size"),
            "category": payload.get("category"),
            "source_label": payload.get("source_label"),
            "app_url": payload.get("app_url"),
        },
        ["id", "filename", "mime_type", "file_size", "category", "source_label", "app_url"],
    )


@downloads.command("fetch")
@click.argument("download_id")
@click.option("--output", "output_path", type=click.Path(dir_okay=False, path_type=Path), required=True, help="Output file path.")
@click.option("--inline", is_flag=True, help="Request inline disposition instead of attachment.")
@pass_cli
def downloads_fetch(ctx: CLIContext, download_id: str, output_path: Path, inline: bool) -> None:
    payload = ctx.api.download(
        f"/downloads/{download_id}/file",
        output_path=str(output_path),
        params={"disposition": "inline" if inline else "attachment"},
    )
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Saved {download_id} to {output_path}")


@downloads.command("attach")
@click.argument("download_id")
@click.option("--draft-id", default=None, help="Existing draft id.")
@click.option("--to-email", default=None, help="Recipient when creating a new draft.")
@click.option("--subject", default=None, help="Subject when creating a new draft.")
@click.option("--body", default=None, help="Body when creating a new draft.")
@pass_cli
def downloads_attach(
    ctx: CLIContext,
    download_id: str,
    draft_id: str | None,
    to_email: str | None,
    subject: str | None,
    body: str | None,
) -> None:
    payload = ctx.api.post(
        f"/downloads/{download_id}/attach",
        json_body={
            "draft_id": draft_id,
            "to_email": to_email,
            "subject": subject,
            "body": body,
        },
    )
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Attached download to draft {payload.get('id')}.")


@cli.group()
def mail() -> None:
    """Mail integration commands."""


@mail.command("status")
@pass_cli
def mail_status(ctx: CLIContext) -> None:
    payload = ctx.api.get("/integrations/mail")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    providers = payload.get("providers") or []
    if not providers:
        click.echo("No mail providers configured.")
        return
    click.echo("provider   connected  configured  account")
    click.echo("---------  ---------  ----------  ------------------------------")
    for item in providers:
        click.echo(
            f"{str(item.get('provider', '')):<9}  "
            f"{str(bool(item.get('connected'))):<9}  "
            f"{str(bool(item.get('configured'))):<10}  "
            f"{str(item.get('account_email') or '')[:30]}"
        )


@mail.command("messages")
@click.option("--provider", type=click.Choice(["gmail", "outlook"]), default=None)
@click.option("--folder", type=click.Choice(["inbox", "sent"]), default="inbox", show_default=True)
@click.option("--limit", type=int, default=10, show_default=True)
@click.option("--query", default=None, help="Search query.")
@pass_cli
def mail_messages(ctx: CLIContext, provider: str | None, folder: str, limit: int, query: str | None) -> None:
    payload = ctx.api.get("/integrations/mail/messages", params={"provider": provider, "folder": folder, "limit": limit, "q": query})
    if ctx.json_mode:
        ctx.emit(payload)
        return
    messages = payload.get("messages") or []
    if not messages:
        click.echo("No messages found.")
        return
    click.echo(f"provider: {payload.get('provider') or ''}  account: {payload.get('account_email') or ''}")
    click.echo("subject                         from                            received")
    click.echo("------------------------------  ------------------------------  ------------------------")
    for item in messages:
        click.echo(
            f"{str(item.get('subject') or '')[:30]:<30}  "
            f"{str(item.get('from_') or '')[:30]:<30}  "
            f"{str(item.get('received_at') or '')[:24]}"
        )


@mail.group("drafts")
def mail_drafts() -> None:
    """Mail draft commands."""


@mail_drafts.command("list")
@click.option("--limit", type=int, default=20, show_default=True)
@pass_cli
def mail_drafts_list(ctx: CLIContext, limit: int) -> None:
    payload = ctx.api.get("/integrations/mail/drafts", params={"limit": limit})
    drafts = payload.get("drafts") or []
    if ctx.json_mode:
        ctx.emit(payload)
        return
    if not drafts:
        click.echo("No drafts found.")
        return
    click.echo("id                                    to                             status       subject")
    click.echo("------------------------------------  ------------------------------  -----------  ------------------------------")
    for draft in drafts:
        click.echo(
            f"{str(draft.get('id', ''))[:36]:<36}  "
            f"{str(draft.get('to_email') or '')[:30]:<30}  "
            f"{str(draft.get('status') or '')[:11]:<11}  "
            f"{str(draft.get('subject') or '')[:30]}"
        )


@mail_drafts.command("get")
@click.argument("draft_id")
@pass_cli
def mail_drafts_get(ctx: CLIContext, draft_id: str) -> None:
    payload = ctx.api.get(f"/integrations/mail/drafts/{draft_id}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    _render_key_values(
        {
            "id": payload.get("id"),
            "to_email": payload.get("to_email"),
            "subject": payload.get("subject"),
            "status": payload.get("status"),
            "tone": payload.get("tone"),
            "related_entity_type": payload.get("related_entity_type"),
            "related_entity_id": payload.get("related_entity_id"),
        },
        ["id", "to_email", "subject", "status", "tone", "related_entity_type", "related_entity_id"],
    )


@mail_drafts.command("create")
@click.option("--draft-id", default=None, help="Existing draft id to update.")
@click.option("--to-email", default=None, help="Recipient address.")
@click.option("--subject", required=True, help="Draft subject.")
@click.option("--body", required=True, help="Draft body.")
@click.option("--tone", default=None, help="Draft tone.")
@click.option("--related-entity-type", default=None)
@click.option("--related-entity-id", type=int, default=None)
@pass_cli
def mail_drafts_create(
    ctx: CLIContext,
    draft_id: str | None,
    to_email: str | None,
    subject: str,
    body: str,
    tone: str | None,
    related_entity_type: str | None,
    related_entity_id: int | None,
) -> None:
    payload = ctx.api.post(
        "/integrations/mail/drafts",
        json_body={
            "draft_id": draft_id,
            "to_email": to_email,
            "subject": subject,
            "body": body,
            "tone": tone,
            "related_entity_type": related_entity_type,
            "related_entity_id": related_entity_id,
        },
    )
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Saved draft {payload.get('id')}: {payload.get('subject')}")


@mail_drafts.command("send")
@click.argument("draft_id")
@click.option("--provider", type=click.Choice(["gmail", "outlook"]), default=None)
@pass_cli
def mail_drafts_send(ctx: CLIContext, draft_id: str, provider: str | None) -> None:
    payload = ctx.api.post(f"/integrations/mail/drafts/{draft_id}/send", params={"provider": provider})
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Sent draft {draft_id} via {payload.get('provider')}.")
    if payload.get("web_link"):
        click.echo(f"Web link: {payload.get('web_link')}")


@mail_drafts.command("delete")
@click.argument("draft_id")
@pass_cli
def mail_drafts_delete(ctx: CLIContext, draft_id: str) -> None:
    payload = ctx.api.delete(f"/integrations/mail/drafts/{draft_id}")
    if ctx.json_mode:
        ctx.emit(payload)
        return
    click.echo(f"Deleted draft {payload.get('id')}.")


if __name__ == "__main__":
    cli()
