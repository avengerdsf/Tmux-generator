import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from tmux_generator.generator import (
    _pane_shell_command, generate_script, import_script, ordered_panes
)


def pane(id, command="", **fields):
    return {"type": "pane", "id": id, "title": id, "command": command, **fields}


def split(direction, *children, ratio=50):
    return {"type": "split", "direction": direction, "ratio": ratio, "children": list(children)}


class GeneratorTests(unittest.TestCase):
    def test_nested_layout_and_metadata(self):
        layout = split("row", split("column", pane("tf"), pane("camera")),
                       split("column", pane("map"), pane("core", "roscore")), ratio=40)
        config = {"session": "robot", "windows": [
            {"name": "main", "layout": layout},
            {"name": "other", "layout": pane("extra", "echo hello")}
        ]}
        script = generate_script(config, "/tmp")
        self.assertNotIn("send-keys", script)
        splits = [line for line in script.splitlines() if "split-window" in line]
        self.assertIn('split-window -h -p 60 -t "$pane_01"', splits[0])
        self.assertIn('split-window -v -p 50 -t "$pane_01"', splits[1])
        self.assertIn('split-window -v -p 50 -t "$pane_02"', splits[2])
        self.assertLess(script.rindex("split-window"), script.index("respawn-pane"))
        self.assertEqual(import_script(script)["config"], config)
        self.assertEqual([p["id"] for p in ordered_panes(config["windows"][0])],
                         ["tf", "camera", "map", "core"])
        subprocess.run(["bash", "-n"], input=script, text=True, check=True)

    def test_multiline_shell_initialization_and_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".bashrc").write_text("sleep 0.1\nexport INIT=ready\nPS1='test> '\n")
            workspace = home / "workspace"
            workspace.mkdir()
            (workspace / "setup.bash").write_text("export WORKSPACE=loaded\n")
            node = pane("one", """cd ~/workspace
source setup.bash
printf 'START:%s:%s:%s\\n' "$INIT" "$WORKSPACE" "$PWD"
cat <<'EOF'
a 'quote' and "$literal"
EOF""", ready_command='test "$INIT" = ready')
            result = subprocess.run(["bash", "-c", _pane_shell_command(node)],
                                    input='printf "AFTER:%s:%s\\n" "$WORKSPACE" "$PWD"\nexit\n',
                                    text=True, capture_output=True,
                                    env={**os.environ, "HOME": tmp}, timeout=10, check=True)
            self.assertIn(f"START:ready:loaded:{workspace}", result.stdout)
            self.assertIn("""a 'quote' and "$literal" """.strip(), result.stdout)
            self.assertIn(f"AFTER:loaded:{workspace}", result.stdout)


if __name__ == "__main__":
    unittest.main()
