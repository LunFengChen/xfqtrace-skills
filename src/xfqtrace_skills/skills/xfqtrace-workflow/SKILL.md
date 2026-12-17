---
name: xfqtrace-workflow
description: 当智能体需要帮助用户安装 xfQTrace kit、定位 kit 目录、用 kit 里的 全自动化trace.py 跑 trace、配置 recipe.json/CONFIG/hook_format/filter/exclude、选择 xfinject/frida-server 后端、查看 logcat/trace 产物、对 trace 日志做后处理检索（ripgrep/traceui）、诊断 App 自身问题/环境不干净/Frida 检测/trace 不触发、把跑不通的样本打包反馈给作者时使用。公开 pip 包不包含私有 kit/APK/密码，kit 需要进 x1a0f3n9 知识星球获取。
---

# xfQTrace 智能体工作流

核心原则：`xfq` 只是辅助工具；智能体自动 trace 时直接调用 kit 里的 `全自动化trace.py`，不要把 `xfq run` 当主路径。

## 1. 先确认 kit 和环境

如果用户还没有 kit：

```bash
# kit zip 和密码请进入 x1a0f3n9 知识星球获取；公开 pip 包不内置私有 kit
xfq install ./xfqtrace-kit-<version>.zip -p <password>
xfq versions
xfq doctor --serial <serial>
kit_root=$(xfq prefix)
```

Windows 不想放默认 C 盘时：

```powershell
xfq install .\xfqtrace-kit-<version>.zip -p <password> --dir D:\xfqtrace
```

`xfq init` 仍可用，等同于 `xfq install`。定位 kit 用 `xfq prefix` / `xfq paths`，不要手写平台路径。默认布局（Linux/macOS 相同，都是 XDG）：

| 平台 | kit 位置 |
| --- | --- |
| Linux / macOS | `~/.local/share/xfqtrace/versions/<version>/` |
| Windows | `%LOCALAPPDATA%\xfqtrace\versions\<version>\` |

`xfq doctor` 检查环境，可选 `--install-kpm`。没有 KPM/`xfqtrace-hide.kpm` 时要提醒，但普通 trace 不一定需要；如果要安装隐藏模块，按 doctor 给出的命令走 APatch/KernelPatch 授权/密码流程。APatch 能过 Clang CFI（顺着 `cfi_jt` 补丁真函数），过不了联发科 MKP（dmesg `MKP_ERR`）。MKP 机上 `maps_backend=none` 是正常的：用户态 so 改名还在，内核 maps 行滤不了；不要把 `payload add` / `HOOK_NO_ERR` 当成 maps 已藏。Pixel 等没开 MKP 的机加载时自动走 `seq_ops`/`seq_fn`/`inline`/`syscall`（补丁必须真写进函数体才算成功；有 CFI 也可以）。

`libxfqtrace.so` 和 `xfinjectd` 都是 kit 必需文件。因为默认后端是 `xfinject`，所以 `xfq install`/`xfq doctor` 如果报缺 `bin/xfinjectd`，不要继续跑默认 trace，应该让用户重新安装完整 kit；`xj3`/frida-server 仍然不随 kit 打包，只在用户显式选择 `--inject-backend frida-server` 时才需要。

2.1+ kit 的样本可以只带 `examples/<package>/recipe.json`；`xfq install`/`xfq run` 必须兼容这种 recipe-only 样本，同时继续兼容 2.0 的 `半自动化trace.js` 样本。

## 2. AI 跑 trace 的命令

进入 kit 根目录，或使用绝对路径调用：

```bash
kit_root=$(xfq prefix)
cd "$kit_root"
python ./全自动化trace.py -p <package> --serial <serial> --inject-backend xfinject
```

也可以：`xfq exec -- python 全自动化trace.py -p <package> --serial <serial> --inject-backend xfinject`。

常用命令：

```bash
# xfinject：推荐 AI 自动跑，显式指定后端
python ./全自动化trace.py -p com.target.app --serial <serial> --inject-backend xfinject

# 本轮先清旧 trace/logcat，再跑；不会 pm clear app data
python ./全自动化trace.py -p com.target.app --serial <serial> --inject-backend xfinject --clear-logs target

# 首启/隐私协议场景才清 app data
python ./全自动化trace.py -p com.target.app --serial <serial> --inject-backend xfinject --clear-app-data

# 不要自动点击 UI
python ./全自动化trace.py -p com.target.app --serial <serial> --inject-backend xfinject --no-auto-click

# 临时只验证 arm 链路；超时返回不代表 trace 成功/失败
python ./全自动化trace.py -p com.target.app --serial <serial> --inject-backend xfinject --xfinject-timeout 60 --keep-running-on-timeout

# frida-server 后端；只有这个后端才有 bypass 意义
python ./全自动化trace.py -p com.target.app --serial <serial> --inject-backend frida-server --bypass bangbang
```

重要事实：

- Python 脚本源码默认 `--inject-backend xfinject`。只有改用 `frida-server` 时才需要显式传 `--inject-backend frida-server`。
- 普通启动前脚本会先 `am force-stop <package>`。
- 默认 auto-click 开启；默认不 `pm clear`，保留登录态/风控缓存。
- 默认 `--log-viewer none`：不把 xfQTrace logcat 实时刷到 Python 控制台。
- xfinject 后端会用通用 `-app-file` 把配置放到目标 App 的 `files/xfqtrace_config.json`，再通过 `xfqtrace_configure_file_and_start_async` 自启动；不要再按旧 `cache/xfqtrace_config.json` 排查。
- 脚本会在设备侧录 `xfQTrace` 日志，结束/失败后拉回本地。

## 3. 产物和日志怎么看

本地输出目录一般在：

```text
<kit-root>/examples/<package>/xfqtrace_logs/<N>/
```

重点文件：

| 文件 | 用途 |
| --- | --- |
| `logcat.txt` | 最重要，包含 `xfQTrace`、崩溃、JNI 错误等诊断信息。 |
| `crash_summary.txt` / `*.crash.txt` | 有崩溃时生成的摘要。 |
| `xfinject.log` | 默认 xfinject 后端的注入过程。 |
| `hide_kmsg.txt` | 用了 xfqtrace-hide 时从设备拉回的 KPM 日志。 |
| `*.log.lz4` / `*.log` | 文本 trace；有 lz4 时脚本会尝试自动解压。 |
| `*.xfttd` | `out_format: "xfttd"` 时的二进制主产物；旁边的 `.log` 只是 sidecar。 |
| `*.meta` | 线程/block 元信息。 |

默认终端不显示实时 logcat；如果需要现场看：

```bash
python ./全自动化trace.py -p <package> --serial <serial> --inject-backend xfinject --log-viewer auto
# 或手动看设备日志
adb -s <serial> logcat -v threadtime -s xfQTrace
```

判断 trace 状态看关键字，不要靠固定 timeout：

| 关键字 | 含义 |
| --- | --- |
| `xfqtrace armed:` / `trace armed successfully` | hook 已挂上，不等于 trace 完成。 |
| `waiting for <lib> to load` | 目标 SO 还没出现。 |
| `found <lib> @ 0x...` | 目标 SO 找到。 |
| `trace begin` | 目标函数已触发，trace 开始。 |
| `flush #N: raw=... compressed=...` | 后台持续落盘；长 trace 中这是正常进度。 |
| `trace end` / `trace completed successfully` | trace 正常结束。 |
| `JNI DETECTED ERROR` | 多半是 `hook_format` 和真实 JNI 签名不一致。 |
| `Fatal signal` / `FATAL EXCEPTION` | App/注入/trace 过程崩溃。 |
| `skip: filter mismatch` | filter 没命中。 |
| `skip: another trace is already in progress` | 重入/多线程触发，但当前已有 trace 在跑。 |
| `armTraceHook: decrypted image base=0x...` / `decrypted image watcher: ... rearming` | 加壳 App 的解密镜像已定位并重 arm（`target.decrypted_image`）。 |
| `kpm mmap watch armed` / `kpm mmap event: decrypted image` | `options.kpm_superkey` 的 KPM mmap 事件路径生效；没有事件行是正常 maps 启发式兜底。 |
| `recipe trigger: ...` / `xfqtrace_trigger_proxy` | `options.trigger` 主动调用状态；`not ready` 或异常会按 `retry_ms` 重试。 |

### 3.1 trace 日志后处理：只用两件套

trace 日志动辄几百 MB 到十几 GB。后处理不要自己写 Python 解析器，也不要尝试别的索引/查询工具，固定用这两件：

1. **ripgrep 暴力搜索（首选）**：trace `.log` 解压后就是纯文本，直接 `rg` 全文件扫，GB 级文件也是秒级。

```bash
# 先解压（脚本没自动解压时）
lz4 -d xfqtrace_xxx.log.lz4

# 定位目标函数/偏移/模块，带行号和上下文
rg -n -C 3 'sub_BAA60|libtarget.so' xfqtrace_xxx.log

# 找 syscall / JNI 语义行
rg -n 'svc::execve|svc::openat|JNIEnv::' xfqtrace_xxx.log

# 统计命中次数、只看前后 N 条、限制输出量
rg -c 'pattern' xfqtrace_xxx.log
rg -n -m 20 'pattern' xfqtrace_xxx.log

# 一次扫整个样本目录（含历史 session）
rg -n 'pattern' examples/<package>/
```

2. **traceui 导入（交互式查看）**:`out_format: "traceui"` 的日志可以直接导入 traceui 看调用流，适合需要交互式跳转、看执行序列结构的场景；批量定位、统计、跨文件搜索仍回退到 rg。

原则：**先 rg 定位到行号和上下文，再决定要不要导入 traceui 细看**。不要为了一次性检索去写脚本解析 trace 格式。`out_format: "xfttd"` 的 `.xfttd` 是二进制，不要用 rg 扫它；文本 sidecar `.log` 仍可 rg。

## 4. 配置加载优先级

`全自动化trace.py` 按顺序加载：

1. `--script <path>`：完全使用指定 JS。
2. `--recipe <path-or-name>`：指定 recipe；支持绝对/相对路径，也支持包目录下的单个 JSON 文件。
3. `examples/<package>/recipe.json`：推荐，新样本优先写它。
4. `examples/<package>/半自动化trace.js`：旧 CONFIG 脚本。
5. kit 根目录 `半自动化trace.js`：兜底。

## 5. recipe.json 写法

`recipe.json` 必须是 JSON 对象，至少包含 `target` 和 `options`。有导出符号时优先写 `target.symbol`（arm 时从已加载 SO 的 `.dynsym` 解析，优先于 offset）。JSON 里 `offset` 统一写十六进制字符串，例如 `"0x1234"`；不要写十进制，也不要写运行时绝对地址。

```json
{
  "package": "com.target.app",
  "app_version": "1.2.3",
  "target": {
    "type": "func",
    "so_name": "libtarget.so",
    "symbol": "Java_com_example_Foo_bar",
    "offset": "0x1234"
  },
  "options": {
    "inline_hook_backend": 2,
    "out_format": "traceui",
    "lz4_compression": { "enable": true, "level": 0 },
    "stop_condition": { "max_traces": 1 },
    "hook_format": { "args": "env,obj,jstr", "ret": "jstr" }
  },
  "notes": "可选：触发步骤、已知问题"
}
```

`app_version` 是备注字段，native 引擎不读取；它只表示这个 offset 是在哪个 App/APK 版本上确认的。未知就写 `"unknown"`，后面补。

JSON 本身不支持注释，所以版本号直接写在 `app_version`；安装包来源、触发步骤、历史偏移等补充信息写到 `notes`，不要为了备注版本号改变目录结构。

2.1+ kit 样本目录只保留一个 `examples/<package>/recipe.json`。如果要临时测试别的版本/偏移，单独放一个 JSON 并用 `--recipe <path>` 指定；不要在样本目录里维护 `recipes/` 子目录。

常用 `options`：

| 字段 | 说明 |
| --- | --- |
| `inline_hook_backend` | `0`=shadowhook，`1`=frida-gum，`2`=Dobby，`3`=xfqhide_shadow；一般先用 2。 |
| `plt_hook_backend` | spawn 加载监听：`0`=ByteHook，`1`=LSPlt。不 patch linker 正文。 |
| `out_format` | 常用 `traceui`；`xfqtrace` 更大；`"xfttd"` 写并行 `.xfttd`，文本 `.log` 当 sidecar。 |
| `reflection_thread_hook` | 默认 false。要跟 `pthread_create` / `__bionic_clone` 子线程才开。 |
| `lz4_compression` | 建议 `{ "enable": true, "level": 0 }`。 |
| `stop_condition.max_traces` | 命中几次目标调用后自然停。 |
| `hook_format` | 参数/返回值类型，JNI 参数必须谨慎。 |
| `filter` / `filter_display` | 只 trace 指定调用。 |
| `anon_trace` | 目标进入匿名可执行段时继续跟踪。 |
| `memory_trace` | 内存访问记录，默认别开。 |
| `sync_flush` | 排查最后日志时临时开，性能很差。 |
| `logging` | native 日志节奏；不要把 pidcat/logcat 配到这里。 |
| `kpm_superkey` | KernelPatch superkey；不写就没有内置默认值，`inline_hook_backend: 3` fail-closed，session/payload 注册和 `decrypted_image` 的 KPM mmap watch 不启用。值不会写日志；recipe 是本地私有配置，不要提交或发给他人。 |
| `trigger` | arm 后在目标进程内主动调用目标（native 或 Java 模式），不需要 frida；常用字段：native `delay_ms/so_name/offset/args/rearm/make_exec/call_proxy/probe`，Java `class_name/method_name/signature/static/ret/args/retry_ms/max_retries`。适合加壳 App 目标不被自然调用的场景，完整说明见 kit `docs/USAGE.md` §1.5.2。 |
| `multi_thread_trace` | 默认 `false`。2.3 可设 `true`：多线程并发命中时各建独立 VM/logger，trace 名带 `_t<tid>`，并发上限 8，总次数仍受 `max_traces` 限制；不能与 `out_format: "xfttd"` 或 `inline_hook_backend: 3` 组合。 |
| `exclude_ranges` | 按地址段排除噪音。当前引擎不接受 `trace_modules` / `exclude_modules`。 |

目标字段 `target.decrypted_image`：加壳 App 把原库解密到独立镜像执行时设 `true`，或写 SONAME 字符串 / `{ "soname": "...", "mapping": "memfd:...|anon|...", "max_distance": "0x..." }`；引擎会按解密镜像基址计算 `offset`，镜像若延迟出现由 watcher 重 arm。`targets[]` 的每一项同样支持。已移除的旧配置键 `time_warp`、`isolated_trace_process`、`dlopen_watch_hooks` 会被 configure 按未知键拒绝。

## 6. hook_format 速查

JNI 参数通常：`x0=JNIEnv*`，`x1=this/jclass`，业务参数从 `x2` 开始。

```json
{ "args": "env,obj,jstr,jstr", "ret": "jstr" }
{ "args": "env,jclass,jobj,jstr,int", "ret": "jstr" }
{ "args": "env,_,jobj,jstr,jstr,jstr,jstr,jstr,jstr,jstr,jlong,jstr,jlist", "ret": "jobj" }
```

常用类型：`_`、`env`、`obj`/`jobj`、`jclass`、`jstr`、`jbarr`、`jarr`/`jobjarr`、`jlist`、`jset`、`jmap`、`int`、`long`/`jlong`、`bool`、`ptr`、`hex`、`cstr`、`buf.N`、`jmap.diff`/`jlist.diff`/`jbarr.diff`。

写错 `hook_format` 可能触发 CheckJNI/JNI abort；不确定时先不写或只写确认的参数。

## 7. filter / exclude 示例

```json
"filter": { "arg": 2, "type": "int", "op": "eq", "value": 10401 },
"filter_display": "env,obj,int,jobjarr"
```

```json
"filter": {
  "all": [
    { "arg": 2, "type": "int", "op": "eq", "value": 10401 },
    { "arg": 4, "type": "jstr", "op": "contains", "value": "mini/rp" }
  ]
}
```

```json
"filter": {
  "arg": 2,
  "type": "jbarr",
  "op": "contains",
  "encoding": "hex",
  "value": "504B0304"
}
```

默认模块策略是 anchor SO 一定纳入、App SO/匿名段 on-demand 纳入、系统/运行时/trace 工具自身硬排除，常见第三方基础库如 `libmmkv*`、`libprotobuf*`、`libfbjni*`、`libcurl*`、`libcrypto.so`、`libssl.so`、`libc++_shared.so` 默认不 on-demand 纳入。当前引擎 **不接受** `options.trace_modules` / `options.exclude_modules`（写了会 `unsupported config key`）。地址段排除只用 `exclude_ranges`：

```json
"exclude_ranges": [
  { "start": "0x7000000000", "end": "0x7000010000", "reason": "known dispatcher" }
]
```

`options.multi_thread_trace=true`（2.3）让同一目标被多个业务线程并发命中时各建独立 QBDI VM/logger（文件名带 `_t<tid>`）；不能与 `out_format: "xfttd"` 或 `inline_hook_backend: 3` 组合。只抓一个线程的子线程调用仍用 `reflection_thread_hook: true`。多 target（同一 SO）用 `targets[]`，见 kit `docs/USAGE.md` §1.5.1。

新样本不要一开始乱排除；先跑通最小配置，再按 trace 噪音和体积加 `exclude_ranges`。

## 8. Shopee 被动监听 + 主动调用模式

Shopee 示例里有一类很适合回归的写法：先被动等目标 SO 加载并 arm trace，再主动调用 Java/JNI 入口，用 marker + filter 只捕获关心的那次 trace。遇到用户问“怎么稳定触发 Shopee / 怎么只抓自己构造的请求”时，优先看：

```text
examples/com.shopee.vn/recipe.json
examples/com.shopee.vn/主动调用验证.js
```

要点：

- `android_dlopen_ext` 监听目标 `libshpssdk.so`，SO 一出现就 arm。
- arm 成功后 `setTimeout(triggerTestCall, delay_ms)` 主动调用 `com.shopee.shpssdk.wvvvuwwu.vuwuuwvw(byte[], byte[])`。
- payload 里写入 `TRACE_MARKER = "xfqtrace_manual_" + Date.now().toString(16)`。
- `filter_expr` 按 marker 过滤，例如：`x3:jbarr contains hex('<marker>')`，避免把自然业务调用也抓进来。
- 如果只验证 Java/JNI 主动调用是否可用，先跑 `主动调用验证.js`；它不加载 trace 引擎，只打印真实返回值。

这个模式的价值是把“等待业务自然触发”变成“trace armed 后主动触发”，适合 smoke、回归和定位 `hook_format/filter`。

注意：当前默认 kit 是 lite 包，不内置 Shopee APK。使用这个 smoke 前先确认设备已安装 `com.shopee.vn`；如果用户拿的是 full 包或自己把 APK 放进示例目录，`xfq run` 才可能自动安装。

## 9. 注入后端选择

| 维度 | xfinject | frida-server |
| --- | --- | --- |
| 设备侧 server | 不需要 | 需要用户自备/启动。 |
| Frida JS/bypass | 不执行 JS bypass | 支持 `--bypass`。 |
| 默认建议 | AI 自动 trace 优先用 | 旧样本或必须 bypass 时用。 |
| 检测判断 | 不按 Frida 检测解释 | 可能被 Frida 检测。 |

frida-server 不打包进 kit。项目推荐环境：设备侧 `/data/local/tmp/xj3`，Python `frida==16.2.1`、`frida-tools==12.0.0`，设备 server 推荐 16.5.7。

启动示例：

```bash
adb -s <serial> shell su -c '/data/local/tmp/xj3 >/dev/null 2>&1 &'
adb -s <serial> shell pidof xj3
```

## 10. 失败诊断按这四类分

### App 自身问题

先验证不注入时 app 能不能打开：

```bash
adb -s <serial> shell monkey -p <package> 1
```

常见证据：`Unable to instantiate appComponentFactory`、`ClassNotFoundException`、裸启动闪退、什么都不做也打不开。还有：offset 错、业务没触发、filter 太严、SO 在另一个进程、`hook_format` 导致 CheckJNI、`Fatal signal`。

### 环境不干净

测 xfinject 前建议：

```bash
adb -s <serial> shell su -c 'pkill -f xj3; pkill -f frida-server; true'
adb -s <serial> shell am force-stop <package>
```

排查旧进程、旧 `/data/data/<package>/files/xfqtrace_config.json`、选错 serial、frida-server 残留。

### Frida 检测没过

只在 `--inject-backend frida-server` 时考虑。xfinject 下 `--bypass` 会被忽略；如果 xfinject 也崩，优先看 App 自身问题、环境或 trace 引擎问题。

### 工具行为/配置问题

- `armed` 但无 `trace begin`：业务没触发、地址错、filter 太严或进程不对。
- 长时间 `flush #...`：可能是 trace 很久，不要用 timeout 断言失败。
- `skip: another trace is already in progress`：重入/并发触发，不是 Python 卡死。
- `shadowhook init failed`：优先用 `inline_hook_backend: 2`。

## 11. xfq clean 到底清什么

```bash
xfq clean --traces
```

只清本机当前已安装 kit 下：

```text
<kit-root>/examples/*/xfqtrace_logs
```

不会清设备 `/sdcard`、不会清 `/data/data/<package>`、不会 `pm clear`。

长 trace 很容易在 `examples/*/xfqtrace_logs/` 下累积大量文件，建议用户定期执行 `xfq clean --traces -y`；确认旧 kit 版本不再需要时再执行 `xfq uninstall --all-unused -y`。

```bash
xfq uninstall --all-unused   # 删除旧 kit 版本，保留当前版本
xfq uninstall <v>            # 删除指定版本
```

## 12. 样本跑不通时，怎么打包反馈给作者

用户样本跑不通、你改配置仍分不清、或用户明确要发给作者时，按这个顺序做。不要只说「没触发 / 崩溃」。

必须能分清：SO 没加载、已 `armed` 但业务没走、地址错、`hook_format` 错、检测崩溃、环境不干净，还是 trace 其实在正常跑。分类口径用第 10 节那四类。

### 12.1 先收这三样，缺一样先问用户

1. **APK**
   包名、版本、来源（商店 / 用户本地路径）。能拿到 APK 就复制进待发目录，不要让作者猜是哪一版。lite kit 不内置业务 APK。

2. **recipe**
   优先 `examples/<package>/recipe.json`。没有 recipe 就贴 `半自动化trace.js` 顶部 `CONFIG` 的关键段：`target`、`options.inline_hook_backend`、`plt_hook_backend`、`filter`、`hook_format`、`reflection_thread_hook`。不要整份大 JS。

3. **完整命令**
   实际跑过的那一条，包含 `--serial`、`--inject-backend`、`--recipe` / `--script`、`--clear-logs`、`--bypass`（仅 frida-server）。不要事后凭记忆改写。

### 12.2 再收日志，不要整份巨型 trace

从本次 `trace_dir`（一般是 `<kit-root>/examples/<package>/xfqtrace_logs/<N>/`）拿走：

| 文件 | 为什么要 |
| --- | --- |
| `logcat.txt` | 主证据。至少要有 `xfqtrace target` / `armed` / `trace begin` / `trace completed` / `Fatal signal` 附近。 |
| `crash_summary.txt`、`*.crash.txt` | 有崩溃就带。 |
| `xfinject.log` | 默认后端的注入过程。 |
| `hide_kmsg.txt` | 用了 hide/KPM 再带。 |

`.log` / `.log.lz4` 只带**失败那一轮、体积小的**；动辄几百 MB 的 lz4 不要塞进反馈包。大文件只写路径和大小，让作者需要时再要。

同时写清：设备 serial、Android 版本、本次是否 `pm clear` / 是否登录 / 是否首启。

### 12.3 你先分析大概原因，再打包

先自己下结论，再发给作者。结论必须选第 10 节之一，并写已试过什么：

```text
category: App自身 | 环境不干净 | Frida检测 | 工具/配置
guess: <一两句，对应 logcat 里哪一行>
tried: <改过的 offset/filter/backend/清环境，结果是什么>
not_sure: <还缺什么，例如没 APK、没触发步骤>
```

常见对照：

- 裸 `monkey` 都打不开 → App 自身，先别怪注入。
- 无 `xfqtrace armed` → 注入/配置没到引擎。
- 有 `armed` 无 `trace begin` → 业务没走、地址错、filter 太严、进程不对。
- 长时间只有 `flush #...` → 可能仍在跑，不要当失败。
- 只在 `frida-server` 崩、xfinject 正常 → 按 Frida 检测，不要写成引擎坏了。

### 12.4 打成一个目录交给用户发给作者

在临时目录组包，不要把整个 kit、不要把 `xfq clean` 会清掉的历史 `xfqtrace_logs` 全塞进去。打包前检查 `recipe.json`：删掉 `options.kpm_superkey` 或替换为 `<REDACTED>`，不要把真实 superkey、密码、星球下载地址放进反馈包：

```text
xfqtrace-feedback-<package>-<YYYYMMDD>/
  README.txt          # 下面这份清单 + guess
  app.apk             # 有就放；没有就写清包名/版本/哪里下的
  recipe.json         # 或 config-snippet.txt
  command.txt         # 完整命令
  logs/
    logcat.txt
    crash_summary.txt # 有才放
    xfinject.log      # 有才放
```

`README.txt` 模板：

```text
package: <包名 / 版本 / APK 来源>
backend: xfinject | frida-server
command: <完整命令>
target: libxxx.so!0x偏移  或  libxxx.so!<symbol>
sig: <可选，JNI/RegisterNatives 签名>
recipe/js: recipe.json 或 CONFIG 关键段
steps: <触发步骤；是否登录/清缓存/首启>
device: <serial> <Android 版本>
logs: logs/logcat.txt ...
trace_dir: <本地输出目录，大 lz4 只写路径>
category: <四类之一>
guess: <大概原因>
tried: <已试过>
```

然后：

```bash
zip -r xfqtrace-feedback-<package>-<YYYYMMDD>.zip xfqtrace-feedback-<package>-<YYYYMMDD>
```

把 zip 交给用户，由用户发给作者。不要替用户公开上传 APK，不要把密码、superkey、星球下载地址写进包里。

## 13. 时序检测 / anti-trace：已知边界和诊断

时序检测**完全不处理**：引擎没有任何时钟伪装。agent 要能识别这类检测并如实告诉用户，不要承诺"隐身"。

### 引擎默认处理的（与时间无关）

- 匿名可执行段：`xfqtrace-hide` KPM 0.3.9+ 对会话进程把无名 `r-xp` 匿名行降级成 `rw-p`（maps/smaps/smaps_rollup）；没装 KPM 无效。
- session/payload 注册：`options.kpm_superkey` 配置后，引擎在 `xfqtrace_start` 里自己向 `xfqtrace-hide` 注册当前进程和 payload VMA 区间；没配 key 或模块没装时自动跳过。
- 配置文件：xfinject `-app-file` 的 `files/xfqtrace_config.json` 在 `xfqtrace_configure_file_and_start_async` 读入后立即删除。

### 时序检测：明确挡不住

- 被 trace 的函数**内部自计时**（函数自己读时钟算耗时）
- 调用方在函数外面掐表（`clock_gettime`、`System.nanoTime`/`SystemClock`）
- 内联 SVC / 直接 syscall / vDSO 直调
- ARM 硬件计数器 CNTVCT / rdtsc
- 跨线程/跨进程时钟对比（realtime vs monotonic、system_server、Binder 时间戳）

全量 DBI 慢约 1000 倍是物理事实，以上任何一条都能看到真实耗时。引擎不提供任何时钟伪装，这类检测需要用户自行处理（见下）。

### agent 怎么发现 App 在用时序检测

- trace 期间/结束后 App 行为异常：走 anti-tamper 分支、返回错误值、闪退、上报"环境异常"、结果变成垃圾。
- 目标函数自己读时钟（`clock_gettime`、`System.nanoTime`/`SystemClock`、内联 `mrs x0, cntvct_el0`、`svc #0`）。
- App 有"耗时超过阈值就失败"的逻辑，且正常耗时在 ms 级。
- 参考 tracedemo 的 `anti_trace_audit`（native 实现：prologue、maps、时序、mprotect 扰动等），广播 `com.xiaofeng.qbdi.ANTI_TRACE_AUDIT` 可看 App 视角的检测结果。

### 遇到时序检测怎么办（不保证隐身）

- 用 native trigger + filter 选窗口：在 App 自身检测逻辑没在测的时间窗里 trace 目标函数。
- 缩小 trace 范围（`max_traces`、`filter`、`exclude_ranges`），降低真实开销。
- 长时间挂着跑业务的目标：改用轻量 hook（只记调用/参数），不要用全量 DBI。
- 如实告诉用户：这类目标用全量 DBI trace 必然会被时序检测发现，拿到的 trace 可能已经走了 anti-tamper 分支。
