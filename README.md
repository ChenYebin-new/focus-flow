# FocusFlow

FocusFlow 是一个本地优先的 Windows 学习计时器。你可以创建学习项目，选择正向计时或倒计时，暂停/继续并保存每次专注记录。所有学习数据仅保存在本机，不需要账号，也不需要联网。

## 功能

- 学习项目的新建、重命名、归档和恢复；
- 三页面桌面界面：专注、统计和设置；
- 自由正向计时、25/45/60 分钟快捷倒计时，以及任意 1～720 分钟倒计时；
- 番茄钟流程：25 分钟专注、5 分钟短休息，每完成 4 轮后建议 15 分钟长休息；
- 每日专注目标：默认 120 分钟，可在设置页调整为 30～720 分钟；
- 开始、暂停、继续、结束并保存、放弃；
- 倒计时自动结束、记录保存和 Windows 通知；
- 重启后恢复未结束的计时，或按上次保存状态结算；
- 关闭窗口后驻留系统托盘，专注计时不会中断；
- 今日目标进度、本自然周（周一至周日）学习趋势、本周项目排行与最近记录；
- 休息会单独保存以便复盘，但不会计入学习时长、每日目标或学习统计。

## 环境要求

- Windows 10 或 Windows 11；
- Git（用于克隆仓库）；
- Python 3.13；Python 3.11 或更高版本预计也可运行。

SQLite 不需要单独下载安装：Python 自带 `sqlite3` 模块。学习数据默认保存在：

```text
%APPDATA%\FocusFlow\focusflow.db
```

该数据库文件包含个人学习记录，已被 Git 忽略，不会上传到 GitHub。

## 免 Python 使用：Windows EXE

发布后可在 GitHub Release 下载以下任一文件，无需安装 Python 或 SQLite：

- `FocusFlow-v1.2.1-windows-x64-portable.zip`：解压后运行其中的 `FocusFlow.exe`。请保留 `FocusFlow.portable` 和 `data` 文件夹；个人数据将保存为 `data\focusflow.db`，适合 U 盘或随文件夹迁移使用。
- `FocusFlow-Setup-v1.2.1-windows-x64.exe`：安装到当前 Windows 用户目录，提供开始菜单、可选桌面快捷方式与卸载入口；个人数据仍使用 `%APPDATA%\FocusFlow\focusflow.db`，卸载应用不会删除数据。

右上角关闭窗口会将应用隐藏到系统托盘，活动计时会继续。需要真正退出时，右键点击托盘图标并选择“退出 FocusFlow”。首次打开未签名的个人应用时，Windows 可能显示信誉提示。

## 从 GitHub 克隆并运行

以下步骤适用于第一次在新电脑上运行项目。所有命令均在 PowerShell 中执行。

### 1. 克隆仓库并进入项目目录

```powershell
git clone https://github.com/ChenYebin-new/focus-flow.git
cd focus-flow
```

如仓库地址变更，请将第一条命令中的地址替换为 GitHub 页面显示的 HTTPS 地址。

### 2. 确认 Python 已安装

```powershell
python --version
```

输出应为 `Python 3.11` 或更高版本。若系统提示找不到 `python`，请先安装 Python，并在安装时勾选“Add Python to PATH”。

### 3. 创建独立虚拟环境

虚拟环境会将 FocusFlow 的依赖安装在当前项目的 `.venv` 目录中，不会影响电脑上其他 Python 项目。

```powershell
python -m venv .venv
```

### 4. 安装依赖

推荐先激活虚拟环境：

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

若 PowerShell 因执行策略阻止 `Activate.ps1`，无需修改系统设置；可跳过激活，直接运行：

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 5. 启动应用

激活虚拟环境后：

```powershell
python main.py
```

未激活虚拟环境时：

```powershell
.\.venv\Scripts\python.exe main.py
```

首次启动后，先在左侧点击“新建”创建一个学习项目，再选择正向计时或倒计时并开始专注。

## 运行测试

在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m pytest
```

测试会验证项目管理、正向/倒计时、暂停恢复和中断恢复等核心业务逻辑。

## 构建 Windows 发行物

仅维护者需要安装构建依赖；普通源码运行不需要 PyInstaller：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

构建脚本会先运行测试，生成便携版 ZIP 与 `SHA256SUMS.txt` 到 `release/`。如需同时生成安装程序，请先安装 Inno Setup 6，再执行同一命令。完整的本地构建、校验和与 GitHub Draft Release 操作见 [docs/release-guide.md](docs/release-guide.md)。

## 项目文件说明

```text
app/                 FocusFlow 的界面、业务逻辑和 SQLite 数据层
assets/icon/         AI 生成的应用图标及 Windows ICO 资源
tests/               自动化测试
main.py              应用启动入口
requirements.txt     可复现的 Python 依赖清单
requirements-build.txt  仅用于构建 EXE 的依赖
scripts/             Windows 构建脚本
installer/           Inno Setup 安装程序配置
docs/                发布与维护文档
.gitignore           Git 忽略规则
```

不要提交 `.venv/`、`__pycache__/`、`.pytest_cache/` 或个人学习数据库文件；其他人在克隆后可根据本 README 和 `requirements.txt` 重建运行环境。

## 当前边界

本版本不包含开机启动、深色模式、CSV 导出、云同步、在线账户或代码签名证书。系统托盘和 Windows EXE 已支持；线上 GitHub Release 仍由维护者在校验后手动创建。

## 更新日志

后续每次功能、依赖、运行方式或重要修复发生变化时，都会同步更新本节。

### v1.2.1 — 2026-08-13

- 修复在 `1080×700`、`1080×725` 等紧凑窗口尺寸下，大号时钟数字和冒号可能被上下裁切的问题；计时卡会自动缩小字号、留白和间距，并在窗口恢复后还原完整布局；
- 为计时数字区域增加稳定高度与抗压缩保护，拖动缩放窗口时不会改变计时数值或造成控件重叠；
- 普通计时与倒计时不再保留空白的番茄钟轮次占位；番茄钟紧凑布局仍会显示当前轮次；
- 增加三种窗口尺寸及紧凑番茄钟场景的 `pytest-qt` 回归测试；更新 Windows 便携版和安装版文件名至 `v1.2.1`。

### v1.2.0 — 2026-08-13

- 新增 AI 生成的 FocusFlow 专属图标，并接入窗口、任务栏、系统托盘、便携 EXE 与安装程序；
- 新增系统托盘交互：关闭窗口后继续后台计时，可从托盘恢复或明确退出；
- 新增 Windows x64 便携版构建、SHA-256 校验和、Inno Setup 安装器配置与 GitHub Draft Release 指南；
- 便携版数据保存于应用目录的 `data\focusflow.db`，安装版和源码运行继续兼容 `%APPDATA%\FocusFlow\focusflow.db`；
- 增加版本、资源路径、便携数据库与显式退出的自动化测试，并完成打包前的质量审查。

### v1.1.2 — 2026-08-13

- 优化主时钟显示：数字与半角冒号分开排版，提升大号计时的对齐与可读性；
- 统计范围改为本自然周，图表固定按“周一”至“周日”显示，本周项目排行使用相同范围；
- 修复项目下拉选择的弹出列表样式，多个项目名称、悬停态和选中态均可清晰阅读；
- 增加自然周边界、时钟结构和多项目下拉选择回归测试。

### v1.1.1 — 2026-08-13

- 重做为精致浅色工作台界面：修复文字与背景重叠，统一字体、颜色层级、按钮、卡片、列表和输入控件的可读性；
- 主计时区采用高对比深色数字与浅色表面，番茄钟完成后显示明确的下一步提示；
- 番茄钟轮次、待开始休息/下一轮专注及其项目关联会保存到本地，重启后仍可继续；
- 修复已过期的倒计时在重启时按完整计划时长结算；修正“今日完成番茄钟”的统计范围；
- 增加旧版 SQLite 迁移、番茄钟状态、恢复结算、项目锁定与界面可读性测试，并完成深度代码审查。

### v1.1.0 — 2026-08-12

- 升级为“专注 / 统计 / 设置”三页面现代卡片界面；
- 新增 25/5 番茄钟流程，四轮专注后建议 15 分钟长休息，且休息由用户手动开始；
- 新增可调整的每日专注目标、目标进度、近 7 天趋势和本周项目排行；
- 学习与休息记录分开保存，休息不会计入学习时长或目标；
- SQLite 自动迁移旧版数据，保留已有项目与学习记录；
- 扩展业务和界面回归测试，覆盖番茄钟、目标设置与三页面导航。

### v1.0.2 — 2026-08-12

- 将模式选择改为带明确选中高亮的“正向计时 / 倒计时”按钮，避免模式状态不清晰；
- 修复预设和手动分钟输入后的显示刷新，选择时长后立即更新大号倒计时显示；
- 补充真实按钮点击的界面回归测试，确保倒计时启动后显示剩余时间。

### v1.0.1 — 2026-08-12

- 修复倒计时模式切换：选择倒计时后可立即选择时长并显示预设剩余时间；
- 修复倒计时启动后的显示逻辑：运行中始终显示倒计时剩余时间，不再误显示为正向计时；
- 增加倒计时模式选择、启动及正向计时切换的界面回归测试。

### v1.0.0 — 2026-08-12

- 初始发布 Python + PySide6 + SQLite 桌面学习计时器；
- 支持学习项目管理、正向计时、倒计时、暂停恢复和本地学习记录；
- 支持倒计时完成提醒及意外关闭后的计时恢复；
- 补充从 GitHub 克隆、创建虚拟环境、安装依赖、启动和测试的完整 Windows 指南。
