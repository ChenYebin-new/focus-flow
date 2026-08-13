# FocusFlow Windows 发行指南

本指南不绑定特定版本。唯一版本来源是 [`app/version.py`](../app/version.py) 中的 `__version__`；构建产物、Git 标签、GitHub Release 标题和资产名称都必须使用该版本号。

## 本地构建

在 Windows x64 的项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

构建脚本会先运行全部测试，再从 `app.version.__version__` 读取版本，并在 `release/` 生成：

- `FocusFlow-v<版本号>-windows-x64-portable.zip`
- `FocusFlow-Setup-v<版本号>-windows-x64.exe`（已安装 Inno Setup 6 时生成）
- `SHA256SUMS.txt`

便携版解压后运行 `FocusFlow.exe`。须保留同目录的 `FocusFlow.portable` 与 `data` 文件夹，学习数据会保存到 `data\focusflow.db`。

安装版按当前 Windows 用户范围安装；数据仍保存于 `%APPDATA%\FocusFlow\focusflow.db`。卸载应用不会删除个人数据。

## 构建后验证

1. 核对 `SHA256SUMS.txt` 与 ZIP、安装 EXE 的 SHA-256 值一致。
2. 在新解压的便携版中启动 `FocusFlow.exe`，确认图标、中文界面与 `data\focusflow.db` 正常创建。
3. 在隔离目录中静默安装并卸载安装程序，确认开始菜单/快捷方式配置和卸载程序正常。
4. 确认 `release/`、`dist/`、`build/`、SQLite 数据库与虚拟环境仍被 Git 忽略。

## Git 标签与 GitHub Draft Release

先取得当前版本号，并确保 `main` 已推送且测试、构建和人工验收都已完成：

```powershell
$version = .\.venv\Scripts\python.exe -c "from app.version import __version__; print(__version__)"
git tag -a "v$version" -m "FocusFlow v$version"
git push origin "v$version"
```

随后在 GitHub 仓库创建 **Draft Release**：

1. 标签选择 `v<版本号>`，标题使用 `FocusFlow v<版本号>`；
2. 上传 `FocusFlow-v<版本号>-windows-x64-portable.zip`、`FocusFlow-Setup-v<版本号>-windows-x64.exe`（如已生成）和 `SHA256SUMS.txt`；
3. 说明便携版无需安装、安装版提供快捷方式与卸载入口，并提醒首次运行未签名应用时 Windows 可能显示信誉提示；
4. 保持 Draft 状态，重新下载至少一个资产、比对校验和并启动确认后，再由维护者决定是否公开发布。

不要将 ZIP、EXE、`release/`、`dist/`、`build/`、个人数据库或虚拟环境提交到源码仓库。
