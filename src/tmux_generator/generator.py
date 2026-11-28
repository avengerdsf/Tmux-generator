from __future__ import annotations

from dataclasses import dataclass, field
from itertools import count
from pathlib import Path
import base64
import json
import re
import stat

PROJECT_METADATA_PREFIX = "# tmux-generator-project: "
PROJECT_METADATA_VERSION = 1


@dataclass
class QuickCommandOptions:
    enabled: bool = False
    start: str = ""
    stop: str = ""


@dataclass
class ExportOptions:
    kind: str
    directory: Path | str
    quick: QuickCommandOptions = field(default_factory=QuickCommandOptions)
    bin_dir: Path | str | None = None
    previous_quick: QuickCommandOptions | None = None


@dataclass
class ExportResult:
    files: list[Path]
    quick_commands: list[Path]
    quick: QuickCommandOptions


def shell_quote(value: object) -> str:
    return "'" + str(value).replace("'", "'\"'\"'") + "'"


def tmux_target(value: str) -> str:
    return f'"{value}"' if value.startswith("$") else shell_quote(value)


def sanitize_command_name(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", str(value or "").strip()).lstrip("_")
    return cleaned or fallback


def session_name(config: dict) -> str:
    return sanitize_command_name(str(config.get("session") or "tmux_session"), "tmux_session")


def resolve_quick_commands(config: dict, quick: QuickCommandOptions) -> QuickCommandOptions:
    start = sanitize_command_name(quick.start, session_name(config))
    stop = sanitize_command_name(quick.stop, "kill-" + start)
    return QuickCommandOptions(enabled=quick.enabled, start=start, stop=stop)


def delete_quick_command_name(quick: QuickCommandOptions) -> str:
    return "del-" + quick.start


def _quick_dict(quick: QuickCommandOptions) -> dict:
    return {"enabled": quick.enabled, "start": quick.start, "stop": quick.stop}


def _quick_from_dict(value: dict | None) -> QuickCommandOptions:
    value = value or {}
    return QuickCommandOptions(enabled=bool(value.get("enabled", False)), start=str(value.get("start", "")), stop=str(value.get("stop", "")))


def project_metadata(config: dict, quick: QuickCommandOptions) -> str:
    payload = {"version": PROJECT_METADATA_VERSION, "config": config, "quick": _quick_dict(quick)}
    encoded = base64.b64encode(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii")
    return PROJECT_METADATA_PREFIX + encoded


def import_script(script: str) -> dict:
    for line in script.splitlines():
        if not line.startswith(PROJECT_METADATA_PREFIX):
            continue
        encoded = line[len(PROJECT_METADATA_PREFIX) :].strip()
        try:
            payload = json.loads(base64.b64decode(encoded.encode("ascii"), validate=True).decode("utf-8"))
        except (ValueError, json.JSONDecodeError) as exc:
            raise ValueError("invalid tmux-generator metadata") from exc
        if payload.get("version") != PROJECT_METADATA_VERSION or not isinstance(payload.get("config"), dict) or not isinstance(payload.get("quick"), dict):
            raise ValueError("invalid tmux-generator metadata")
        quick = _quick_from_dict(payload["quick"])
        return {"config": payload["config"], "quick": _quick_dict(quick), "previous_quick": _quick_dict(quick)}
    raise ValueError("unsupported tmux-generator script")


def _split_weights(node: dict) -> list[int]:
    children = node.get("children") or []
    if len(children) == 2:
        ratio = max(1, min(99, int(node.get("ratio", 50))))
        return [ratio, 100 - ratio]
    return [1] * len(children)


def _pane_rects(node: dict, rect: tuple[float, float, float, float], result: list[dict]) -> list[dict]:
    if node.get("type") == "pane":
        result.append({"id": node.get("id", ""), "pane": node, "rect": rect})
        return result
    children = node.get("children") or []
    weights = _split_weights(node)
    total = sum(weights)
    x, y, w, h = rect
    offset = 0.0
    for child, weight in zip(children, weights):
        share = weight / total
        if node.get("direction", "row") == "row":
            _pane_rects(child, (x + w * offset, y, w * share, h), result)
        else:
            _pane_rects(child, (x, y + h * offset, w, h * share), result)
        offset += share
    return result


def ordered_panes(window: dict) -> list[dict]:
    rects = _pane_rects(window.get("layout") or {}, (0, 0, 1, 1), [])
    rects.sort(key=lambda item: (round(item["rect"][0], 6), round(item["rect"][1], 6), item["id"]))
    return [{**item, "order": index + 1} for index, item in enumerate(rects)]


def _pane_order_map(window: dict) -> dict[str, int]:
    return {item["id"]: item["order"] for item in ordered_panes(window)}


def _pane_order_label(order: int) -> str:
    return str(order).zfill(2)


def _yaml_node(node: dict, window: dict, indent: int = 0) -> list[str]:
    sp = " " * indent
    if node.get("type") == "pane":
        order = _pane_order_map(window).get(node.get("id", ""), 0)
        return [
            f"{sp}- type: pane",
            f"{sp}  order: {order}",
            f"{sp}  id: {node.get('id', '')}",
            f"{sp}  title: {json.dumps(node.get('title', ''), ensure_ascii=False)}",
            f"{sp}  command: {json.dumps(node.get('command', ''), ensure_ascii=False)}",
            *([f"{sp}  ready_command: {json.dumps(node['ready_command'], ensure_ascii=False)}"] if node.get("ready_command") else []),
        ]
    lines = [
        f"{sp}- type: split",
        f"{sp}  direction: {node.get('direction', 'row')}",
        f"{sp}  ratio: {node.get('ratio', 50)}",
        f"{sp}  children:",
    ]
    for child in node.get("children") or []:
        lines.extend(_yaml_node(child, window, indent + 4))
    return lines


def generate_yaml(config: dict, quick: QuickCommandOptions | None = None) -> str:
    quick = quick or QuickCommandOptions()
    quick = resolve_quick_commands(config, quick)
    lines = [f"session: {json.dumps(session_name(config), ensure_ascii=False)}"]
    if quick.enabled:
        delete = delete_quick_command_name(quick)
        lines.extend(
            [
                "quick_commands:",
                "  enabled: true",
                f"  start: {json.dumps(quick.start, ensure_ascii=False)}",
                f"  stop: {json.dumps(quick.stop, ensure_ascii=False)}",
                f"  delete: {json.dumps(delete, ensure_ascii=False)}",
            ]
        )
    lines.append("windows:")
    for window in config.get("windows") or []:
        lines.append(f"  - name: {json.dumps(window.get('name', 'main'), ensure_ascii=False)}")
        lines.append("    layout:")
        node_lines = _yaml_node(window.get("layout") or {"type": "pane"}, window, 6)
        node_lines[0] = node_lines[0].replace("      - ", "      root:\n        - ", 1)
        lines.extend(node_lines)
    return "\n".join(lines) + "\n"


def _pane_shell_command(node: dict) -> str:
    command = node.get("command") or ""
    ready = node.get("ready_command") or ""
    if not command.strip():
        return "bash -i"
    # A custom rcfile runs in the same interactive shell as the final prompt.
    # Keep stdin attached to the pane and preserve the original command text.
    startup = '[ ! -f "$HOME/.bashrc" ] || source "$HOME/.bashrc"\n'
    run = "eval -- " + shell_quote(command)
    if ready.strip():
        checker = 'until eval -- "$1"; do sleep 0.5; done'
        startup += (
            f"if timeout 30s bash -c {shell_quote(checker)} tmux-generator {shell_quote(ready)}; then\n"
            f"    {run}\n"
            "else\n"
            "    printf '%s\\n' 'Startup condition failed or timed out (30s); command not started.' >&2\n"
            "fi\n"
        )
    else:
        startup += run + "\n"
    launcher = "exec bash --rcfile <(printf '%s\\n' \"$1\") -i"
    return f"bash -c {shell_quote(launcher)} tmux-generator {shell_quote(startup)}"


def _tmux_node(node: dict, target: str, commands: list[str], panes: list[tuple[dict, str]], counter) -> None:
    if node.get("type") == "pane":
        panes.append((node, target))
        return
    children = node.get("children") or []
    if not children:
        panes.append((node, target))
        return
    # Split the entire parent before recursing into either child.
    targets = [target]
    weights = _split_weights(node)
    flag = "-h" if node.get("direction", "row") == "row" else "-v"
    for index in range(1, len(children)):
        child_var = f"pane_{next(counter):02d}"
        percent = max(1, min(99, round(100 * sum(weights[index:]) / sum(weights[index - 1:]))))
        commands.append(f"{child_var}=$(tmux split-window {flag} -p {percent} -t {tmux_target(targets[-1])} -P -F '#{{pane_id}}' 'sleep infinity')")
        targets.append("$" + child_var)
    for child, child_target in zip(children, targets):
        _tmux_node(child, child_target, commands, panes, counter)


def tmux_commands(config: dict, include_comments: bool = True) -> list[str]:
    windows = config.get("windows") or [{"name": "main", "layout": {"type": "pane"}}]
    session = session_name(config)
    commands: list[str] = []
    if include_comments:
        commands.extend(["# 启动命令", "# pane order: top-to-bottom first, then left-to-right"])
    counter = count(1)
    launches: list[str] = []
    first_target = ""
    for index, window in enumerate(windows):
        var = f"pane_{next(counter):02d}"
        target = "$" + var
        name = shell_quote(window.get("name", "main" if index == 0 else "window"))
        if index == 0:
            first_target = target
            commands.append(f"{var}=$(tmux new-session -d -s {shell_quote(session)} -n {name} -x \"$(tput cols 2>/dev/null || echo 80)\" -y \"$(tput lines 2>/dev/null || echo 24)\" -P -F '#{{pane_id}}' 'sleep infinity')")
            commands.append(f"tmux set-option -t {shell_quote(session)} mouse on")
        else:
            commands.append(f"{var}=$(tmux new-window -d -t {shell_quote(session + ':')} -n {name} -P -F '#{{pane_id}}' 'sleep infinity')")
        window_var = f"window_{index + 1:02d}"
        commands.append(f"{window_var}=$(tmux display-message -p -t {tmux_target(target)} '#{{window_id}}')")
        window_target = tmux_target("$" + window_var)
        commands.append(f"tmux set-window-option -t {window_target} pane-border-status top")
        commands.append(f"tmux set-window-option -t {window_target} pane-border-format {shell_quote(' [ #{@my_title} ] ')}")
        commands.append(f"tmux set-window-option -t {window_target} allow-rename off")
        panes: list[tuple[dict, str]] = []
        _tmux_node(window.get("layout") or {"type": "pane"}, target, commands, panes, counter)
        orders = _pane_order_map(window)
        for node, pane_target in panes:
            order = _pane_order_label(orders.get(node.get("id", ""), 0))
            raw_title = node.get("title") or node.get("id", "")
            title = f"[{order}] {raw_title}"
            commands.append(f"# pane {order}")
            commands.append(f"tmux set-option -p -t {tmux_target(pane_target)} @my_title {shell_quote(raw_title)}")
            commands.append(f"tmux select-pane -t {tmux_target(pane_target)} -T {shell_quote(title)}")
            launches.append(f"tmux respawn-pane -k -t {tmux_target(pane_target)} {shell_quote(_pane_shell_command(node))}")
    commands.extend(launches)
    commands.append('tmux select-window -t "$window_01"')
    commands.append(f"tmux select-pane -t {tmux_target(first_target)}")
    commands.append(f"tmux attach -t {shell_quote(session)}")
    return commands


def close_commands(config: dict) -> list[str]:
    session = session_name(config)
    return ["# 关闭命令", f"tmux has-session -t {shell_quote(session)} 2>/dev/null && tmux kill-session -t {shell_quote(session)} || true"]


def generate_script(config: dict, export_dir: str | Path, quick: QuickCommandOptions | None = None) -> str:
    quick = quick or QuickCommandOptions()
    quick = resolve_quick_commands(config, quick)
    script_path = Path(export_dir) / f"{session_name(config)}.sh"
    lines = [
        "#!/usr/bin/env bash",
        "set -e",
        project_metadata(config, quick),
        "",
        "# Generated by tmux session orchestrator demo",
        f"# Export dir: {export_dir}",
        "# Pane order: top-to-bottom first, then left-to-right",
    ]
    if quick.enabled:
        delete = delete_quick_command_name(quick)
        lines.extend(
            [
                f"# Quick start command: {quick.start}",
                f"# Quick stop command: {quick.stop}",
                f"# Quick delete command: {delete}",
                "# Install quick commands after exporting:",
                '#   mkdir -p "$HOME/.local/bin"',
                f"#   ln -sf {shell_quote(script_path)} \"$HOME/.local/bin/{quick.start}\"",
                f"#   cat > \"$HOME/.local/bin/{quick.stop}\" <<'EOF'",
                "#   #!/usr/bin/env bash",
                "#   " + close_commands(config)[1],
                "#   EOF",
                f"#   cat > \"$HOME/.local/bin/{delete}\" <<'EOF'",
                "#   #!/usr/bin/env bash",
                f"#   rm -f \"$HOME/.local/bin/{quick.start}\" \"$HOME/.local/bin/{quick.stop}\" \"$HOME/.local/bin/{delete}\"",
                "#   EOF",
                f"#   chmod +x {shell_quote(script_path)} \"$HOME/.local/bin/{quick.stop}\" \"$HOME/.local/bin/{delete}\"",
            ]
        )
    lines.extend(["", *close_commands(config)[1:], "", *tmux_commands(config, include_comments=False)])
    return "\n".join(lines) + "\n"


def export_files(config: dict, options: ExportOptions) -> ExportResult:
    if options.kind not in {"yaml", "sh", "both"}:
        raise ValueError("kind must be yaml, sh, or both")
    directory = Path(options.directory).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    session = session_name(config)
    files: list[Path] = []
    if options.kind in {"yaml", "both"}:
        path = directory / f"{session}.yaml"
        path.write_text(generate_yaml(config, options.quick), encoding="utf-8")
        files.append(path)
    if options.kind in {"sh", "both"}:
        path = directory / f"{session}.sh"
        path.write_text(generate_script(config, directory, options.quick), encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        files.append(path)
    _remove_previous_quick_commands(options)
    quick_paths = _install_quick_commands(config, files, options)
    return ExportResult(files=files, quick_commands=quick_paths, quick=resolve_quick_commands(config, options.quick))


def _remove_previous_quick_commands(options: ExportOptions) -> None:
    if not options.previous_quick or not options.previous_quick.start:
        return
    bin_dir = Path(options.bin_dir or Path.home() / ".local" / "bin").expanduser()
    for name in [options.previous_quick.start, options.previous_quick.stop, delete_quick_command_name(options.previous_quick)]:
        if not name:
            continue
        path = bin_dir / name
        if path.exists() or path.is_symlink():
            path.unlink()


def _install_quick_commands(config: dict, files: list[Path], options: ExportOptions) -> list[Path]:
    if not options.quick.enabled:
        return []
    script = next((path for path in files if path.suffix == ".sh"), None)
    if script is None:
        script = Path(options.directory) / f"{session_name(config)}.sh"
        script.write_text(generate_script(config, options.directory, options.quick), encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    bin_dir = Path(options.bin_dir or Path.home() / ".local" / "bin").expanduser()
    bin_dir.mkdir(parents=True, exist_ok=True)
    quick = resolve_quick_commands(config, options.quick)
    start = bin_dir / quick.start
    stop = bin_dir / quick.stop
    delete = bin_dir / delete_quick_command_name(quick)
    if start.exists() or start.is_symlink():
        start.unlink()
    start.symlink_to(script)
    if stop.exists() or stop.is_symlink():
        stop.unlink()
    stop.write_text("#!/usr/bin/env bash\n" + close_commands(config)[1] + "\n", encoding="utf-8")
    stop.chmod(stop.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if delete.exists() or delete.is_symlink():
        delete.unlink()
    delete.write_text("#!/usr/bin/env bash\nrm -f " + " ".join(shell_quote(path) for path in [start, stop, delete]) + "\n", encoding="utf-8")
    delete.chmod(delete.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return [start, stop, delete]
