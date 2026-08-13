# FocusFlow Windows 发行指南

## 本地构建

在 Windows x64 的项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

脚本会先运行全部测试，再生成 `release/` 中的便携版 ZIP、SHA-256 校验文件；若已安装 Inno Setup 6，也会生成安装程序 EXE。

便携版在解压后运行 `FocusFlow.exe`。保留同目录的 `FocusFlow.portable` 与 `data` 文件夹，学习数据会存入该 `data` 目录。

安装版使用当前用户目录安装，数据仍保留在 `%APPDATA%\FocusFlow\focusflow.db`。卸载应用不会删除这份个人数据。

## GitHub Draft Release

1. 在测试、人工启动和 SHA-256 核对完成后，为版本提交创建 `v1.2.0` 标签。
2. 在 GitHub 仓库创建 Draft Release，标题使用 `FocusFlow v1.2.0`。
3. 上传 `FocusFlow-v1.2.0-windows-x64-portable.zip`、`FocusFlow-Setup-v1.2.0-windows-x64.exe`（若已生成）和 `SHA256SUMS.txt`。
4. 说明便携版无需安装，安装版提供快捷方式和卸载入口；提醒用户首次运行未签名应用时 Windows 可能显示信誉提示。
5. 再次下载一个发行物、比对校验和、启动确认后，才手动发布 Draft Release。
