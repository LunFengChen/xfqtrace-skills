from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .bundle import (
    XfqError,
    bundle_tool_status,
    install_bundle,
    list_versions,
    load_active_bundle,
    resolve_host_tool,
    uninstall_unused_versions,
    uninstall_version,
    use_version,
)
from .doctor import doctor, print_human_doctor
from .paths import (
    begin_install_root,
    config_dir,
    config_path,
    current_link,
    data_root,
    end_install_root_override,
    persist_install_root,
    read_config,
    selected_version,
    version_file,
    versions_dir,
    write_config,
)
from .runner import list_recipes, run_recipe
from .skill_install import install_skill, skill_status
from .update_check import fetch_channel, newer

app = typer.Typer(name="xfq", help="xfQTrace kit 安装、运行和智能体技能工具", no_args_is_help=True)
skill_app = typer.Typer(name="skill", help="安装/查看 Claude/Codex 技能", no_args_is_help=True)
app.add_typer(skill_app, name="skill")
console = Console()
err_console = Console(stderr=True)


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def _truthy(value: str) -> bool | None:
    value = value.strip().lower()
    if value in {"1", "true", "yes", "on", "enable", "enabled"}:
        return True
    if value in {"0", "false", "no", "off", "disable", "disabled"}:
        return False
    return None


def _pipx_like_install() -> bool:
    parts = {p.lower() for p in Path(sys.executable).parts}
    return "pipx" in parts and "xfqtrace-skills" in parts


def _update_command() -> list[str]:
    if _pipx_like_install() and shutil.which("pipx"):
        return ["pipx", "upgrade", "xfqtrace-skills"]
    return [sys.executable, "-m", "pip", "install", "--upgrade", "xfqtrace-skills"]


def _refresh_skill_command(target: str = "both") -> list[str]:
    return [sys.executable, "-m", "xfqtrace_skills.cli", "skill", "install", "--target", target, "--force"]


def _run_streamed(cmd: list[str], *, env: dict[str, str] | None = None) -> int:
    console.print("[cyan]$[/cyan] " + " ".join(cmd))
    return subprocess.call(cmd, env=env)


def _run_self_update(latest_cli: str | None, *, target: str = "both", reinstall_skill: bool = True) -> bool:
    if latest_cli:
        console.print(f"[yellow]准备更新 xfqtrace-skills 到 {latest_cli}[/yellow]")
    rc = _run_streamed(_update_command())
    if rc != 0:
        err_console.print(f"[red]更新失败[/red]: updater exit code {rc}")
        return False
    if reinstall_skill:
        env = os.environ.copy()
        env["XFQ_SKIP_AUTO_UPDATE"] = "1"
        rc = _run_streamed(_refresh_skill_command(target=target), env=env)
        if rc != 0:
            err_console.print(f"[red]技能刷新失败[/red]: skill install exit code {rc}")
            return False
    console.print("[green]xfqtrace-skills 更新完成，Codex/Claude 技能已刷新[/green]")
    return True


def _fail(exc: XfqError) -> None:
    err_console.print(f"[red]error:[/red] {exc}")
    raise typer.Exit(1)


def _auto_update_enabled() -> bool:
    return read_config().get("auto_update_check", True) is not False


@app.command(name="set")
def set_cmd(
    key: str = typer.Argument(..., help="设置项，例如 auto-update-check"),
    value: str = typer.Argument(..., help="on/off"),
):
    """设置 xfq 选项。"""
    normalized = key.strip().lower().replace("_", "-")
    if normalized not in {"auto-update-check", "update-check"}:
        err_console.print("[red]error:[/red] unknown setting. supported: auto-update-check")
        raise typer.Exit(1)
    enabled = _truthy(value)
    if enabled is None:
        err_console.print("[red]error:[/red] value must be on/off")
        raise typer.Exit(1)
    cfg = read_config()
    cfg["auto_update_check"] = enabled
    write_config(cfg)
    console.print(f"auto-update-check: {'on' if enabled else 'off'}")


def _install_cmd(
    zip_file: Path = typer.Argument(..., help="xfqtrace-kit zip 路径"),
    password: Optional[str] = typer.Option(None, "-p", "--password", help="zip 密码"),
    install_dir: Optional[Path] = typer.Option(None, "--dir", "--install-dir", help="指定 kit 安装根目录，例如 D:\\\\xfqtrace"),
    force: bool = typer.Option(False, "--force", help="覆盖已安装的同版本 kit"),
    no_use: bool = typer.Option(False, "--no-use", help="只安装，不切换当前版本"),
):
    """安装私有 xfqtrace-kit zip。默认设为当前版本。"""
    override = False
    try:
        if install_dir is not None:
            root = begin_install_root(install_dir)
            console.print(f"[green]✓ kit 安装根目录[/green]: {root}")
            override = os.environ.get("XFQTRACE_HOME") is None
        bundle = install_bundle(zip_file, password=password, force=force, activate=not no_use)
        if install_dir is not None:
            persist_install_root(install_dir)
        console.print(f"[green]✓ xfqtrace-kit {bundle.version} 已安装[/green]")
        console.print(f"   kit 路径: {bundle.root}")
        if no_use:
            console.print("   未切换当前版本（--no-use）。切换: xfq global " + bundle.version)
        else:
            console.print(f"   当前版本: {bundle.version}")
        console.print("   私有 kit zip / 密码请以 x1a0f3n9 知识星球发布为准；公开 xfqtrace-skills 包不包含私有 payload。")
        tools = bundle_tool_status(bundle)
        console.print("   bin 工具检查:")
        for name, item in tools.items():
            status = "✓" if item.get("exists") else ("必缺" if item.get("required") else "可选缺失")
            console.print(f"     {status} {name}: {item.get('path') or '<not found>'}")
        console.print("   接下来: xfq doctor --serial <device>；如设备已装 com.shopee.vn，可运行 xfq run test --serial <device>")
    except XfqError as exc:
        _fail(exc)
    finally:
        if override:
            end_install_root_override()


app.command("install", help="安装私有 xfqtrace-kit zip 并默认设为当前版本")(_install_cmd)
app.command("init", help="install 的别名")(_install_cmd)


@app.command()
def paths(json_output: bool = typer.Option(False, "--json", help="输出 JSON")):
    """查看 xfq/xfqtrace 数据目录和配置目录。"""
    ver, source = selected_version()
    try:
        bundle_root = str(load_active_bundle().root)
    except XfqError:
        bundle_root = None
    obj = {
        "data_root": str(data_root()),
        "versions_dir": str(versions_dir()),
        "version_file": str(version_file()),
        "selected_version": ver,
        "selected_source": source,
        "active_root": bundle_root,
        "current_link": str(current_link()),
        "config_dir": str(config_dir()),
        "config_path": str(config_path()),
        "home": str(Path.home()),
    }
    if json_output:
        _print_json(obj)
        return
    console.print("[bold]xfQTrace 路径[/bold]")
    console.print(f"  data_root:     {data_root()}")
    console.print(f"    versions:    {versions_dir()}")
    console.print(f"    version:     {version_file()}  ({ver or '<unset>'}, source={source})")
    console.print(f"    current:     {current_link()}")
    console.print(f"    active_root: {bundle_root or '<not installed>'}")
    console.print(f"  config_dir:    {config_dir()}")
    console.print(f"  config_file:   {config_path()}")
    console.print(f"  home:          {Path.home()}")
    console.print()
    console.print("  根目录优先级: XFQTRACE_HOME > config install_root > 平台默认。")
    console.print("  当前 kit 优先级: XFQ_VERSION > $XFQTRACE_HOME/version > 旧 config/current 迁移。")
    console.print("  Windows 如需把 kit 放到 D 盘，可用: xfq install <zip> --dir D:\\\\xfqtrace")
    console.print("  doctor 只检查环境；清理本地 trace 请用 xfq clean --traces；删除旧 kit 请用 xfq uninstall。")


@app.command()
def versions(json_output: bool = typer.Option(False, "--json", help="输出 JSON")):
    """列出已安装 kit 版本，当前版本前标 *。"""
    installed = list_versions()
    ver, source = selected_version()
    obj = {
        "installed": installed,
        "current": ver,
        "source": source,
    }
    if json_output:
        _print_json(obj)
        return
    if not installed:
        console.print("没有已安装的 kit。先运行: xfq install <xfqtrace-kit.zip>")
        return
    for name in installed:
        mark = "*" if name == ver else " "
        extra = f"  (set by {source})" if name == ver else ""
        console.print(f"{mark} {name}{extra}")
    if ver and ver not in installed:
        console.print(f"[yellow]selected {ver} (set by {source}) is not installed[/yellow]")


def _global_cmd(version: str = typer.Argument(..., help="已安装 kit 版本")):
    """切换当前 xfqtrace-kit 版本（写入 $XFQTRACE_HOME/version）。"""
    try:
        bundle = use_version(version)
        console.print(f"[green]Current kit -> {bundle.version}[/green]")
        if os.environ.get("XFQ_VERSION", "").strip():
            console.print("[yellow]XFQ_VERSION 已设置，当前进程仍会使用该环境变量[/yellow]")
    except XfqError as exc:
        _fail(exc)


app.command("global", help="切换当前 kit 版本")(_global_cmd)
app.command("use", help="global 的别名")(_global_cmd)


@app.command()
def uninstall(
    version: Optional[str] = typer.Argument(None, help="要删除的已安装 kit 版本"),
    all_unused: bool = typer.Option(False, "--all-unused", help="删除除当前版本外的全部 kit"),
    yes: bool = typer.Option(False, "-y", "--yes", help="不询问确认"),
):
    """删除已安装的 kit 版本。"""
    try:
        if all_unused:
            targets = [name for name in list_versions() if name != selected_version()[0]]
            if not targets:
                console.print("[green]没有可删除的旧版本[/green]")
                return
            if not yes and not typer.confirm(f"删除以下版本: {', '.join(targets)}?", default=False):
                console.print("已取消")
                return
            removed = uninstall_unused_versions()
            for name in removed:
                console.print(f"  [yellow]removed:[/yellow] {name}")
            return
        if not version:
            err_console.print("[red]error:[/red] 指定版本，或使用 --all-unused。查看: xfq versions")
            raise typer.Exit(1)
        if not yes and not typer.confirm(f"删除版本 {version}?", default=False):
            console.print("已取消")
            return
        uninstall_version(version)
        console.print(f"  [yellow]removed:[/yellow] {version}")
    except XfqError as exc:
        _fail(exc)


@app.command()
def prefix(json_output: bool = typer.Option(False, "--json", help="输出 JSON")):
    """打印当前 kit 根目录。"""
    try:
        bundle = load_active_bundle()
    except XfqError as exc:
        _fail(exc)
        return
    if json_output:
        _print_json({"root": str(bundle.root), "version": bundle.version})
        return
    console.print(str(bundle.root))


@app.command(name="which")
def which_cmd(name: str = typer.Argument(..., help="工具名，例如 lz4 / xfinjectd / libxfqtrace.so")):
    """从当前 kit/bin 再 PATH 解析工具路径。"""
    try:
        bundle = load_active_bundle()
    except XfqError:
        bundle = None
    info = resolve_host_tool(name, bundle)
    if not info.get("exists"):
        err_console.print(f"[red]not found:[/red] {name}")
        raise typer.Exit(1)
    console.print(info["path"])


@app.command(name="exec", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def exec_cmd(
    ctx: typer.Context,
):
    """在当前 kit 根目录执行命令，并把 kit/bin 放到 PATH 最前。"""
    args = list(ctx.args)
    if not args:
        err_console.print("[red]error:[/red] xfq exec 需要命令，例如: xfq exec -- python 全自动化trace.py -p <pkg>")
        raise typer.Exit(1)
    try:
        bundle = load_active_bundle()
    except XfqError as exc:
        _fail(exc)
        return
    env = os.environ.copy()
    env["PATH"] = str(bundle.bin_dir) + os.pathsep + env.get("PATH", "")
    env["XFQTRACE_KIT_ROOT"] = str(bundle.root)
    raise typer.Exit(subprocess.call(args, cwd=str(bundle.root), env=env))


@app.command()
def clean(
    version: Optional[str] = typer.Option(None, "--version", help="已废弃，改用 xfq uninstall <version>"),
    all_versions: bool = typer.Option(False, "--all-versions", help="已废弃，改用 xfq uninstall --all-unused"),
    traces: bool = typer.Option(False, "--traces", help="清理 kit/examples 下的本地 trace 日志目录"),
    yes: bool = typer.Option(False, "-y", "--yes", help="不询问确认"),
):
    """清理本地 xfq trace 产物。删除 kit 版本请用 xfq uninstall。"""
    if version or all_versions:
        console.print(
            "[yellow]xfq clean --version / --all-versions 已改到 xfq uninstall；这次仍按旧语义执行。[/yellow]"
        )
        try:
            if all_versions:
                targets = [name for name in list_versions() if name != selected_version()[0]]
                if not targets:
                    console.print("[green]没有可删除的旧版本[/green]")
                    return
                if not yes and not typer.confirm(f"删除以下版本: {', '.join(targets)}?", default=False):
                    console.print("已取消")
                    return
                for name in uninstall_unused_versions():
                    console.print(f"  [yellow]removed:[/yellow] {name}")
                return
            if not yes and not typer.confirm(f"删除版本 {version}?", default=False):
                console.print("已取消")
                return
            uninstall_version(str(version))
            console.print(f"  [yellow]removed:[/yellow] {version}")
            return
        except XfqError as exc:
            _fail(exc)
            return
    if not traces:
        err_console.print("[red]error:[/red] 指定 --traces。删除 kit 版本请用 xfq uninstall。")
        raise typer.Exit(1)
    try:
        bundle = load_active_bundle()
    except XfqError:
        bundle = None
    if bundle and bundle.examples_dir.exists():
        found = 0
        for child in sorted(bundle.examples_dir.iterdir()):
            logs_dir = child / "xfqtrace_logs"
            if logs_dir.exists() and logs_dir.is_dir():
                if not yes:
                    if not typer.confirm(f"清除 {logs_dir} 下的所有 trace 日志?", default=False):
                        continue
                shutil.rmtree(logs_dir)
                console.print(f"  [yellow]cleaned:[/yellow] {logs_dir}")
                found += 1
        if found == 0:
            console.print("[green]没有找到本地 trace 日志[/green]")
    else:
        console.print("[green]没有找到本地 trace 日志[/green]")
    console.print("说明: xfq clean --traces 只清理本机 kit/examples/*/xfqtrace_logs，不会清设备 /sdcard 或 app data。")


@app.command()
def info(json_output: bool = typer.Option(False, "--json", help="输出 JSON")):
    """查看当前 kit 和样本。"""
    try:
        bundle = load_active_bundle()
        ver, source = selected_version()
        obj = {
            "bundle_version": bundle.version,
            "root": str(bundle.root),
            "selected_source": source,
            "manifest": bundle.manifest,
            "samples": list_recipes(bundle),
            "installed_versions": list_versions(),
            "current": ver,
        }
        if json_output:
            _print_json(obj)
            return
        table = Table(title="xfQTrace kit")
        table.add_column("key")
        table.add_column("value")
        table.add_row("version", bundle.version)
        table.add_row("source", source)
        table.add_row("root", str(bundle.root))
        table.add_row("default_test", bundle.default_test)
        table.add_row("installed", ", ".join(obj["installed_versions"]) or "<none>")
        console.print(table)
        if obj["samples"]:
            rt = Table(title="samples")
            rt.add_column("name")
            rt.add_column("package")
            rt.add_column("default")
            for r in obj["samples"]:
                rt.add_row(str(r.get("name")), str(r.get("package")), "yes" if r.get("default") else "")
            console.print(rt)
    except XfqError as exc:
        _fail(exc)


@app.command()
def version(
    json_output: bool = typer.Option(False, "--json", help="输出 JSON"),
    check: Optional[bool] = typer.Option(None, "--check/--no-check", help="检查更新通道；默认跟随 auto-update-check"),
):
    """查看 CLI 和当前 kit 版本。"""
    try:
        bundle = load_active_bundle()
        bundle_version = bundle.version
    except XfqError:
        bundle_version = None
    channel = None
    check_error = None
    do_check = _auto_update_enabled() if check is None else check
    if do_check:
        from .update_check import fetch_remote_channel

        channel, check_error = fetch_remote_channel()
        if channel is None:
            channel = {}
    else:
        channel = {}
    obj = {
        "xfq_cli_version": __version__,
        "active_bundle_version": bundle_version,
        "channel": channel,
        "cli_update_available": newer(channel.get("cli_version"), __version__) if channel else False,
        "bundle_update_available": newer(channel.get("latest_bundle_version"), bundle_version) if channel else False,
        "check_error": check_error,
    }
    if json_output:
        _print_json(obj)
        return
    console.print(f"xfq cli: {__version__}")
    console.print(f"active kit: {bundle_version or '<not installed>'}")
    if do_check and check_error and not channel:
        console.print(f"[yellow]update check failed:[/yellow] {check_error}")
    if channel:
        if channel.get("latest_bundle_version"):
            console.print(f"latest known kit: {channel.get('latest_bundle_version')}")
        if obj["bundle_update_available"]:
            console.print(f"[yellow]update:[/yellow] {channel.get('download_hint')}")
        if obj["cli_update_available"]:
            console.print("[yellow]cli update:[/yellow] xfq update")


@app.command()
def update(
    yes: bool = typer.Option(False, "-y", "--yes", help="不询问确认"),
    target: str = typer.Option("both", "--target", help="claude|codex|both"),
    reinstall_skill: bool = typer.Option(True, "--install-skill/--no-install-skill", help="更新后刷新已安装 Codex/Claude 技能"),
    force: bool = typer.Option(False, "--force", help="即使通道未报告新版本也强制运行更新器"),
):
    """更新 xfqtrace-skills 包并刷新已安装技能。"""
    channel = fetch_channel()
    latest_cli = channel.get("cli_version")
    if not force and not newer(latest_cli, __version__):
        console.print(f"[green]xfqtrace-skills 已是最新[/green]: {__version__}")
        if reinstall_skill:
            env = os.environ.copy()
            env["XFQ_SKIP_AUTO_UPDATE"] = "1"
            rc = _run_streamed(_refresh_skill_command(target=target), env=env)
            if rc != 0:
                raise typer.Exit(rc)
        return
    if not yes and not typer.confirm(f"是否更新 xfqtrace-skills 到 {latest_cli or 'latest'} 并刷新技能？", default=False):
        console.print("已取消更新")
        return
    if not _run_self_update(str(latest_cli) if latest_cli else None, target=target, reinstall_skill=reinstall_skill):
        raise typer.Exit(1)


@app.command(name="doctor")
def doctor_cmd(
    serial: Optional[str] = typer.Option(None, "--serial", "--device", help="ADB 设备序列号"),
    install_kpm: bool = typer.Option(False, "--install-kpm", help="如 KPM 未安装，则推送到 /sdcard/Download 后 load kit/bin/xfqtrace-hide.kpm；旧 kit 回退 xfvmahide.kpm"),
    kpm_superkey: Optional[str] = typer.Option(None, "--kpm-superkey", help="APatch/KernelPatch superkey；也可用 XFQ_KPM_SUPERKEY"),
    json_output: bool = typer.Option(False, "--json", help="输出 JSON"),
):
    """检查 kit、Python、adb/frida、设备和技能状态。"""
    result = doctor(
        serial=serial,
        install_kpm=install_kpm,
        kpm_superkey=kpm_superkey or os.environ.get("XFQ_KPM_SUPERKEY"),
    )
    if json_output:
        _print_json(result)
        return
    console.print(print_human_doctor(result))


@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def run(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="test 或样本包名"),
    serial: Optional[str] = typer.Option(None, "--serial", "--device", help="ADB 设备序列号"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只打印命令，不执行"),
):
    """调用 kit 内的 全自动化trace.py 执行 trace。"""
    try:
        result = run_recipe(target, serial=serial, extra_args=list(ctx.args), dry_run=dry_run)
        if dry_run:
            _print_json(result)
        elif not result.get("ok"):
            raise typer.Exit(int(result.get("returncode") or 1))
    except XfqError as exc:
        _fail(exc)


@skill_app.command("install")
def skill_install_cmd(
    target: str = typer.Option("both", "--target", help="claude|codex|both"),
    mode: str = typer.Option("symlink", "--mode", help="symlink|copy"),
    force: bool = typer.Option(False, "--force", help="替换已存在技能"),
):
    """安装内置 xfqtrace-workflow 技能。"""
    try:
        statuses = install_skill(target=target, mode=mode, force=force)
        _print_json([asdict(s) for s in statuses])
    except Exception as exc:
        err_console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(1)


@skill_app.command("status")
def skill_status_cmd(target: str = typer.Option("both", "--target", help="claude|codex|both")):
    """查看 Claude/Codex 技能安装状态。"""
    try:
        _print_json([asdict(s) for s in skill_status(target=target)])
    except Exception as exc:
        err_console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
