**简体中文** | [English](README.en.md) | [日本語](README.ja.md)

# 代沟桥 · 长辈版

代沟桥用熟悉的生活例子解释年轻人的新词，也提供读法和接话示例。随附离线词库，当前包含 120 个词条、8 个类别。联网查询由界面开关控制。

![代沟桥标志](assets/icon_preview.png)

暖陶红底色上的两代人隔着拱桥相视，呼应软件帮助家人理解彼此的用途。

## 运行与构建

在带 Tkinter 的 Windows Python 环境中运行源码。

```powershell
python src/app.py
```

在构建环境中安装 PyInstaller，然后用项目的 spec 打包。输出位于 `dist/Bridge/`，请保留其中的 `_internal`。

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconfirm Bridge.spec
Start-Process -Wait -FilePath .\dist\Bridge\Bridge.exe -ArgumentList '--selftest'
Get-Content -LiteralPath '.\dist\Bridge\我的资料\自检结果.txt'
```

标志母图位于 `assets/icon_master.png`。`assets/icon.ico` 同时用于 Windows EXE 和程序窗口。修改母图后，可以用 Pillow 重新导出图标与预览。

```powershell
python -m pip install Pillow
python make_icon.py
```
