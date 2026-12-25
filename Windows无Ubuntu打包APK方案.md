# Windows 无 Ubuntu 环境打包 APK 方案

## 一、直接结论

**不能在当前 Windows 系统里原生直接打 APK。**

原因（buildozer 官方文档原话）：`python-for-android` 工具链只运行在 Linux / macOS 上，Windows 用户必须提供 Linux 环境（WSL、Docker 或云端 Linux）。

所以「只有 Windows 电脑、没有 Ubuntu」并不等于不能打包，只是**编译这一步要交给 Linux 环境去做**。下面 4 条路线都不需要你手装一个完整的 Ubuntu 桌面，按你的网络和电脑条件选一条即可：

| 路线 | 需要在本机装什么 | 网络要求 | 耗时 | 适合 |
|---|---|---|---|---|
| **A. GitHub Actions 云端打包（推荐）** | 只需浏览器 + Git（本机已有） | 能访问 github.com | 首次约 30–50 分钟，之后约 5–15 分钟（有缓存） | 不想动系统、想以后改代码一键重打 |
| B. Docker Desktop | Docker Desktop（约 1 GB 安装包） | 能拉取 Docker Hub 镜像 | 首次约 30–60 分钟 | 不想用 GitHub、要本地反复打包 |
| C. Google Colab 在线 Linux | 什么都不用装，浏览器即可 | 能访问 Google | 每次会话约 20–40 分钟 | 临时打一次包 |
| D. 一键启用 WSL2 | 管理员 PowerShell 一条命令自动装 Ubuntu | 能访问微软源 | 首次约 30–90 分钟 | 愿意开虚拟化、长期本地打包 |

> 当前电脑检查结果：有 Python 3.13 和 Git，**未检测到 Docker**。之前给你的 `buildozer打包APK操作清单.md` 走的是路线 D。

**最省事的做法：路线 A。** 我已经把打包工作流写好放在项目里：

- `.github/workflows/build-apk.yml` —— 云端自动打包脚本
- `.gitignore` —— 排除本地数据库、缓存与产物

---

## 二、路线 A：GitHub Actions 云端打包（推荐，纯 Windows 操作）

原理：把项目传到 GitHub 仓库，GitHub 免费提供一台 Ubuntu 云主机，按 `.github/workflows/build-apk.yml` 自动跑 buildozer，把生成的 APK 作为可下载附件（Artifact）给你。

### 步骤 1：注册 / 登录 GitHub，新建一个仓库

- 打开 https://github.com → 右上角 `+` → `New repository`
- 仓库名随意，例如 `dtu-binding`；选 **Private（私有）** 也可以（私有仓库每月有免费 2000 分钟额度，本项目一次约 30–50 分钟，够用）
- **不要勾选** Add README / .gitignore / license（保持空仓库）

### 步骤 2：在项目目录初始化 Git 并推上去

在 PowerShell 里执行（把 `你的GitHub用户名` 换成实际账号）：

```powershell
cd "C:\Users\LQL\Desktop\佩浦\加弹挂丝扫码绑定锭位号"
git init
git add .
git commit -m "加弹挂丝扫码绑定锭位号 v1.0"
git branch -M main
git remote add origin https://github.com/你的GitHub用户名/dtu-binding.git
git push -u origin main
```

首次 push 会弹出 GitHub 登录窗口，按提示授权即可（或使用 Personal Access Token 作为密码）。

> `.gitignore` 已排除 `pda_app/data/`（本机测试数据库）、`pda_app/bin/`、`__pycache__` 等，不会把本地数据传上去。

### 步骤 3：等待自动打包

- 推送后打开仓库页面 → 顶部 **Actions** 标签
- 看到工作流「打包 Android APK（云端 Linux，无需本机装 Ubuntu）」正在运行（黄色转圈）
- 首次约 30–50 分钟（要下载 Android SDK / NDK / Gradle 并编译）；成功后变绿色对勾

### 步骤 4：下载 APK

- 点进这次运行记录 → 页面底部 **Artifacts** → 点击 `dtubinding-apk` 下载 zip
- 解压得到 `dtubinding-1.0-arm64-v8a_armeabi-v7a-debug.apk`
- 按 `buildozer打包APK操作清单.md` 的「阶段 6」拷到 PDA 安装；「阶段 7」设置 Newland 键盘模拟 + Enter 扫码输出

### 以后改了代码怎么重打

```powershell
cd "C:\Users\LQL\Desktop\佩浦\加弹挂丝扫码绑定锭位号"
git add .
git commit -m "修改说明"
git push
```

推上去后 Actions 自动重跑（或手动点 Actions → 工作流 → Run workflow）。有 SDK/NDK 缓存，一般 5–15 分钟出 APK。

### 如果打包失败

- 运行记录 → 失败的那一步 → 展开日志；同时 Artifacts 里会有 `build-log` 压缩包（完整 buildozer 日志）
- 常见原因和处理：
  - `aapt` 报中文标题错误 → 把 `pda_app/buildozer.spec` 的 `title` 临时改成英文 `DTU Binding` 再推
  - `p4a` 报 SDK / NDK 版本不匹配 → 删除 `pda_app/buildozer.spec` 里的 `p4a.branch = master` 一行，并把 `android.sdk`、`android.ndk` 改成该分支要求的版本后重打
  - 下载超时 → 直接点 **Re-run all jobs** 重试，多数是临时网络问题

---

## 三、路线 B：Docker Desktop（本地打包，不装 Ubuntu）

Docker 容器内部就是 Linux，等价于一个随用随删的 Ubuntu，不用自己配依赖。

1. 安装 Docker Desktop for Windows（https://www.docker.com/products/docker-desktop/ ），安装时保持默认使用 WSL2 后端即可，装完重启。
2. Docker 挂载路径含中文容易出问题，先把 `pda_app` 复制到纯英文路径（PowerShell）：

```powershell
robocopy "C:\Users\LQL\Desktop\佩浦\加弹挂丝扫码绑定锭位号\pda_app" "C:\dtu_build\pda_app" /E /XD __pycache__ data .buildozer bin
cd C:\dtu_build\pda_app
New-Item -ItemType Directory -Force .buildozer_cache | Out-Null
docker run --rm -v "${PWD}:/home/user/hostcwd" -v "${PWD}\.buildozer_cache:/home/user/.buildozer" kivy/buildozer -v android debug
```

3. 首次会拉取 `kivy/buildozer` 镜像（数 GB）并下载 SDK/NDK，约 30–60 分钟；成功后 APK 在 `C:\dtu_build\pda_app\bin\`。
4. 以后改代码：重新 robocopy → 再执行同一行 `docker run ...`，缓存保留在 `.buildozer_cache`，会快很多。

---

## 四、路线 C：Google Colab（浏览器里的 Linux，零安装）

适用于能访问 Google 的网络环境：

1. 打开 https://colab.research.google.com → 新建笔记本
2. 把项目 `pda_app` 文件夹压缩为 `dtu.zip`，左侧文件栏上传
3. 新建代码单元格，逐个执行：

```bash
!unzip -q dtu.zip -d /content/dtu
!apt-get -qq update && apt-get -qq install -y zip unzip openjdk-17-jdk python3-pip python3-venv autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake libffi-dev libssl-dev automake autopoint gettext build-essential ccache libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev libgstreamer1.0-dev gstreamer1.0-plugins-base libgles2-mesa-dev libgl1-mesa-dev
!pip -q install "cython<3" "buildozer==1.5.0"
%cd /content/dtu
!buildozer -v android debug
!ls -lh bin/
```

4. 打包完成后下载：

```python
from google.colab import files
import glob
files.download(glob.glob('/content/dtu/bin/*.apk')[0])
```

注意：Colab 会话关闭后环境清空，每次都要重下 SDK/NDK；免费会话可能中途断开，适合临时出包。

---

## 五、路线 D：一条命令装 WSL2（其实不用找 Ubuntu 安装盘）

管理员 PowerShell 执行：

```powershell
wsl --install -d Ubuntu-22.04
```

系统会自动启用 WSL2 与虚拟机平台并安装 Ubuntu 22.04（需重启一次；BIOS 需开启虚拟化）。装好后直接按 `buildozer打包APK操作清单.md` 的阶段 2 往后执行即可。

---

## 六、三种路线怎么选

- **不想动电脑系统 → 路线 A（GitHub Actions）**：工作流已写好，按第二节推代码即可。
- **不想把代码放 GitHub、要本机反复打包 → 路线 B（Docker）或 D（WSL2）**。
- **只临时打一次包、能访问 Google → 路线 C（Colab）**。

无论哪条路线产出 APK，后续安装、Newland 扫码输出设置、导出路径与验收步骤都与 `buildozer打包APK操作清单.md` 阶段 6–8 一致。

---

## 七、Gitee（Gitee Go）能否线上打包？

Gitee 自带 CI 叫 **Gitee Go**（仓库左侧「流水线」），理论上能做云端构建，但**直接用它打本项目的 APK 不现实**，原因：

1. **语法不通用**：跑的是仓库根目录 `.workflow/*.yml`（stages / steps + `build@golang`、`build@maven` 等插件），与 GitHub Actions 的 `.github/workflows/*.yml` 不是同一套，本方案里的工作流不能直接搬过去，要重写。
2. **免费额度不够**：单仓库 200 分钟永久 + 个人每月约 500 分钟（1000 核分，按 2C4G 折算）。buildozer 首次要下载 Android SDK / NDK / Gradle 并编译 Kivy、openpyxl 等 Python 依赖，正常机器都要 40–90 分钟，低配机器更久，打一两次就可能耗尽额度。
3. **环境不匹配**：Gitee Go 免费构建插件（Python / Shell 等）是固定精简环境，不保证有 JDK 17、SDL2 等 buildozer 依赖，也不能像 Docker 那样自由指定镜像、装系统包。
4. **网络瓶颈**：buildozer 需要从 `dl.google.com` 下载 Android SDK/NDK、从 GitHub 拉 python-for-android、从 PyPI 装包；Gitee 构建机在国内，访问 Google 源通常不通，这一步最容易卡死。
5. 只有 **Gitee 企业版流水线**带「基于镜像的脚本执行」能力（可指定 `kivy/buildozer` 这类自定义镜像再执行命令），个人免费版用不了，且一样受第 4 条网络限制。

### 如果代码想放 Gitee，怎么结合打包

- **Gitee 管代码 + GitHub 只做打包（推荐）**：本机 git 配两个远程，`git push gitee main` 和 `git push github main` 各推一份；打包只发生在 GitHub Actions，成果从 Actions 的 Artifacts 下载。代码仍然完整存在 Gitee，谁平时看 Gitee 就看 Gitee。
- 或者用 Gitee 仓库的「镜像管理」从 GitHub 定时同步，保持两边一致。
- **完全不想碰 GitHub**：走路线 B（Docker Desktop）、C（Colab）或 D（WSL2），与 Gitee 无关。

> 一句话：**Gitee 可以当代码仓库，但不适合当这台 APK 的云端打包机**；线上打包仍建议用 GitHub Actions。
