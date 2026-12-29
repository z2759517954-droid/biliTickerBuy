"""Update center UI."""

from __future__ import annotations

import html
import os
import platform
import sys
from pathlib import Path
from urllib.parse import quote

import gradio as gr
import requests

from app_update import (
    GITHUB_REPOSITORY,
    UPDATE_CHANNELS,
    UPDATE_CHANNEL_STABLE,
    ReleaseInfo,
    UpdateError,
    fetch_update,
)
from app_version import UNKNOWN_VERSION, get_app_version
from util import ConfigDB, EXE_PATH
from util.Constant import PACKAGE_NAME, UPDATE_CHANNEL_KEY

RELEASES_URL = f"https://github.com/{GITHUB_REPOSITORY}/releases"


def _saved_channel() -> str:
    channel = ConfigDB.get(UPDATE_CHANNEL_KEY)
    return channel if channel in UPDATE_CHANNELS else UPDATE_CHANNEL_STABLE


def _format_update(release: ReleaseInfo | None, channel: str, current: str) -> str:
    current = html.escape(current)
    if release is None:
        return (
            '<div class="btb-update-status is-current">'
            "<strong>所选频道暂无可用更新</strong>"
            f"<span>当前版本 v{current} · {html.escape(channel)}</span>"
            "</div>"
        )

    release_type = "测试版" if release.prerelease else "稳定版"
    notes = f"{RELEASES_URL}/tag/{quote(release.tag_name, safe='')}"
    return (
        '<div class="btb-update-status is-available">'
        "<strong>发现可用更新</strong>"
        f"<span>v{current} → v{html.escape(release.version)}（{release_type}）</span>"
        f'<a href="{notes}" target="_blank" rel="noopener noreferrer">查看 GitHub 发布说明</a>'
        "</div>"
    )


def _update_script_name() -> str:
    return "update.bat" if os.name == "nt" else "update.sh"


def _runtime_mode() -> str:
    if getattr(sys, "frozen", False):
        return "bundled"
    if sys.argv and sys.argv[0].endswith(".py"):
        return "source"
    if (Path(EXE_PATH) / "pyproject.toml").exists():
        return "source"
    return "pip"


def _source_update_hint() -> str:
    repo_dir = html.escape(EXE_PATH)
    return (
        "当前是<strong>源码运行</strong>。"
        f"<br>请先同步源码目录 <code>{repo_dir}</code>，再重新安装依赖或重新启动。"
        "<br>如果你是用 Git 拉取的仓库，通常执行 <code>git pull</code> 即可。"
    )


def _pip_update_hint(channel: str) -> str:
    command = f"python -m pip install -U {PACKAGE_NAME}"
    if channel != UPDATE_CHANNEL_STABLE:
        command += " --pre"
    return f"当前是 <strong>pip</strong> 安装版本。<br>请在终端执行：<code>{html.escape(command)}</code>"


def _bundled_update_hint(release: ReleaseInfo) -> str:
    script_name = _update_script_name()
    script_path = html.escape(os.path.join(EXE_PATH, script_name))
    system = platform.system().lower()
    if system == "windows":
        if release.prerelease:
            return "Windows 更新脚本只安装稳定版。测试版请查看发布说明。"
        # Mirror the first platform match used by update.bat before giving advice.
        asset = next(
            (a for a in release.assets if "_windows_amd64_" in a["name"].lower()), None
        )
        name = f"biliTickerBuy_windows_amd64_{release.tag_name}.zip"
        url = f"{RELEASES_URL}/download/{release.tag_name}/{name}"
        if (
            not asset
            or asset["name"] != name
            or asset["browser_download_url"] != url
            or asset["size"] <= 0
        ):
            return "未找到匹配的 Windows amd64 ZIP，请查看发布说明。"
        usage = (
            "请先关闭程序，再双击脚本更新到最新稳定版。"
            "若提示程序与更新包完全相同，无需重复运行，请核对启动目录和发布标签。"
        )
    else:
        usage = "关闭程序后，在终端执行该脚本，它会自动下载最新版本并覆盖当前目录。"
    return (
        "当前是 <strong>打包版</strong>。"
        f"<br>请使用安装目录中的 <code>{script_path}</code> 完成更新。"
        f"<br>{usage}"
    )


def _update_hint(channel: str, release: ReleaseInfo) -> str:
    mode = _runtime_mode()
    if mode == "bundled":
        return _bundled_update_hint(release)
    if mode == "source":
        return _source_update_hint()
    return _pip_update_hint(channel)


def _check_updates(channel: str | None = None):
    channel = channel if channel in UPDATE_CHANNELS else _saved_channel()
    ConfigDB.insert(UPDATE_CHANNEL_KEY, channel)
    current = get_app_version()
    try:
        if current == UNKNOWN_VERSION:
            raise UpdateError("无法读取本机版本，请检查安装文件是否完整。")
        release = fetch_update(current, channel)
    except (UpdateError, requests.RequestException, ValueError) as exc:
        reason = str(exc) if isinstance(exc, UpdateError) else "请检查网络连接或稍后重试。"
        if current != UNKNOWN_VERSION:
            reason = f"当前版本 v{current} · {reason}"
        message = (
            '<div class="btb-update-status is-error">'
            "<strong>暂时无法检查更新</strong>"
            f"<span>{html.escape(reason)}</span>"
            "</div>"
        )
        return message, None, gr.update(value="", visible=False)

    hint = _update_hint(channel, release) if release else ""
    return (
        _format_update(release, channel, current),
        release.to_dict() if release else None,
        gr.update(value=hint, visible=bool(release)),
    )


def load_update_check():
    return _check_updates(_saved_channel())


def run_stable_update_check():
    return _check_updates(UPDATE_CHANNEL_STABLE)


def show_update_loading():
    return (
        '<div class="btb-update-status"><strong>正在检查更新…</strong></div>',
        None,
        gr.update(value="", visible=False),
    )


def update_tab(demo: gr.Blocks):
    status = gr.HTML(
        '<div class="btb-update-status"><strong>正在检查更新…</strong></div>'
    )
    release_state = gr.State(None)

    with gr.Row():
        stable_button = gr.Button("检查更新", variant="secondary")

    notice = gr.Markdown("", visible=False)

    check_outputs = [status, release_state, notice]
    demo.load(load_update_check, outputs=check_outputs)
    stable_button.click(
        show_update_loading,
        outputs=check_outputs,
        show_progress="hidden",
    ).then(
        run_stable_update_check,
        outputs=check_outputs,
    )
