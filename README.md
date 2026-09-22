# xfqtrace-skills（技能仓库）

用于私有 xfQTrace kit 的 `xfq` CLI 和智能体技能。

## 安装

```bash
pipx install xfqtrace-skills
```

## 首次使用

```bash
# xfqtrace-kit zip 和密码请进入 x1a0f3n9 知识星球自取，公开 pip 包不内置私有 kit
xfq install ./xfqtrace-kit-<version>.zip -p <password>
# Windows 如果不想把 kit 放 C 盘，可以指定:
# xfq install ./xfqtrace-kit-<version>.zip -p <password> --dir D:\xfqtrace
xfq versions
xfq doctor --serial <device-serial>
xfq run test --serial <device-serial>                # 默认 xfinject；lite kit 需要设备已预装 com.shopee.vn
```

`xfq init` 仍可用，等同于 `xfq install`。

可选：

```bash
xfq set auto-update-check off
xfq run test --serial <device-serial> --inject-backend frida-server
```

## 常用命令

| 命令 | 作用 |
| --- | --- |
| `xfq install <zip>` | 安装 kit zip，并设为当前版本（`init` 是别名；`--no-use` 只装不切换） |
| `xfq versions` | 列出已安装 kit，当前版本前标 `*` |
| `xfq global <version>` | 切换当前 kit（`use` 是别名） |
| `xfq prefix` | 打印当前 kit 根目录 |
| `xfq which lz4` | 从当前 kit/bin，再 PATH，解析工具 |
| `xfq paths` | 查看 kit 安装目录、version 文件、配置路径 |
| `xfq doctor --serial <device>` | 检查环境（可选 `--install-kpm`）；不做 trace 清理 |
| `xfq doctor --serial <device> --install-kpm --kpm-superkey <key>` | 检查并按需将 kit/bin/xfqtrace-hide.kpm 推送到 /sdcard/Download 后加载；旧 kit 回退 xfvmahide.kpm |
| `xfq run test --serial <device> --dry-run` | 用当前真实 kit 检查将执行的命令；lite kit 不含 APK，Shopee 需预装 |
| `xfq exec -- python 全自动化trace.py ...` | 在 kit 根目录执行命令，并把 kit/bin 放到 PATH 最前 |
| `xfq clean --traces -y` | 清理本机 kit/examples 下的 trace/logcat 产物 |
| `xfq uninstall <version>` | 删除指定 kit；`uninstall --all-unused` 删除非当前版本 |
| `xfq update` | 更新 xfqtrace-skills 包并刷新技能 |
| `xfq skill install --target both --force` | 安装/刷新技能 |

## 安装目录

kit 安装在用户数据目录。Linux/macOS 默认走 XDG 风格目录，Windows 默认走 `%LOCALAPPDATA%`。具体以 `xfq paths` 实际输出为准。当前版本写在 `$XFQTRACE_HOME/version` 里一行版本名，可用 `XFQ_VERSION` 临时覆盖。

```bash
$HOME/.local/share/xfqtrace/version                 # 当前版本名
$HOME/.local/share/xfqtrace/versions/<version>/     # Linux/macOS kit 根（内含 manifest.json）
%LOCALAPPDATA%/xfqtrace/versions/<version>/         # Windows
```

Windows 想改到 D 盘：

```powershell
xfq install .\xfqtrace-kit-<version>.zip -p <password> --dir D:\xfqtrace
```

技能目录不受 `--dir` 影响，仍然是用户目录下的 `.codex/skills` / `.claude/skills`。

## 关于 Shopee smoke

当前默认发布的是 lite kit，不内置 Shopee APK。`xfq run test` 仍然指向 `com.shopee.vn` 的 smoke 脚本，但要求设备上已经预装对应 app；只有 full kit 或手动放入 APK/XAPK 时，`xfq run` 才可能自动安装 APK。

## 智能体技能

```bash
xfq skill install --target both
xfq skill status
```

## 查看日志

`xfq run` 会把本轮产物放到：

```text
<kit>/examples/<package>/xfqtrace_logs/<N>/
```

控制台会打印 `Session dir` 和最终 `Output`。重点看：

```bash
sed -n '1,200p' <output>/logcat.txt
cat <output>/crash_summary.txt
ls <output>/*.log.lz4
```

实时看设备日志：

```bash
adb -s <device-serial> logcat -v threadtime -s xfQTrace
```

## 更新

其它 `xfq` 命令不再联网弹更新确认。检查更新用 `xfq version`（可用 `xfq set auto-update-check off` 关掉默认检查）或手动：

```bash
xfq update
xfq update -y
```

0.1.2 用户建议先升级 CLI，再安装后续新 kit：

```bash
xfq update -y
xfq version
```

发布私有 kit 新版本时，公开 pip 包仍不包含 kit、APK、辅助脚本或密码。用户流程是先从知识星球下载 zip，再安装/覆盖当前 kit：

```bash
xfq install ./xfqtrace-kit-2.2.zip -p <password> --force
xfq doctor --serial <device-serial>
xfq run test --serial <device-serial> --dry-run
```

发布顺序应保持：先发布兼容新布局的 `xfqtrace-skills`，更新通道先只放 `cli_version`、不要提前放新 kit；等 PyPI 上能安装新 CLI 后，再把更新通道里的 `latest_bundle_version` 改到新 kit 版本。这样旧用户会先升级 CLI，不会拿老 CLI 去装新布局 kit。

## kit/bin 工具检查

`xfq install` 会显示 `kit/bin` 里的工具状态；`xfq doctor --json` 里也有 `bundle.bundled_tools` 和 `bundle.artifact_versions`：

- 必须：`libxfqtrace.so`、`xfinjectd`
- 建议：`lz4`、`lz4.exe`、`pidcat`、`pidcat.exe`、`7z`、`7z.exe`
- 可选：`xfqtrace-hide.kpm`、`xfvmahide.kpm`

`bundle.artifact_versions` 会尽量从本地文件里读出 `libxfqtrace.so` 的 banner/version，以及 `xfinjectd` 的 Go build info / git revision；这只做本地静态识别，不会执行 Android 二进制。

默认后端是 `xfinject`，所以 kit 里缺 `bin/xfinjectd` 就不是“可选缺失”，而是这个 kit 不能正常跑默认链路，需要重新获取/安装完整 kit。

`xj3` / frida-server 不打包进 kit。选择 `--inject-backend frida-server` 时，推荐设备侧 server 为 `16.5.7`，Python 侧推荐 `frida==16.2.1`、`frida-tools==12.0.0`。

## 样本反馈

如果一个样本跑不通，按最小材料打包发给作者。智能体走 `xfqtrace-workflow` skill 第 12 节：先收 APK + recipe + 完整命令，再收本轮日志，自己按四类写 `guess`，再打 zip。尽量包含：

```text
package: <包名 / 版本 / APK 来源>
backend: xfinject | frida-server
command: <完整命令>
target: libxxx.so!0x偏移  或  libxxx.so!<symbol>
sig: <可选，JNI/RegisterNatives 签名>
recipe/js: recipe.json 或 CONFIG 关键段
steps: <触发步骤；是否登录/清缓存/首启>
device: <serial> <Android 版本>
logs: logcat.txt / crash_summary / xfinject.log（大 lz4 只写路径）
category: App自身 | 环境不干净 | Frida检测 | 工具/配置
guess: <大概原因>
tried: <已试过>
```

`sig` 是 Java native 方法签名，例如 `(Landroid/content/Context;Ljava/lang/String;)Ljava/lang/String;`。不要整份 kit、不要几百 MB 的 lz4。密码 / superkey / 星球地址不要写进包里。
