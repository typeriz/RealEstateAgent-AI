from __future__ import annotations

from pathlib import Path
from typing import Iterable

import click

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.history import FileHistory
except Exception:  # pragma: no cover - fallback path
    PromptSession = None  # type: ignore
    FileHistory = None  # type: ignore


class ReplSkin:
    def __init__(self, software_name: str, version: str = "0.1.0"):
        self.software_name = software_name
        self.version = version
        self.package_dir = Path(__file__).resolve().parents[1]
        self.skill_path = self.package_dir / "skills" / "SKILL.md"

    def print_banner(self) -> None:
        click.secho(f"{self.software_name} CLI v{self.version}", fg="cyan", bold=True)
        click.echo("Stateful REPL for the RealEstateAgent AI backend.")
        if self.skill_path.exists():
            click.echo(f"Skill: {self.skill_path}")
        click.echo("Type 'help' for commands or 'exit' to quit.\n")

    def create_prompt_session(self):
        if PromptSession is None:
            return None
        history_path = self.package_dir / ".repl-history"
        history_path.parent.mkdir(parents=True, exist_ok=True)
        return PromptSession(history=FileHistory(str(history_path)))

    def get_input(self, prompt_session, *, project_name: str | None = None, modified: bool = False) -> str:
        prompt = f"{self.software_name}"
        if project_name:
            prompt += f"[{project_name}]"
        if modified:
            prompt += "*"
        prompt += "> "
        if prompt_session is None:
            return input(prompt)
        return prompt_session.prompt(prompt)

    def help(self, commands_dict: dict[str, str]) -> None:
        self.info("Commands")
        for command, description in commands_dict.items():
            click.echo(f"  {command:<24} {description}")

    def success(self, message: str) -> None:
        click.secho(f"OK: {message}", fg="green")

    def error(self, message: str) -> None:
        click.secho(f"ERROR: {message}", fg="red", err=True)

    def warning(self, message: str) -> None:
        click.secho(f"WARN: {message}", fg="yellow")

    def info(self, message: str) -> None:
        click.secho(message, fg="blue")

    def status(self, key: str, value: str) -> None:
        click.echo(f"{key}: {value}")

    def table(self, headers: list[str], rows: Iterable[Iterable[object]]) -> None:
        rendered_rows = [[str(cell) for cell in row] for row in rows]
        widths = [len(header) for header in headers]
        for row in rendered_rows:
            for index, cell in enumerate(row):
                widths[index] = max(widths[index], len(cell))
        header_line = "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
        divider = "  ".join("-" * widths[index] for index in range(len(headers)))
        click.echo(header_line)
        click.echo(divider)
        for row in rendered_rows:
            click.echo("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))

    def progress(self, current: int, total: int, label: str) -> None:
        click.echo(f"[{current}/{total}] {label}")

    def print_goodbye(self) -> None:
        click.echo("Goodbye.")
