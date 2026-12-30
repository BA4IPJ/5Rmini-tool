# 5Rmini-tool — UV-5R Mini 刷机 / 写频 / 开机图片工具

适配机型：宝锋 **UV-5R Mini（NRF V0.27 / 硬件 V1.7）**。
> ⚠️ 请勿与 NRFB（V0.04 / V0.05）、0.26 固件或 hw1.0 硬件互刷，选错底包有变砖风险。

本仓库提供该机型的中文固件、外置中文字库与配套的桌面工具（刷机、写频、开机图片）。
工具为 Python + Tkinter 编写，已打包为 **macOS (Apple Silicon / arm64)** 与 **Windows (amd64)** 两个版本，免装 Python。

- 版本：**v1.0**
- 感谢 BA4KKG 提供固件汉化修改思路。

## 来源与致谢

- 刷机协议、原厂底包分析与升级模式流程基于上游开源项目 **Open-UV5R-Mini**：<https://megathelegend.github.io/Open-UV5R-Mini/flash.html>
- 中文汉化方案参考 **BA4KKG/Open-UV5R-Mini** 仓库：<https://github.com/BA4KKG/Open-UV5R-Mini>

---

## 下载

前往 [Releases](../../releases) 页面，按系统下载对应压缩包：

| 平台 | 压缩包 | 内容 |
| --- | --- | --- |
| macOS (Apple Silicon, arm64, macOS 12+) | `5Rmini-tool-macos-arm64.zip` | `5Rmini-tool.app` + 内置底包/字库 + 汉化固件 |
| Windows (amd64, Windows 10/11) | `5Rmini-tool-windows-amd64.zip` | `5Rmini-tool.exe` + 内置底包/字库 + 汉化固件 |

原厂底包与中文字库已随工具内置，刷机时无需再选；压缩包内 `firmware/` 另附汉化固件与字库备查，解压后保持目录结构不要拆散。

## 包内文件

| 文件 | 说明 |
| --- | --- |
| `5Rmini-tool.app` / `5Rmini-tool.exe` | 打包好的桌面工具（自包含运行环境，免装 Python） |
| `firmware/open-uv5r-mini-zh.ufw` | 中文固件（1.0.29），MD5 `b94fc753a66d2f8f5cc0de0061b7fd09` |
| `firmware/font.bin` | 外置中文字库（7490 字），MD5 `9a8638366b99ae13c7382c6bcbe9ad3d` |
| `firmware/stock-nrf-v0.27-hw1.7.ufw` | 原厂底包（刷机校验用），MD5 `8d6fc07afb18f3492d9454ac47a03e9c` |
| `firmware/stock-flashable-reference.ufw` | 解包封回的完整可刷写参考底包，MD5 `54b0f8bc29a805686faed5e9a9d65d80` |

## 快速开始

### macOS

1. 解压 `5Rmini-tool-macos-arm64.zip`。
2. 把 `5Rmini-tool.app` 拖到任意位置（「应用程序」文件夹亦可）。
3. 该应用为 **ad-hoc 未公证签名**：首次打开若提示“无法验证开发者 / 无法打开”，**右键点应用 → 打开**，弹窗里再点“打开”；或到 系统设置 → 隐私与安全性 → 仍要打开。
4. 架构为 arm64（Apple Silicon）；Intel Mac 需另行打包。

### Windows

1. 解压 `5Rmini-tool-windows-amd64.zip`。
2. 双击 `5Rmini-tool.exe` 运行。若 SmartScreen 拦截，点「更多信息 → 仍要运行」。
3. onefile 版运行时解压到临时目录；原厂底包与中文字库已内置，刷机时只需通过「浏览…」选择汉化固件 `.ufw`。

---

## 刷机步骤

1. 电台充满电，接好编程线（CH340；macOS 串口形如 `/dev/cu.usbserial-xxxx`，Windows 为 `COMx`）。
2. 进入升级模式：**关机 → 按住 PTT-A 和 `=` 键 → 开机**，屏幕出现 `UPDATE...` 后松开。
3. 在工具「刷机」页选择：汉化固件 `open-uv5r-mini-zh.ufw` 与串口；原厂底包、中文字库已内置，无需选择。
4. 先做镜像校验，全部 `ok` 后再写入；过程中不要断电、拔线。
5. 中文字库已内置，点「写入中文字库」即可一键上传；仅在首次刷入中文固件后需要写入，此前已上传过字库的电台无需重传。

### 机型兼容性门禁

刷机 / 编程协议均无版本查询命令，电脑读不到机器的硬件版本、固件版本与 NRF 种类（与上游官方网页一致，需照机器 **MENU → Radio Info** 手动核对）。
刷机页设有机型核对区：手动选择硬件版本、原厂固件版本、机型；三项红绿显示，仅 **硬件 V1.7 + NRF V0.27** 全绿才启用「开始刷机」「写入中文字库」，其余组合标红禁用。写频功能不受此门禁限制。

## 写频步骤

1. 电台回到主屏幕，接好线，在工具「写频」页选择串口 → 读取电台。
2. 在本地表格中编辑：名称 / 频率 / 亚音 / 功率 / 带宽（宽带 25kHz / 窄带 12.5kHz）/ 扫描 / PTT-ID / 组呼信号码（0–255）/ 静噪（0–9）/ 步进 / 调制（Auto/FM/AM/USB）。「新增信道」加到下一个空槽；「上移 / 下移」调整顺序；「按频率排序」按 RX 频率升序重排；「清空选中」标记删除。这些改动只保存在本地，不直接写电台。
3. 确认无误后点「写入电台」，工具只把有改动的槽位写回电台，并在第二会话回读校验；未改动的槽位不重写。
4. 信道名按 UTF-8 存储，槽位 12 字节，**最多 4 个汉字**。

## 开机图片

「开机图片」标签页：选择串口、打开图片（PNG/JPG/BMP/GIF 等），界面按 128×128 预览；图片自动缩放裁剪并量化为固件所用的 **128×128 RGB565 小端裸位图**（存于外部 flash `0x0C0000`，32KB），尺寸 / 位深不符自动转换。

- **导入电台**：分块写入并重新连接，回读逐字节校验，带进度条与百分比；重启电台后显示开机图。
- **读取电台**：经 `Q` 命令读回机器内当前开机图并预览；若该区全 FF（未保存开机图），界面提示空白，读回的图可直接再导入。
- **保存图片**：可存为 128×128 PNG（下次「打开图片」即可再导入）或 RGB565 裸位图 `.bin`（flash 原样镜像备份）。

---

## 从源码运行（可选）

需 Python 3 与串口库：

```bash
pip3 install pyserial pillow
```

启动：

```bash
cd tool
python3 uv5r_tool.py
```

### 仓库结构

```
├── tool/
│   ├── uv5r_tool.py        # 工具主程序（Tkinter GUI：刷机 + 写频 + 开机图片）
│   ├── codeplug.py         # 写频协议编解码（UTF-8 信道名）
│   ├── uv5r_tool.spec      # macOS 打包配置（onedir + BUNDLE, arm64）
│   ├── uv5r_tool_win.spec  # Windows 打包配置（onefile）
│   ├── vendor/             # 上游刷机协议模块（uv5r_flasher 及依赖）
│   └── assets/             # 应用图标、徽章 LOGO
└── firmware/               # 原厂底包、中文固件、中文字库
```

## 版本历史

- **v1.0** 原厂底包 `stock-nrf-v0.27-hw1.7.ufw` 与中文字库 `font.bin` 随工具内置，刷机页移除底包 / 字库选择行，只需选择汉化固件与串口；字库一键写入，无需单独选文件。新增「关于」标签页，标注项目 GitHub 地址与署名 BA4IPJ。
- **v0.9.18** 刷机页新增「刷机速率」下拉：默认 19200（稳妥），可选 38400（提速，需好串口线，失败回退 19200）与 9600（最稳）；高速档自动按短帧分片，默认行为与防砖校验不变。
- **v0.9.17** 打包应用名由 `UV5R-Tool` 改为 `5Rmini-tool`（.app 包名、可执行文件名与显示名同步）；窗口标题文字不变；同时提供 macOS-arm64 与 Windows-amd64 打包产物。

## 免责声明

本工具与中文固件均为业余无线电爱好者自制，仅供学习与个人使用。刷机有风险，操作前请务必备份电台全片 flash；因选错底包、断电或操作不当导致的设备损坏，由操作者自行承担。请遵守当地无线电管理法规，合法合规发射。
