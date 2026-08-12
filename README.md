# FocusFlow

FocusFlow 是一个本地优先的 Windows 学习计时器。你可以创建学习项目，选择正向计时或倒计时，暂停/继续并保存每次专注记录。所有学习数据仅保存在本机，不需要账号，也不需要联网。

## 功能

- 学习项目的新建、重命名、归档和恢复；
- 正向计时、25/45/60 分钟快捷倒计时，以及任意 1～720 分钟倒计时；
- 开始、暂停、继续、结束并保存、放弃；
- 倒计时自动结束、记录保存和 Windows 通知；
- 重启后恢复未结束的计时，或按上次保存状态结算；
- 今日已记录总时长与最近学习记录。

## 环境要求

- Windows 10 或 Windows 11；
- Git（用于克隆仓库）；
- Python 3.13；Python 3.11 或更高版本预计也可运行。

SQLite 不需要单独下载安装：Python 自带 `sqlite3` 模块。学习数据默认保存在：

```text
%APPDATA%\FocusFlow\focusflow.db
```

该数据库文件包含个人学习记录，已被 Git 忽略，不会上传到 GitHub。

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

## 项目文件说明

```text
app/                 FocusFlow 的界面、业务逻辑和 SQLite 数据层
tests/               自动化测试
main.py              应用启动入口
requirements.txt     可复现的 Python 依赖清单
.gitignore           Git 忽略规则
```

不要提交 `.venv/`、`__pycache__/`、`.pytest_cache/` 或个人学习数据库文件；其他人在克隆后可根据本 README 和 `requirements.txt` 重建运行环境。

## 当前边界

本版本暂不包含番茄钟工作/休息循环、统计图表、系统托盘、CSV 导出、云同步或 `.exe` 安装包。后续可以在不改变本地数据原则的基础上逐步增加这些能力。

## 更新日志

后续每次功能、依赖、运行方式或重要修复发生变化时，都会同步更新本节。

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
