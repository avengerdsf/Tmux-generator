# tmux-generator

[中文](README.zh-CN.md) | English

Web tool for creating, previewing, exporting, launching, and stopping tmux session scripts.

![tmux-generator main page](image/image.png)

## Features

- Edit session, windows, panes, pane titles, commands, and tags in a browser.
- Preview generated YAML and shell scripts.
- Export YAML, shell scripts, or both to a server-side directory.
- Import newly exported tmux-generator shell scripts back into the editor.
- Optionally install quick start, stop, and delete commands.
- Cache UI configuration in `.codex/tmux-generator-ui.json`.
- Launch tmux in a local terminal and stop the generated tmux session from the web UI.
- Access the web UI from another device on the same LAN by using the server machine IP and port.
- Discover the service by UDP broadcast.

## Requirements

- Python 3.10+
- tmux
- One supported local terminal command when launching from a background service: `x-terminal-emulator`, `gnome-terminal`, `konsole`, `xfce4-terminal`, or `xterm`

## Install

Install from wheel:

```bash
pip install tmux_generator-1.0.0-py3-none-any.whl
```

Install from source:

```bash
pip install -e .
```

## Run

```bash
tmux-generator
```

Default server address:

```text
0.0.0.0:6060
```

Open:

```text
http://127.0.0.1:6060
```

LAN access from another device:

```text
http://<server-lan-ip>:6060
```

## Server Config

Optional config path:

```text
~/.tmux-generator/config.json
```

Example:

```json
{
  "host": "0.0.0.0",
  "port": 6060
}
```

## Multiline pane commands

Enter ordinary multiline Bash commands, for example:

```bash
cd ~/workspace
source devel/setup.bash
roslaunch my_package example.launch
```

All panes are laid out before their commands start. Each pane loads `~/.bashrc` in an interactive Bash and runs the complete command text in that same shell, rather than using simulated keystrokes. The prompt retains the working directory and environment when the command returns or is interrupted with Ctrl+C. Interactive prompts in `.bashrc` must still be answered or configured by the user.

Panes start concurrently. For dependent services, set the optional readiness command, such as `rosparam get /run_id >/dev/null 2>&1` for ROS panes when a separate pane starts `roscore`. The readiness command runs after Bash initialization and is retried every 0.5 seconds for up to 30 seconds; the startup command is not executed on timeout. Use an exit status to indicate readiness and include any initialization the check itself needs.

Previously exported scripts remain importable using the embedded project metadata; export again to use the new launcher.

## Tests

```bash
PYTHONPATH=src python -m unittest
```
