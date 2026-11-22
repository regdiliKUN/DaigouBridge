# -*- coding: utf-8 -*-
"""从标志母图生成 Windows 图标和预览（构建期使用）。"""
from pathlib import Path

from PIL import Image


assets = Path(__file__).resolve().parent / "assets"
sizes = [(size, size) for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)]

with Image.open(assets / "icon_master.png") as master:
    icon = master.convert("RGBA")
    icon.save(assets / "icon.ico", sizes=sizes, bitmap_format="bmp")
    icon.resize((256, 256), Image.Resampling.LANCZOS).save(assets / "icon_preview.png")
