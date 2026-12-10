[简体中文](README.md) | [English](README.en.md) | **日本語**

# 代溝橋（ジェネレーションギャップの橋）· 年長者向け版

代溝橋は、若者の新しい言葉を身近な生活の例で説明し、読み方や返事の例も示します。オフラインの辞書を同梱しており、現在 120 語・8 カテゴリです。オンラインでの検索は画面のスイッチで切り替えます。

> **注意：** このアプリは **中国語のネットスラングを中国語話者の年長の家族に説明する** ためのもので、画面と辞書は中国語です。

![代溝橋のロゴ](assets/icon_preview.png)

温かみのあるテラコッタレッドの背景に、アーチ橋をはさんで向かい合う二つの世代。家族が互いを理解する手助けをする、というソフトの目的を表しています。

## 実行とビルド

Tkinter 付きの Windows 版 Python 環境でソースを実行します。

```powershell
python src/app.py
```

ビルド環境に PyInstaller を入れ、プロジェクトの spec でパッケージ化します。出力は `dist/Bridge/` で、中の `_internal` は残してください。

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconfirm Bridge.spec
Start-Process -Wait -FilePath .\dist\Bridge\Bridge.exe -ArgumentList '--selftest'
Get-Content -LiteralPath '.\dist\Bridge\我的资料\自检结果.txt'
```

ロゴの元画像は `assets/icon_master.png` です。`assets/icon.ico` は Windows の EXE とプログラムのウィンドウの両方に使われます。元画像を変えたら、Pillow でアイコンとプレビューを書き出し直せます。

```powershell
python -m pip install Pillow
python make_icon.py
```
