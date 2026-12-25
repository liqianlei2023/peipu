# buildozer 打包 Android APK 操作清单（Python / Kivy / 新大陆 PDA）

适用环境：Windows 11 + WSL2（Ubuntu 22.04）→ 生成 APK → 安装到新大陆 Newland AIDC（Android 9+）
目标项目：`C:\Users\LQL\Desktop\佩浦\加弹挂丝扫码绑定锭位号`
预计耗时：首次打包约 30–90 分钟（需下载 Android SDK / NDK / Gradle）；后续改代码重编约 2–5 分钟。

---

> 若**不想在本机装 Ubuntu / WSL**，可改用 `Windows无Ubuntu打包APK方案.md` 中的 **GitHub Actions 云端打包**（仓库已附 `.github/workflows/build-apk.yml`，推代码即可出 APK）或 Docker / Colab 方案；打包产物拿到后仍按本清单阶段 6 起操作。

---

## 阶段 1 · Windows 开启 WSL2

- [ ] **1.1 以管理员身份打开 PowerShell**，执行以下两条命令开启 WSL 与虚拟机平台：

```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```

- [ ] **1.2 重启电脑**（必须）。
- [ ] **1.3 安装 Ubuntu 22.04 LTS**：在 Microsoft Store 搜索「Ubuntu 22.04 LTS」安装；或管理员 PowerShell 执行 `wsl --install -d Ubuntu-22.04`。
  > 建议 Ubuntu 22.04（自带 Python 3.10，与 buildozer/p4a 兼容性最好；不建议 24.04 的 Python 3.12）。
- [ ] **1.4 首次启动 Ubuntu**，设置 Linux 用户名与密码，确认版本：

```bash
cat /etc/os-release | head -n 2
python3 --version
```

- [ ] **1.5 确认磁盘剩余空间 ≥ 20 GB**（WSL2 + SDK/NDK + 编译缓存占用较大）。

---

## 阶段 2 · 把项目复制进 WSL（不要直接在 /mnt/c 下编译）

> 重要：在 `/mnt/c`（Windows 盘挂载目录）下编译会出现权限异常、大小写问题且速度很慢。

- [ ] **2.1 在 Ubuntu 中复制项目到.home 目录**（路径按实际 Windows 用户名调整）：

```bash
mkdir -p ~/peipu
cp -r "/mnt/c/Users/LQL/Desktop/佩浦/加弹挂丝扫码绑定锭位号" ~/peipu/dtu
cd ~/peipu/dtu/pda_app
ls -la
```

- [ ] **2.2 确认能看到 `main.py`、`buildozer.spec`、`core/`、`screens/`**。

---

## 阶段 3 · 安装 Ubuntu 系统依赖与 buildozer

- [ ] **3.1 更新源并安装编译依赖**：

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv python3-dev build-essential git curl unzip zip \
    openjdk-17-jdk ccache ninja-build libffi-dev libssl-dev \
    libjpeg-dev zlib1g-dev libpng-dev libfreetype6-dev \
    libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev \
    libportmidi-dev libgstreamer1.0-dev gstreamer1.0-plugins-base \
    libgles2-mesa-dev libgl1-mesa-dev ca-certificates
```

- [ ] **3.2 检查 Java 与 Python 版本**：

```bash
java -version        # 需 openjdk 17
python3 --version    # 建议 3.10
```

- [ ] **3.3 创建 Python 虚拟环境并安装 buildozer**（`cython<3` 是关键，避免与 p4a 的兼容问题）：

```bash
python3 -m venv ~/venv-dtu
source ~/venv-dtu/bin/activate
pip install --upgrade pip setuptools wheel
pip install "cython<3" "buildozer==1.5.0"
buildozer --version
```

- [ ] **3.4 国内网络慢时配置 pip 镜像**（可选，仅加速 pip 下载，不影响 SDK 下载）：

```bash
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

---

## 阶段 4 · 核对打包配置 buildozer.spec

- [ ] **4.1 打开 `~/peipu/dtu/pda_app/buildozer.spec`**，逐项核对：

| 配置项 | 当前值 | 核对要点 |
|---|---|---|
| `title` | `挂丝扫码绑定锭位号` | 中文标题；若打包报 aapt 编码错误，临时改为英文如 `DTU Binding` |
| `package.name` / `package.domain` | `dtubinding` / `com.peipu` | 保持英文小写，勿含中文与空格 |
| `requirements` | `python3,kivy,openpyxl,pyjnius` | `pyjnius` 用于调用 Android 震动/通知与扫码广播 |
| `android.minapi` | `28` | 对应 Android 9，匹配新大陆 PDA |
| `android.api` / `android.sdk` | `33` / `33` | 编译用 SDK 版本，向下兼容 Android 9 |
| `android.ndk` | `25b` | buildozer 会自动下载 |
| `android.archs` | `arm64-v8a, armeabi-v7a` | 同时覆盖 64 位与 32 位 PDA；确定机型架构后可只留一个以减小体积 |
| `android.permissions` | INTERNET, ACCESS_NETWORK_STATE, VIBRATE, CAMERA, 存储, WAKE_LOCK, FOREGROUND_SERVICE | 覆盖扫码、震动、离线存储、后台自动上传 |
| `p4a.branch` | `master` | 若 master 编译异常，可删除此行改用 buildozer 默认分支重试 |
| `android.accept_sdk_license` | `True` | **必须保留**：自动同意 Android SDK 许可；若缺少，无人值守环境（GitHub Actions、脚本）会打印许可全文等输入而失败 |

- [ ] **4.2（可选）准备应用图标**：把 250×250 PNG 命名为 `icon.png` 放到 `pda_app/` 下，并在 spec 中增加 `icon.filename = icon.png`。不设置则用默认图标，不影响打包。

---

## 阶段 5 · 首次打包（自动下载 SDK / NDK / Gradle）

- [ ] **5.1 确保网络可访问** `dl.google.com`、`github.com`、`pypi.org`（需要稳定外网；公司内网如有代理需先配置 `http_proxy`/`https_proxy`）。
- [ ] **5.2 执行打包**（建议保留日志）：

```bash
cd ~/peipu/dtu/pda_app
source ~/venv-dtu/bin/activate
buildozer -v android debug 2>&1 | tee build.log
```

- [ ] **5.3 等待完成**，成功时输出类似：

```
Build succeeded
The .apk can be found in bin/
```

- [ ] **5.4 确认 APK 文件存在**：

```bash
ls -lh bin/
# 示例：dtubinding-1.0-arm64-v8a_armeabi-v7a-debug.apk
```

> 中途断网或下载失败属常见情况，直接重跑同一条命令即可续传；若反复失败见「阶段 8 报错排查」。

---

## 阶段 6 · 安装到新大陆 PDA

- [ ] **6.1 把 APK 拷到 Windows 桌面或 U 盘 / 通过微信文件传输助手发到 PDA**。
- [ ] **6.2 PDA 开启未知来源安装**：`设置 → 安全 → 允许安装未知应用`（Android 9 路径可能为「安装未知应用」）。
- [ ] **6.3 在 PDA 文件管理器中点击 APK 安装**。
- [ ] **6.4（备选）用 ADB 安装**：PDA 开启「开发者选项 → USB 调试」，Windows 安装 ADB 后执行：

```bash
adb devices
adb install -r "D:\...\dtubinding-1.0-arm64-v8a_armeabi-v7a-debug.apk"
```

- [ ] **6.5 确认 PDA 为 Android 9 及以上**，且能正常打开 App 并显示登录页。

---

## 阶段 7 · PDA 扫码与后台设置（关键，决定能否正常扫码与自动上传）

- [ ] **7.1 设置 Newland 扫描输出方式**：进入 `设置 → 扫描设置 / 扫描引擎 → 输出方式`，选择**键盘模拟（Keyboard Wedge）**，结束符选 **Enter（回车）**。
  > 本项目默认按键盘模拟模式全局捕获扫码内容，不依赖输入框焦点，上线最快。
- [ ] **7.2（如改用广播模式）**：先确认设备实际广播 action 与 extra 字段名，再修改 `pda_app/platform_android/scanner.py` 中的 `BROADCAST_ACTIONS` 与 `EXTRA_KEYS`，重新执行阶段 5 打包。
- [ ] **7.3 允许后台运行与通知**：系统设置中把本 App 加入「电池优化白名单 / 允许后台运行」，并允许通知，保证常驻通知与自动上传不被系统杀掉。
- [ ] **7.4 连接车间 Wi-Fi**，确保 PDA 与电脑端在同一局域网。
- [ ] **7.5 核对中文显示与界面配色**：`font_setup.py` 自动加载系统 `/system/fonts/DroidSansFallback.ttf` 等中文字体；界面为浅色高对比、纯色按钮与白底浅色弹窗。若开机后中文仍显示方块，把开源中文字体 `DroidSansFallback.ttf` 放到 `pda_app/assets/` 后重打包（buildozer.spec 已允许打包 `ttf/ttc`，随包字体会被优先加载）。
- [ ] **7.6 确认存储权限**：首次启动 App 会动态申请「读写外部存储」权限，请点「允许」，否则表格无法写入公共 Download 目录。导出默认路径为 `/storage/emulated/0/Download/挂丝绑定表/`；若设备为 Android 10+ 且写入受限，会自动回退到 `/storage/emulated/0/Android/data/com.peipu.dtubinding/files/exports/`（具体路径在「导出成功」弹窗中可见）。

---

## 阶段 8 · 现场验收测试（按顺序逐项打勾）

- [ ] **8.1 登录**：默认账号 `admin`，密码 `123456`（本地离线可登录）。
- [ ] **8.2 机台基础配置**：新增机台 `A03`，锭位数 `384`；返回首页确认下拉框出现 `A03（384锭）`。
- [ ] **8.3 新建任务并扫码**：选 A03 → 新建任务 → 扫描 `P4015-368dt/288F-L3-39#-11-2026/12/20/06`。
  - 预期：1 号锭位显示「已绑定」，批号 `P4015`、规格 `368dt/288F`、卷绕机锭位号 `L3-39#-11`、日期 `2026/12/20`、落次 `06`，光标自动跳到 2 号。
- [ ] **8.4 连扫 4 次**：预期自动跳到下一行组 `9-12`，全程未出现选列表。
- [ ] **8.5 绕圈拐弯验证**（可用「下一组」快速跳到末组）：内侧末组 `377-380` 扫完 → 下一组应为 `381-384`，再倒序回 `5-8`。
- [ ] **8.6 重复码与异常码**：重复扫同一码应弹窗提示；扫一个格式不符的码应保留原文并允许手填。
- [ ] **8.7 导出表格**：点「结束并导出表格」，核对《原丝锭位记录跟踪表》版式：机号/投丝日期/原丝规格/原丝批号来自二维码解析，班别班次留空；每个锭号格内为原丝位号与日期；「扫码明细」工作表含落次与二维码原文（见需求文档 9.1 节）。核对「导出成功」弹窗显示的路径，并在 PDA 文件管理器中 `/storage/emulated/0/Download/挂丝绑定表/` 找到该文件。
- [ ] **8.7b 新增用户**：首页「用户管理」新增一个账号并退出、用新账号登录验证；确认当前登录账号与最后一个账号不可删除。
- [ ] **8.8 自动上传与网页下载**：电脑双击 `启动电脑端网页服务.bat`，PDA「同步状态」填入 `http://电脑IP:8000` 并点「立即同步」；电脑浏览器打开 `http://127.0.0.1:8000`，确认列表可见、可预览、可下载。

---

## 阶段 9 · 常见报错排查

| 报错 / 现象 | 原因 | 处理 |
|---|---|---|
| `Unable to find Android SDK` / `cmdline-tools not found` | SDK 未下载完整或网络中断 | 保持网络畅通重跑打包；必要时手动下载 Android SDK commandline-tools 到 `~/.buildozer/android/platform/android-sdk` |
| `Cython` 相关编译错误 / `ModuleNotFoundError: Cython` | Cython 3 与 p4a 不兼容 | 在虚拟环境中执行 `pip install "cython<3"`，再 `buildozer android clean` 后重编 |
| `Gradle build failed` / `Could not resolve ...` | 下载依赖超时或代理问题 | 配置代理后重跑；执行 `buildozer android clean`，必要时删 `~/.gradle/caches` 重试 |
| `NDK not found` / `android-ndk` 解压失败 | NDK 自动下载失败 | 确认磁盘空间 ≥20GB，删除 `~/.buildozer/android/platform/` 下残缺目录后重编 |
| `No module named jnius` / pyjnius 编译失败 | 缺 `libffi-dev` 或 `python3-dev` | 补装阶段 3.1 的系统依赖，确认 spec 中 `requirements` 含 `pyjnius` |
| `Permission denied` / 编译极慢 | 项目放在 `/mnt/c` 下 | 把项目复制到 `~/peipu/dtu` 再打包 |
| SSL / 证书校验错误 | 系统缺 CA 证书或时间不对 | `sudo apt install ca-certificates && sudo update-ca-certificates`；核对系统时间 |
| 安装提示「应用未安装 / 与设备不兼容」 | CPU 架构或 Android 版本不匹配 | PDA 执行 `adb shell getprop ro.product.cpu.abi` 查看架构，确保 `android.archs` 包含它；确认 Android ≥ 9 |
| aapt 报中文标题错误 | 个别 SDK 版本对中文 title 处理异常 | spec 中把 `title` 临时改为英文，打包成功后再评估 |
| 安装完成后扫码无反应 | 扫描输出方式不是键盘模拟 | 按阶段 7.1 设置「键盘模拟 + Enter 结束符」 |
| 后台自动上传被系统被杀 | 电池优化限制 | 按阶段 7.3 加白名单并允许通知 |
| 云端构建 20 多秒就"成功"却没 APK | `buildozer ... \| tee build.log` 的管道返回码取自 `tee`，掩盖了 buildozer 失败 | 先执行 `set -o pipefail` 再运行，或直接 `buildozer -v android debug`，看真实退出码 |
| 日志末尾是一大段 Google「SDK 许可协议」全文后退出码 1 | 无人值守环境（CI/脚本）里 buildozer 打印许可全文等键盘输入 y | `buildozer.spec` 的 `[app]` 段加 `android.accept_sdk_license = True` |
| `No files were found with the provided path: pda_app/bin/*.apk` | 上一步编译实际失败了，产物没生成 | 先修编译步骤报错；本地看 `pda_app/bin/` 是否有 apk 再决定是否上传 |
| `android.keystore = false` 导致签名异常 | buildozer 没有 `android.keystore` 这个配置项，`false` 会被当路径 | 删除该行，debug 包用默认 debug 签名即可 |
| `ImportError: cannot import name 'capture_logging' from 'pip._internal.utils.logging'`，报错路径含 `venv/lib/python3.14` | p4a（2026 版默认 Python 3.14.2）把目标 site-packages 写进 `PYTHONPATH` 后调用 venv 里的 pip，pip 代码与子模块版本串味 | `pda_app/buildozer.spec` 钉 `p4a.commit = 3762c88c…`（Python 3.11.13 时代）并设 `p4a.source_dir` 指向打过补丁的 p4a（见下两条） |
| `ModuleNotFoundError: No module named 'math'` + `ERROR Backend 'setuptools.build_meta:__legacy__' is not available`，日志里有 `python3 -m build --wheel` / `Creating isolated environment: venv+pip` | kivy、pyjnius 配方走 `PyProjectRecipe`，用 `python -m build` 构建 wheel；build 默认再建一层隔离虚拟环境，其 python 找不到 hostpython 的 C 扩展（`lib-dynload`），连 `math` 都导不进来 | `python tools/patch_p4a.py` 会给 `recipe.py` 的 `build_args` 加 `--no-isolation --skip-dependency-check`（并把 `wheel` 加入 hostpython 预装包），CI 第 6b 步已自动执行 |
| 明明给 p4a 打了补丁，重新编译后报错却和没打一样 | buildozer 每次编译前都会 `git reset --hard p4a.commit`（`targets/android.py` 的 `_install_p4a`），工作区里的补丁被整体还原 | 在 `buildozer.spec` 的 **`[app]` 段**（必须，不能追加到文件末尾，否则落进 `[buildozer]` 段无效）加 `p4a.source_dir = <已打补丁的 p4a 绝对路径>`；buildozer 检测到该项就跳过 clone / reset，直接用这份 p4a。CI 第 6b 步自动写入并 grep 校验补丁在盘 |

---

## 阶段 10 · 日常改代码后的快速重编

```bash
cd ~/peipu/dtu/pda_app
source ~/venv-dtu/bin/activate

# 改完 .py 文件后增量编译（保留 SDK/NDK 缓存，约 2–5 分钟）
buildozer android debug

# 遇到缓存异常时强制全量重编
buildozer android clean
buildozer android debug

# 查看更详细日志
buildozer -v android debug 2>&1 | tee build.log
```

Windows 上改完代码后，同步到 WSL 再打包：

```bash
rsync -av --exclude='bin' --exclude='.buildozer' \
  "/mnt/c/Users/LQL/Desktop/佩浦/加弹挂丝扫码绑定锭位号/pda_app/" \
  ~/peipu/dtu/pda_app/
```

> 若 WSL 未安装 rsync：`sudo apt install -y rsync`；或直接覆盖对应 `.py` 文件。

---

## 一页速查（按顺序执行）

```bash
# ① Windows 管理员 PowerShell：开启 WSL2 → 重启 → 安装 Ubuntu 22.04
# ② Ubuntu 内：
sudo apt update && sudo apt install -y python3-venv python3-dev build-essential git \
  openjdk-17-jdk ccache libffi-dev libssl-dev libjpeg-dev zlib1g-dev libpng-dev \
  libfreetype6-dev libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev \
  libgstreamer1.0-dev libgles2-mesa-dev ca-certificates

mkdir -p ~/peipu && cp -r "/mnt/c/Users/LQL/Desktop/佩浦/加弹挂丝扫码绑定锭位号" ~/peipu/dtu
python3 -m venv ~/venv-dtu && source ~/venv-dtu/bin/activate
pip install "cython<3" "buildozer==1.5.0"
cd ~/peipu/dtu/pda_app
buildozer -v android debug 2>&1 | tee build.log
# ③ 产物在 bin/ 目录 → 传到 PDA 安装 → 按阶段 7 设置扫码 → 按阶段 8 验收
```
