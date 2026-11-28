# tmux-generator

中文 | [English](README.md)

用于创建、预览、导出、启动和关闭 tmux session 脚本的 Web 工具。

![tmux-generator 主页面](image/image.png)

## 功能

- 在浏览器中编辑 session、window、pane、pane 标题、启动命令和标签。
- 预览生成的 YAML 和 shell 脚本。
- 将 YAML、shell 脚本或两者导出到服务端目录。
- 将新版本导出的 tmux-generator shell 脚本重新导入编辑器继续修改。
- 可选安装启动、关闭、删除三个短命令。
- 将界面配置缓存到 `.codex/tmux-generator-ui.json`。
- 从 Web 页面启动 tmux 时打开本地终端，关闭时终止对应 tmux session。
- 支持同一局域网内其他设备通过服务器 IP 和端口访问 Web 页面。
- 支持 UDP 广播发现服务。

## 环境要求

- Python 3.10+
- tmux
- 后台服务启动 tmux 时，本机需要存在以下终端命令之一：`x-terminal-emulator`、`gnome-terminal`、`konsole`、`xfce4-terminal`、`xterm`

## 安装

通过 whl 安装：

```bash
pip install tmux_generator-1.0.0-py3-none-any.whl
```

通过源码安装：

```bash
pip install -e .
```

## 启动

```bash
tmux-generator
```

默认服务地址：

```text
0.0.0.0:6060
```

浏览器打开：

```text
http://127.0.0.1:6060
```

同一局域网内其他设备访问：

```text
http://<服务器局域网IP>:6060
```

## 服务配置

可选配置文件路径：

```text
~/.tmux-generator/config.json
```

示例：

```json
{
  "host": "0.0.0.0",
  "port": 6060
}
```

## Pane 多行启动命令

启动命令可直接填写多行 Bash，例如：

```bash
cd ~/Code/elevation_mapping
source devel/setup.bash
roslaunch r1_robot_state_tf state_tf.launch
```

所有窗格先按布局创建，再在各自的交互式 Bash 中执行完整的 `~/.bashrc` 和启动命令。多行命令、引号、变量、管道和 here-document 保持 Bash 语义；不再通过 `tmux send-keys` 输入命令。命令执行结束或按 Ctrl+C 后，原 Shell 保留工作目录和环境。若 `.bashrc` 有交互式选择，仍须完成选择或自行设置默认值。

窗格默认并行启动。可在依赖服务的窗格设置“启动就绪条件”：例如单独建立一个启动命令为 `roscore` 的窗格，其余 ROS 窗格的就绪条件填写 `rosparam get /run_id >/dev/null 2>&1`。条件在 `.bashrc` 加载后每 0.5 秒检查，最长等待 30 秒；失败时不执行启动命令。就绪条件应使用返回码表示是否就绪，并可包含所需的环境初始化。

旧版导出的脚本仍可按内嵌项目元数据导入；重新导出即可使用新启动机制。

## 测试

```bash
PYTHONPATH=src python -m unittest
```
