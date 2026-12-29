#!/bin/bash
# UV-5R Mini 刷机 / 写频工具 —— macOS 启动脚本
# 双击本文件即可启动；依赖 Python 3 + pyserial（tkinter 随官方 Python 安装包自带）。
cd "$(dirname "$0")"
exec python3 uv5r_tool.py
