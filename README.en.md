[简体中文](README.md) | **English** | [日本語](README.ja.md)

# Daigou Bridge (Generation-Gap Bridge) · Edition for Elders

Daigou Bridge explains young people's new slang with familiar everyday examples, and also gives pronunciations and example replies. It comes with an offline dictionary, currently 120 entries in 8 categories. Online lookup is controlled by a switch in the interface.

> **Note:** this app explains **Chinese internet slang to Chinese-speaking older relatives**, so its interface and dictionary are in Chinese.

![Daigou Bridge logo](assets/icon_preview.png)

On a warm terracotta-red background, two generations face each other across an arched bridge, echoing the app's purpose of helping family members understand one another.

## Running and building

Run the source in a Windows Python environment with Tkinter.

```powershell
python src/app.py
```

Install PyInstaller in the build environment, then package with the project's spec. Output goes to `dist/Bridge/`; keep the `_internal` folder inside it.

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconfirm Bridge.spec
Start-Process -Wait -FilePath .\dist\Bridge\Bridge.exe -ArgumentList '--selftest'
Get-Content -LiteralPath '.\dist\Bridge\我的资料\自检结果.txt'
```

The master logo image is `assets/icon_master.png`. `assets/icon.ico` is used for both the Windows EXE and the program window. After changing the master image, re-export the icon and preview with Pillow.

```powershell
python -m pip install Pillow
python make_icon.py
```
