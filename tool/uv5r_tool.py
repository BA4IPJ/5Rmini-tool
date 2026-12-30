# -*- coding: utf-8 -*-
"""UV-5R Mini 刷机 + 写频工具 (NRF V0.27 / hw1.7).

刷机页复用上游 Open-UV5R-Mini 的 flasher 协议 (tools/uv5r_flasher.py);
写频页复刻 CHIRP 编程协议 (codeplug.py), 读写信道表。

运行: python uv5r_tool.py
依赖: pyserial, tkinter (标准库)
"""
import os
import sys
import threading
import time
import traceback
import webbrowser

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import codeplug as cp

# upstream flasher toolchain (firmware image checks + update-mode protocol),
# vendored alongside this tool so it can be packaged into a single exe.
def _find_tools():
    meipass = getattr(sys, '_MEIPASS', None)
    cands = [
        os.path.join(HERE, 'vendor'),
        os.path.join(meipass, 'vendor') if meipass else None,
        meipass,
        os.environ.get('UV5R_TOOLS'),
    ]
    for c in cands:
        if c and os.path.isdir(c) and os.path.exists(os.path.join(c, 'uv5r_flasher.py')):
            return c
    return cands[0]

TOOLS = _find_tools()
sys.path.insert(0, TOOLS)
# Bundled base image / Chinese font: shipped next to the tool (dev layout) or
# inside the PyInstaller bundle (_MEIPASS). Both are fixed, built-in resources.
def _bundled_data(name):
    meipass = getattr(sys, '_MEIPASS', None)
    cands = [
        os.path.join(HERE, '..', 'firmware', name),
        os.path.join(meipass, 'firmware', name) if meipass else None,
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return cands[0]

STOCK_DEFAULT = os.environ.get('UV5R_STOCK', _bundled_data('stock-nrf-v0.27-hw1.7.ufw'))
FONT_DEFAULT = _bundled_data('font.bin')


def _resource_path(name):
    """Locate a bundled asset (dev layout or PyInstaller _MEIPASS)."""
    meipass = getattr(sys, '_MEIPASS', None)
    for c in (os.path.join(HERE, 'assets', name),
              os.path.join(meipass, 'assets', name) if meipass else None,
              os.path.join(HERE, name)):
        if c and os.path.exists(c):
            return c
    return None

try:
    import uv5r_flasher as flasher
except Exception as e:  # noqa: BLE001
    flasher = None
    FLASHER_IMPORT_ERROR = str(e)
else:
    FLASHER_IMPORT_ERROR = ''

HAM_TEXT = '5.0W'
LOW_TEXT = '1.0W'
WIDE_TEXT = '宽带 25kHz'
NARROW_TEXT = '窄带 12.5kHz'

APP_VERSION = '1.0'


def _scan_images(exts):
    """扫描开发目录/打包资源目录及其子目录下指定扩展名的文件。"""
    meipass = getattr(sys, '_MEIPASS', None)
    roots = []
    for r in (os.path.join(HERE, '..'), meipass, HERE):
        if r and os.path.isdir(r) and r not in roots:
            roots.append(r)
    skip = {'build', 'dist', '__MACOSX', '.git'}
    out = []
    for r in roots:
        for dp, dirs, fns in os.walk(r):
            # 不进入 .app 包内部、中间构建目录，避免把包内副本重复列出
            dirs[:] = [d for d in dirs if not d.endswith('.app') and d not in skip]
            for fn in fns:
                if fn.lower().endswith(tuple(exts)):
                    out.append(os.path.join(dp, fn))
    return sorted(set(out))


def _enable_dpi_awareness():
    """Windows 下启用 Per-Monitor DPI 感知（必须在创建任何窗口前调用）。

    返回系统 DPI（macOS / 失败时返回 96）。macOS 由系统自动处理 Retina 缩放。
    """
    if sys.platform != 'win32':
        return 96
    try:
        import ctypes
        try:
            # PER_MONITOR_AWARE_V2 = -4，Win10 1703+ 优先
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_DPI_AWARE
            except Exception:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)  # SYSTEM_DPI_AWARE
        return ctypes.windll.user32.GetDpiForSystem()
    except Exception:  # noqa: BLE001
        return 96


def list_ports():
    try:
        from serial.tools import list_ports
        return ['%s  %s' % (p.device, p.description) for p in list_ports.comports()]
    except Exception:  # noqa: BLE001
        return []


def port_of(choice):
    return choice.split()[0] if choice else ''


class App(tk.Tk):
    def __init__(self):
        dpi = _enable_dpi_awareness()  # 须在创建 Tk 窗口前设置 DPI 感知
        super().__init__()
        self.scaling = max(1.0, dpi / 72.0)
        try:
            self.tk.call('tk', 'scaling', self.scaling)
        except Exception:  # noqa: BLE001
            pass
        # 高 DPI（Windows）下 Treeview 行高随缩放放大，避免文字叠行被裁
        if sys.platform == 'win32':
            ttk.Style(self).configure('Treeview', rowheight=max(20, int(20 * self.scaling)))
        self.title('UV-5R Mini 刷机 / 写频工具  v%s  by BA4IPJ' % APP_VERSION)
        self.minsize(900, 620)
        self.busy = threading.Event()

        if sys.platform == 'win32':
            ico = _resource_path('uv5r.ico')
            if ico:
                try:
                    self.iconbitmap(default=ico)
                except Exception:  # noqa: BLE001
                    pass

        nb = ttk.Notebook(self)
        nb.pack(fill='both', expand=True, padx=10, pady=10)
        self.flash_page = FlashPage(nb, self)
        self.cps_page = CpsPage(nb, self)
        self.pic_page = PicPage(nb, self)
        self.about_page = AboutPage(nb, self)
        nb.add(self.flash_page, text='刷机')
        nb.add(self.cps_page, text='写频')
        nb.add(self.pic_page, text='开机图片')
        nb.add(self.about_page, text='关于')

    def log(self, page, msg):
        page.log(msg)


# --------------------------------------------------------------------------- #
# 刷机页
# --------------------------------------------------------------------------- #
class FlashPage(ttk.Frame):
    def __init__(self, nb, app):
        super().__init__(nb, padding=8)
        self.app = app
        self.cancel = threading.Event()

        # 原厂底包与中文字库已内置，只需选择外置汉化固件 .ufw
        ufw_files = _scan_images(('.ufw',))
        fw_candidates = [f for f in ufw_files if 'stock' not in os.path.basename(f).lower()]

        self.v_fw = tk.StringVar(value=fw_candidates[0] if fw_candidates else '')
        self.v_fw_files = ufw_files
        self.v_port = tk.StringVar()
        self.v_baud = tk.StringVar(value='19200')
        self.v_pct = tk.StringVar(value='0%')
        self.v_status = tk.StringVar(value='核对机型后选择汉化固件；原厂底包、中文字库已内置。刷机会先做镜像校验，全部 ok 才写入。')

        # 机型核对：协议不提供版本查询命令，无法自动读出机器信息，需照机器
        # MENU → Radio Info 手动选择。仅 硬件 V1.7 + NRF V0.27 才放行刷机/字库。
        self.v_hw = tk.StringVar()       # '17' = 硬件 V1.7；'other' = V1.0 / 其他
        self.v_fwv = tk.StringVar()      # '27' = V0.27；'04' / '05' / '26'
        self.v_kind = tk.StringVar()     # 'nrf' / 'nrfb'
        self._hw_rows = []

        # 上部：左块机型核对 + 固件/串口（纵向），右块说明+LOGO，右块与左块上下齐平
        win32 = sys.platform == 'win32'
        outer = ttk.Frame(self)
        outer.pack(fill='x', pady=(0, 4))
        if win32:
            outer.columnconfigure(0, weight=1)
            outer.columnconfigure(1, weight=2)
        else:
            outer.columnconfigure(0, weight=3)
            outer.columnconfigure(1, weight=1)

        self.left = ttk.Frame(outer)
        self.left.grid(row=0, column=0, sticky='nsew')

        # 机型核对
        verify = ttk.Frame(self.left)
        verify.pack(fill='x')
        row1 = ttk.Frame(verify)
        row1.pack(fill='x')
        ttk.Label(row1, text='机型核对（照机器 MENU → Radio Info）：').pack(side='left')
        ttk.Label(row1, text='硬件').pack(side='left', padx=(8, 2))
        self.hw_box = ttk.Combobox(row1, textvariable=self.v_hw, state='readonly', width=13,
                                   values=['硬件 V1.7', '硬件 V1.0 / 其他'])
        self.hw_box.pack(side='left')
        ttk.Label(row1, text='固件').pack(side='left', padx=(8, 2))
        self.fwv_box = ttk.Combobox(row1, textvariable=self.v_fwv, state='readonly', width=14,
                                    values=['原厂固件 V0.27', 'V0.04', 'V0.05', 'V0.26'])
        self.fwv_box.pack(side='left')
        row2 = ttk.Frame(verify)
        row2.pack(fill='x', pady=(2, 0))
        ttk.Label(row2, text='机型').pack(side='left', padx=(8, 2))
        self.kind_box = ttk.Combobox(row2, textvariable=self.v_kind, state='readonly', width=8,
                                     values=['NRF', 'NRFB'])
        self.kind_box.pack(side='left')
        ttk.Label(row2, text='刷机速率').pack(side='left', padx=(8, 2))
        self.baud_box = ttk.Combobox(row2, textvariable=self.v_baud, state='readonly', width=8,
                                     values=['19200', '38400', '9600'])
        self.baud_box.pack(side='left')
        ttk.Label(row2, text='38400 需好串口线，失败回退 19200',
                  foreground='#888').pack(side='left', padx=6)
        for _b in (self.hw_box, self.fwv_box, self.kind_box):
            _b.bind('<<ComboboxSelected>>', lambda _e: self._refresh_gate())

        # 固件 / 串口（位于机型核对下方）
        frm = ttk.Frame(self.left)
        frm.pack(fill='x', pady=(4, 0))
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text='汉化固件 .ufw').grid(row=0, column=0, sticky='w', pady=2)
        self.fw_box = ttk.Entry(frm, textvariable=self.v_fw)
        self.fw_box.grid(row=0, column=1, sticky='ew', padx=6)
        ttk.Button(frm, text='浏览…', width=8, command=lambda: self.pick(self.v_fw)).grid(row=0, column=2)

        ttk.Label(frm, text='串口').grid(row=1, column=0, sticky='w', pady=2)
        self.port_box = ttk.Combobox(frm, textvariable=self.v_port, state='readonly')
        self.port_box.grid(row=1, column=1, sticky='ew', padx=6)
        ttk.Button(frm, text='刷新', width=8, command=self.refresh_ports).grid(row=1, column=2)
        self.refresh_ports()

        right = ttk.Frame(outer)
        right.grid(row=0, column=1, sticky='nsew', padx=(20, 0))
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.notice = ttk.Label(
            right,
            text='本工具只适用于硬件版本 1.7 和 NRF 版本 0.27 的机器。\n'
                 '感谢大佬 BA4KKG 提供固件汉化修改思路。',
            font=('TkDefaultFont', 13), justify='left',
            wraplength=380 if win32 else 180, foreground='#555')
        self.notice.grid(row=0, column=0, sticky='nw')
        self.logo_img = None
        self._logo_src = None
        self.logo_label = ttk.Label(right, anchor='center')
        self.logo_label.grid(row=0, column=1, sticky='nsew', padx=(16, 0))
        lp = _resource_path('crac_logo.png')
        if lp:
            try:
                self._logo_src = Image.open(lp).convert('RGBA')
            except Exception:  # noqa: BLE001
                self._logo_src = None
        self.after_idle(self._fit_logo)
        self.after(150, self._fit_logo)
        self.after(300, self._fit_logo)

        body = ttk.Frame(self)
        body.pack(fill='x', pady=(0, 4))

        self.checks = ttk.Treeview(body, columns=('ok', 'detail'), height=6)
        self.checks.heading('#0', text='校验项')
        self.checks.heading('ok', text='')
        self.checks.heading('detail', text='说明')
        self.checks.column('#0', width=130, stretch=False)
        self.checks.column('ok', width=50, stretch=False, anchor='center')
        self.checks.column('detail', stretch=True, anchor='w')
        self.checks.tag_configure('good', foreground='#1a7f37')
        self.checks.tag_configure('bad', foreground='#c0392b')
        self.checks.tag_configure('na', foreground='#777777')
        self.checks.pack(fill='x', pady=4)

        pbar_frame = ttk.Frame(body)
        pbar_frame.pack(fill='x', pady=3)
        self.bar = ttk.Progressbar(pbar_frame, maximum=1000)
        self.bar.pack(side='left', fill='x', expand=True)
        ttk.Label(pbar_frame, textvariable=self.v_pct, width=7, anchor='e').pack(side='left', padx=(8, 0))

        btns = ttk.Frame(body)
        btns.pack(anchor='w', pady=2)
        self.btn_start = ttk.Button(btns, text='开始刷机', command=self.on_flash)
        self.btn_start.pack(side='left')
        self.btn_font = ttk.Button(btns, text='写入中文字库', command=self.on_font)
        self.btn_font.pack(side='left', padx=6)
        self.btn_cancel = ttk.Button(btns, text='取消', command=self.cancel.set, state='disabled')
        self.btn_cancel.pack(side='left', padx=6)
        self._refresh_gate()

        ttk.Label(body, textvariable=self.v_status, wraplength=800).pack(fill='x')

        self.logw = tk.Text(self, height=10, wrap='word', state='disabled')
        self.logw.pack(fill='both', expand=True, pady=(4, 0))

    def _fit_logo(self):
        """LOGO 高度对齐左侧机型核对/固件串口块，正方形等比缩放，顶底与左块齐平。"""
        if self._logo_src is None:
            return
        if sys.platform == 'win32':
            # Windows 高 DPI：按左块可用高度固定像素缩放，避免兜底值随缩放放大挤压说明列
            ref = self.left.winfo_height()
            if ref <= 2:
                ref = 120
            h = max(48, min(ref - 4, 150))
        else:
            h = self.logo_label.winfo_height()
            if h <= 2:
                h = int(96 * self.app.scaling)
            h = max(48, min(h - 4, int(220 * self.app.scaling)))
        self.logo_img = ImageTk.PhotoImage(self._logo_src.resize((h, h), Image.LANCZOS))
        self.logo_label.configure(image=self.logo_img)

    def pick(self, var):
        f = filedialog.askopenfilename(filetypes=[('UFW', '*.ufw'), ('All', '*.*')])
        if f:
            var.set(f)

    def refresh_ports(self):
        ports = list_ports()
        self.port_box['values'] = ports
        if not self.v_port.get() and ports:
            self.v_port.set(ports[0])

    def log(self, msg):
        self.logw.configure(state='normal')
        self.logw.insert('end', str(msg) + '\n')
        self.logw.see('end')
        self.logw.configure(state='disabled')

    def _gate_ok(self):
        return (self.v_hw.get() == '硬件 V1.7'
                and self.v_fwv.get() == '原厂固件 V0.27'
                and self.v_kind.get() == 'NRF')

    def _refresh_gate(self):
        for iid in self._hw_rows:
            self.checks.delete(iid)
        self._hw_rows = []
        rows = [
            ('硬件版本', self.v_hw.get(), '硬件 V1.7'),
            ('原厂固件', self.v_fwv.get(), '原厂固件 V0.27'),
            ('机型 / NRF', self.v_kind.get(), 'NRF'),
        ]
        for label, val, expect in rows:
            if not val:
                status, tag, detail = '??', 'na', '未核对：请在机器 MENU → Radio Info 查看后选择'
            elif val == expect:
                status, tag, detail = 'ok', 'good', '符合：' + val
            else:
                status, tag, detail = 'BAD', 'bad', '不符合：%s（本工具仅支持 硬件 V1.7 / NRF V0.27）' % val
            iid = self.checks.insert('', 'end', text=label, values=(status, detail), tags=(tag,))
            self._hw_rows.append(iid)
        self._refresh_buttons()

    def _refresh_buttons(self):
        busy = self.app.busy.is_set()
        gate = self._gate_ok()
        self.btn_start.configure(state='disabled' if busy or not gate else 'normal')
        self.btn_font.configure(state='disabled' if busy or not gate else 'normal')
        self.btn_cancel.configure(state='normal' if busy else 'disabled')

    def _set_busy(self, busy):
        self.app.busy.set() if busy else self.app.busy.clear()
        self._refresh_buttons()

    def _on_progress(self, p):
        p = 0 if p < 0 else 1 if p > 1 else p
        self.bar.configure(value=int(p * 1000))
        self.v_pct.set('%d%%' % int(p * 100))

    def _flash_finish(self, success, msg):
        self.v_status.set('刷机成功。' if success else '刷机失败：%s' % msg)
        if success:
            messagebox.showinfo('刷机成功', '固件已成功写入电台，可以重新开机使用。')
        else:
            messagebox.showerror('刷机失败', str(msg))

    def _font_progress(self, stage, p):
        p = 0 if p < 0 else 1 if p > 1 else p
        v = p * 500 if stage == 0 else 500 + p * 500
        self.bar.configure(value=int(v))
        self.v_pct.set('%d%%' % int(v / 10))

    def _font_finish(self, success, msg, n=0):
        if success:
            self.v_status.set('中文字库写入完成，共 %d 字。' % n)
            messagebox.showinfo('字库写入成功', '中文字库已写入电台并通过回读校验。')
        else:
            self.v_status.set('字库写入失败：%s' % msg)
            messagebox.showerror('字库写入失败', str(msg))

    def on_flash(self):
        if flasher is None:
            messagebox.showerror('刷机工具', '上游 flasher 模块未加载：%s' % FLASHER_IMPORT_ERROR)
            return
        if self.app.busy.is_set():
            return
        if not self._gate_ok():
            messagebox.showerror('机型不符', '本工具仅支持硬件 V1.7、NRF V0.27 的机器；请先在上方核对机型，不符不可刷写。')
            return
        stock, fw, port = STOCK_DEFAULT, self.v_fw.get(), port_of(self.v_port.get())
        if not os.path.exists(stock):
            messagebox.showerror('刷机', '内置原厂底包缺失：%s' % stock)
            return
        if not fw:
            messagebox.showerror('刷机', '请选择汉化固件 .ufw')
            return
        if not port:
            messagebox.showerror('刷机', '请选择串口')
            return
        if not messagebox.askyesno(
                '刷写确认',
                '将固件刷入 %s 上的电台？\n\n'
                '先充满电。电台进升级模式：关机 → 按住 PTT-A 和 = → 开机，出现 UPDATE... 后松开。\n'
                '刷写过程中不要断电、拔线。' % port, icon='warning'):
            return

        for iid in self.checks.get_children():
            if self.checks.item(iid, 'tags') == ('img',):
                self.checks.delete(iid)
        self.bar['value'] = 0
        self.v_pct.set('0%')
        self.cancel.clear()
        self._set_busy(True)

        def job():
            try:
                # 按所选速率覆写 flasher 全局；高速档按短帧分片，避免整段突发被旧串口线吞掉。
                try:
                    baud = int(self.v_baud.get())
                except ValueError:
                    baud = 19200
                flasher.LOADER_BAUD = baud
                flasher.CHUNK_GAP = 0.001 if baud >= 38400 else 0.0
                self.log('loader 阶段速率 %d（9600 最稳，38400 需好串口线）' % baud)
                img, name, checks = flasher.load_firmware(stock, fw, 'nrf')
                for c, ok, d in checks:
                    self.checks.insert('', 'end', text=c, values=('ok' if ok else 'BAD', d),
                                        tags=('good' if ok else 'bad',))
                if not all(ok for _, ok, _ in checks):
                    self.log('校验失败，未写入。')
                    self.after(0, lambda: self._flash_finish(False, '镜像校验未通过，未写入电台。请检查固件文件。'))
                    return
                self.v_status.set('校验通过：%s，开始写入…' % name)
                self.log('连接 %s …' % port)
                link = flasher.SerialLink(port)
                try:
                    ok, msg = flasher.flash_radio(
                        link, img, self.log,
                        self._on_progress, self.cancel)
                finally:
                    link.close()
                self.log(msg)
                self.after(0, lambda: self._flash_finish(ok, msg))
            except Exception as e:  # noqa: BLE001
                self.log('错误：%s' % e)
                traceback.print_exc()
                self.after(0, lambda: self._flash_finish(False, e))
            finally:
                self._set_busy(False)

        threading.Thread(target=job, daemon=True).start()

    def on_font(self):
        if self.app.busy.is_set():
            return
        if not self._gate_ok():
            messagebox.showerror('机型不符', '本工具仅支持硬件 V1.7、NRF V0.27 的机器；请先在上方核对机型，不符不可写入字库。')
            return
        fpath, port = FONT_DEFAULT, port_of(self.v_port.get())
        if not fpath or not os.path.exists(fpath):
            messagebox.showerror('字库', '内置中文字库缺失：%s' % fpath)
            return
        if not port:
            messagebox.showerror('字库', '请选择串口')
            return
        try:
            data = open(fpath, 'rb').read()
            cp.parse_font_header(data)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror('字库', str(e))
            return
        if not messagebox.askyesno(
                '写入中文字库',
                '把中文字库写入 %s 上的电台？\n\n电台回到主屏幕、插好编程线，不要让其他程序占用串口。' % port,
                icon='warning'):
            return
        self.bar['value'] = 0
        self.v_pct.set('0%')
        self.cancel.clear()
        self._set_busy(True)

        def job():
            n = 0
            try:
                self.log('连接 %s 写入字库 …' % port)
                with cp.CpsLink(port, logger=self.log) as link:
                    n = link.write_font_blocks(
                        data, progress=lambda p: self._font_progress(0, p))
                self.log('字库已写入并落盘，重新连接回读校验 …')
                with cp.CpsLink(port, logger=self.log) as link:
                    link.verify_font(
                        data, progress=lambda p: self._font_progress(1, p))
                self.log('字库写入完成，共 %d 字，已回读校验通过。' % n)
                self.after(0, lambda: self._font_finish(True, '', n))
            except Exception as e:  # noqa: BLE001
                self.log('错误：%s' % e)
                self.after(0, lambda: self._font_finish(False, e))
            finally:
                self._set_busy(False)

        threading.Thread(target=job, daemon=True).start()


# --------------------------------------------------------------------------- #
# 写频页
# --------------------------------------------------------------------------- #
class CpsPage(ttk.Frame):
    COLS = [('#', 60), ('名称', 130), ('接收 MHz', 100), ('发射 MHz', 100),
            ('接收亚音', 90), ('发射亚音', 90), ('功率', 70), ('带宽', 110),
            ('调制', 70), ('步进', 80), ('扫描', 60), ('PTT-ID', 90)]

    def __init__(self, nb, app):
        super().__init__(nb, padding=10)
        self.app = app
        self.records = [None] * cp.CHANNEL_COUNT  # 本地编辑态 list[bytes|None]
        self.orig = [None] * cp.CHANNEL_COUNT    # 读取时快照，保存时据此 diff
        self.link = None

        top = ttk.Frame(self)
        top.pack(fill='x')
        ttk.Label(top, text='串口').pack(side='left')
        self.v_port = tk.StringVar()
        self.port_box = ttk.Combobox(top, textvariable=self.v_port, state='readonly', width=28)
        self.port_box.pack(side='left', padx=6)
        ttk.Button(top, text='刷新', command=self.refresh_ports).pack(side='left')
        ttk.Button(top, text='读取电台', command=self.on_read).pack(side='left', padx=6)
        ttk.Button(top, text='写入电台', command=self.on_save).pack(side='left', padx=6)
        ttk.Button(top, text='断开连接', command=self.on_disconnect).pack(side='left', padx=6)
        self.v_pct = tk.StringVar(value='')
        self.bar = ttk.Progressbar(top, maximum=1000, length=180)
        self.bar.pack(side='right')
        ttk.Label(top, textvariable=self.v_pct, width=7, anchor='e').pack(side='right', padx=(6, 0))
        self.refresh_ports()

        # table
        cols = [c[0] for c in self.COLS]
        self.tree = ttk.Treeview(self, columns=cols, show='headings', height=16)
        for name, w in self.COLS:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=w, anchor='center')
        self.tree.pack(fill='both', expand=True, pady=6)
        self.tree.bind('<<TreeviewSelect>>', self.on_select)

        # editor
        ed = ttk.LabelFrame(self, text='信道编辑', padding=8)
        ed.pack(fill='x')
        self.v_name = tk.StringVar()
        self.v_rx = tk.StringVar()
        self.v_tx = tk.StringVar()
        self.v_rxt = tk.StringVar()
        self.v_txt = tk.StringVar()
        self.v_power = tk.StringVar(value=HAM_TEXT)
        self.v_bw = tk.StringVar(value=WIDE_TEXT)
        self.v_scan = tk.BooleanVar(value=True)
        self.v_ptt = tk.StringVar(value=cp.PTT_IDS[0])
        self.v_signal = tk.StringVar(value='0')
        self.v_squelch = tk.StringVar(value='2')
        self.v_step = tk.StringVar(value=cp.step_label(4))
        self.v_mod = tk.StringVar(value=cp.MODULATION[1])
        self.tone_opts = cp.tone_options()
        self.tone_labels = [lbl for _, lbl in self.tone_opts]
        self.tone_values = {lbl: val for val, lbl in self.tone_opts}
        self.step_labels = [cp.step_label(i) for i in range(len(cp.STEPS))]
        self.step_values = {lbl: i for i, lbl in enumerate(self.step_labels)}
        self.mod_labels = cp.MODULATION
        self.mod_values = {m: i for i, m in enumerate(cp.MODULATION)}
        self.squelch_labels = [str(i) for i in cp.SQUELCH_LEVELS]

        row = 0
        ttk.Label(ed, text='名称(汉字≤4)').grid(row=row, column=0, sticky='w')
        ttk.Entry(ed, textvariable=self.v_name, width=14).grid(row=row, column=1, padx=4)
        ttk.Label(ed, text='接收 MHz').grid(row=row, column=2, sticky='w')
        ttk.Entry(ed, textvariable=self.v_rx, width=12).grid(row=row, column=3, padx=4)
        ttk.Label(ed, text='发射 MHz').grid(row=row, column=4, sticky='w')
        ttk.Entry(ed, textvariable=self.v_tx, width=12).grid(row=row, column=5, padx=4)

        row = 1
        ttk.Label(ed, text='接收亚音').grid(row=row, column=0, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_rxt, values=self.tone_labels, state='readonly', width=10).grid(row=row, column=1, padx=4)
        ttk.Label(ed, text='发射亚音').grid(row=row, column=2, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_txt, values=self.tone_labels, state='readonly', width=10).grid(row=row, column=3, padx=4)
        ttk.Label(ed, text='功率').grid(row=row, column=4, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_power, values=[HAM_TEXT, LOW_TEXT], state='readonly', width=8).grid(row=row, column=5, padx=4)
        ttk.Label(ed, text='带宽').grid(row=row, column=6, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_bw, values=[WIDE_TEXT, NARROW_TEXT], state='readonly', width=8).grid(row=row, column=7, padx=4)
        ttk.Checkbutton(ed, text='扫描', variable=self.v_scan).grid(row=row, column=8, padx=4)
        ttk.Label(ed, text='PTT-ID').grid(row=row, column=9, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_ptt, values=cp.PTT_IDS, state='readonly', width=10).grid(row=row, column=10, padx=4)

        row = 2
        ttk.Label(ed, text='组呼信号码').grid(row=row, column=0, sticky='w')
        ttk.Entry(ed, textvariable=self.v_signal, width=6).grid(row=row, column=1, padx=4)
        ttk.Label(ed, text='静噪').grid(row=row, column=2, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_squelch, values=self.squelch_labels, state='readonly', width=6).grid(row=row, column=3, padx=4)
        ttk.Label(ed, text='步进').grid(row=row, column=4, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_step, values=self.step_labels, state='readonly', width=9).grid(row=row, column=5, padx=4)
        ttk.Label(ed, text='调制').grid(row=row, column=6, sticky='w')
        ttk.Combobox(ed, textvariable=self.v_mod, values=self.mod_labels, state='readonly', width=8).grid(row=row, column=7, padx=4)

        btns = ttk.Frame(ed)
        btns.grid(row=3, column=0, columnspan=11, sticky='w', pady=(6, 0))
        ttk.Button(btns, text='新增信道', command=self.on_add).pack(side='left')
        ttk.Button(btns, text='编辑保存', command=self.on_write).pack(side='left', padx=6)
        ttk.Button(btns, text='上移', command=lambda: self.on_move(-1)).pack(side='left', padx=6)
        ttk.Button(btns, text='下移', command=lambda: self.on_move(1)).pack(side='left', padx=6)
        ttk.Button(btns, text='按频率排序', command=self.on_sort_freq).pack(side='left', padx=6)
        ttk.Button(btns, text='清空选中', command=self.on_delete).pack(side='left', padx=6)

        self.v_status = tk.StringVar(value='读取电台后在本地编辑；新增/排序/清空/修改都先在本地生效，点顶部「写入电台」才写回电台。')
        ttk.Label(ed, textvariable=self.v_status, wraplength=800).grid(row=4, column=0, columnspan=11, sticky='w', pady=(6, 0))

        self.logw = tk.Text(self, height=6, wrap='word', state='disabled')
        self.logw.pack(fill='x', pady=(6, 0))

    def log(self, msg):
        self.logw.configure(state='normal')
        self.logw.insert('end', str(msg) + '\n')
        self.logw.see('end')
        self.logw.configure(state='disabled')

    def refresh_ports(self):
        ports = list_ports()
        self.port_box['values'] = ports
        if not self.v_port.get() and ports:
            self.v_port.set(ports[0])

    # ---- session ----
    def _open(self):
        port = port_of(self.v_port.get())
        if not port:
            raise IOError('请选择串口')
        self.link = cp.CpsLink(port, logger=self.log)
        self.link.hello()

    def on_disconnect(self):
        if self.app.busy.is_set():
            messagebox.showinfo('断开连接', '正在读写电台，请稍候再断开。')
            return
        if self.link is None:
            self.v_status.set('当前未连接。')
            return
        try:
            self.link.end()
        except Exception:  # noqa: BLE001
            pass
        self.link.close()
        self.link = None
        self.v_status.set('已断开连接。')

    def _set_progress(self, p):
        p = max(0.0, min(1.0, p))
        self.bar['value'] = int(p * 1000)
        self.v_pct.set('%d%%' % int(p * 100))

    def on_read(self):
        if self.app.busy.is_set():
            return
        self.app.busy.set()

        def job():
            try:
                self._open()
                self.log('已连接，读取信道 …')
                self.records = self.link.read_channels(
                    progress=lambda p: self._set_progress(p))
                self.orig = [bytes(r) if r is not None else None for r in self.records]
                self.link.end()
                self._render()
                self._set_progress(1.0)
                self.v_status.set('已读取 %d 个信道槽。' % cp.CHANNEL_COUNT)
            except Exception as e:  # noqa: BLE001
                self.log('错误：%s' % e)
                self.v_status.set('读取失败：%s' % e)
                messagebox.showerror('读电台', str(e))
            finally:
                if self.link:
                    self.link.close()
                    self.link = None
                self._set_progress(0.0)
                self.app.busy.clear()

        threading.Thread(target=job, daemon=True).start()

    def _render(self):
        self.tree.delete(*self.tree.get_children())
        for i, rec in enumerate(self.records):
            ch = cp.decode_channel(rec)
            if not ch:
                continue
            mod_i = ch['mod'] if 0 <= ch['mod'] < len(cp.MODULATION) else 0
            step_i = ch['step'] if 0 <= ch['step'] < len(cp.STEPS) else 4
            self.tree.insert('', 'end', iid=str(i), values=(
                i + 1, ch['name'], cp.freq_text(ch['rx']), cp.freq_text(ch['tx']),
                cp.tone_text(ch['rx_tone']), cp.tone_text(ch['tx_tone']),
                LOW_TEXT if ch['low_power'] else HAM_TEXT,
                NARROW_TEXT if ch['narrow'] else WIDE_TEXT,
                cp.MODULATION[mod_i], cp.step_label(step_i),
                '是' if ch['scan'] else '否',
                cp.PTT_IDS[ch['ptt_id']]))

    def _selected_slot(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def on_select(self, _evt=None):
        slot = self._selected_slot()
        if slot is None:
            return
        ch = cp.decode_channel(self.records[slot])
        if not ch:
            self._clear_editor()
            return
        self.v_name.set(ch['name'])
        self.v_rx.set(cp.freq_text(ch['rx']))
        self.v_tx.set(cp.freq_text(ch['tx']))
        self.v_rxt.set(cp.tone_text(ch['rx_tone']))
        self.v_txt.set(cp.tone_text(ch['tx_tone']))
        self.v_power.set(LOW_TEXT if ch['low_power'] else HAM_TEXT)
        self.v_bw.set(NARROW_TEXT if ch['narrow'] else WIDE_TEXT)
        self.v_scan.set(ch['scan'])
        self.v_ptt.set(cp.PTT_IDS[ch['ptt_id']])
        self.v_signal.set(str(ch.get('signal', 0)))
        self.v_squelch.set(str(ch.get('squelch', 0)))
        mod_i = ch['mod'] if 0 <= ch['mod'] < len(cp.MODULATION) else 0
        step_i = ch['step'] if 0 <= ch['step'] < len(cp.STEPS) else 4
        self.v_mod.set(cp.MODULATION[mod_i])
        self.v_step.set(cp.step_label(step_i))

    def _clear_editor(self):
        for v in (self.v_name, self.v_rx, self.v_tx, self.v_rxt, self.v_txt):
            v.set('')
        self.v_power.set(HAM_TEXT)
        self.v_bw.set(WIDE_TEXT)
        self.v_scan.set(True)
        self.v_ptt.set(cp.PTT_IDS[0])
        self.v_signal.set('0')
        self.v_squelch.set('2')
        self.v_step.set(cp.step_label(4))
        self.v_mod.set(cp.MODULATION[1])

    def _collect(self, old):
        rx = cp.parse_freq(self.v_rx.get())
        tx = cp.parse_freq(self.v_tx.get())
        if rx <= 0:
            raise ValueError('接收频率无效')
        if tx < 0:
            raise ValueError('发射频率无效')
        self._check_freq(rx, '接收')
        if tx:
            self._check_freq(tx, '发射')
        rxt = self.tone_values.get(self.v_rxt.get(), 0)
        txt = self.tone_values.get(self.v_txt.get(), 0)
        try:
            signal = int(self.v_signal.get().strip())
        except ValueError:
            raise ValueError('组呼信号码需为 0-255 的整数')
        if not 0 <= signal <= 255:
            raise ValueError('组呼信号码需为 0-255')
        try:
            squelch = int(self.v_squelch.get())
        except ValueError:
            squelch = 0
        squelch = max(0, min(9, squelch))
        step_i = self.step_values.get(self.v_step.get(), 4)
        mod_i = self.mod_values.get(self.v_mod.get(), 1)
        ch = cp.empty_channel()
        ch.update(name=self.v_name.get().strip(), rx=rx, tx=tx,
                  rx_tone=rxt, tx_tone=txt,
                  low_power=self.v_power.get() == LOW_TEXT,
                  narrow=self.v_bw.get() == NARROW_TEXT,
                  scan=self.v_scan.get(),
                  ptt_id=cp.PTT_IDS.index(self.v_ptt.get()),
                  signal=signal, squelch=squelch, step=step_i, mod=mod_i)
        return cp.encode_channel(ch, old=old)

    @staticmethod
    def _check_freq(f, side):
        if f < 1800000 or f > 130000000:
            raise ValueError('%s 频率超出范围 (18–1300 MHz)' % side)
        if 66000000 <= f < 84000000:
            raise ValueError('%s 频率落在禁用区间 66–84 MHz' % side)

    def _active_slots(self):
        return [i for i, r in enumerate(self.records) if not cp.is_empty(r)]

    def _select_slot(self, slot):
        self.tree.selection_set(str(slot))
        self.tree.see(str(slot))

    def on_write(self):
        slot = self._selected_slot()
        if slot is None:
            messagebox.showinfo('写频', '请先在表格里选中一个信道。')
            return
        old = self.records[slot]
        try:
            rec = self._collect(old)
        except ValueError as e:
            messagebox.showerror('写频', str(e))
            return
        self.records[slot] = rec
        self._render()
        self._select_slot(slot)
        self.v_status.set('信道 %d 已在本地更新，点顶部「写入电台」写回电台。' % (slot + 1))

    def on_add(self):
        if self.app.busy.is_set():
            return
        slot = next((i for i, r in enumerate(self.records) if cp.is_empty(r)), None)
        if slot is None:
            messagebox.showinfo('写频', '信道槽位已满（%d 个），无法新增。' % cp.CHANNEL_COUNT)
            return
        try:
            rec = self._collect(None)
        except ValueError as e:
            messagebox.showerror('写频', str(e))
            return
        self.records[slot] = rec
        self._render()
        self._select_slot(slot)
        self.v_status.set('已新增到信道槽位 %d（本地，待保存）。' % (slot + 1))

    def on_sort_freq(self):
        active = self._active_slots()
        if len(active) < 2:
            messagebox.showinfo('写频', '有效信道不足两个，无需排序。')
            return
        pairs = [(cp.decode_channel(self.records[i])['rx'], i, self.records[i]) for i in active]
        pairs.sort(key=lambda p: p[0])
        new = [None] * cp.CHANNEL_COUNT
        for i, (_, _, rec) in enumerate(pairs):
            new[i] = rec
        self.records = new
        self._render()
        self.v_status.set('已按接收频率升序重排（本地，待保存）。')

    def on_move(self, direction):
        slot = self._selected_slot()
        if slot is None:
            messagebox.showinfo('写频', '请先选中要移动的信道。')
            return
        active = self._active_slots()
        if slot not in active:
            return
        idx = active.index(slot)
        j = idx + direction
        if j < 0 or j >= len(active):
            self.v_status.set('已经是%s，无法再移动。' % ('最前' if direction < 0 else '最后'))
            return
        other = active[j]
        self.records[slot], self.records[other] = self.records[other], self.records[slot]
        self._render()
        self._select_slot(other)
        self.v_status.set('信道已移动（本地，待保存）。')

    def on_delete(self):
        slot = self._selected_slot()
        if slot is None:
            messagebox.showinfo('写频', '请先选中要清空的信道。')
            return
        self.records[slot] = cp.BLANK
        self._render()
        self._clear_editor()
        self.v_status.set('信道 %d 已在本地标记清空，点「写入电台」后才从电台擦除。' % (slot + 1))

    def on_save(self):
        if self.app.busy.is_set():
            return
        diffs = []
        for i in range(cp.CHANNEL_COUNT):
            cur, old = self.records[i], self.orig[i]
            if cp.is_empty(cur) and cp.is_empty(old):
                continue
            if not cp.is_empty(cur) and not cp.is_empty(old) and bytes(cur) == bytes(old):
                continue
            diffs.append((i, cp.BLANK if cp.is_empty(cur) else bytes(cur)))
        if not diffs:
            self.v_status.set('没有需要保存的改动。')
            return
        port = port_of(self.v_port.get())
        if not messagebox.askyesno(
                '写入电台',
                '将把 %d 项信道改动写入电台 %s？\n\n保存过程中不要断电、拔线。'
                % (len(diffs), port),
                icon='warning'):
            return
        self.app.busy.set()

        def job():
            try:
                self._open()
                self.log('写入 %d 个改动槽 …' % len(diffs))
                for k, (slot, payload) in enumerate(diffs):
                    self.link.write_channel(slot, payload)
                    self._set_progress(0.5 * (k + 1) / len(diffs))
                self.link.end()
                # 第二会话回读校验，与单槽写入的做法一致
                self._open()
                for k, (slot, payload) in enumerate(diffs):
                    back = self.link.read_block(slot * cp.CHANNEL_SIZE, cp.CHANNEL_SIZE)
                    if bytes(back) != bytes(payload):
                        raise IOError('回读校验不一致 @信道 %d' % (slot + 1))
                    self._set_progress(0.5 + 0.5 * (k + 1) / max(1, len(diffs)))
                self.link.end()
                self.orig = [bytes(r) if r is not None else None for r in self.records]
                self._render()
                self.v_status.set('已保存 %d 项改动并通过回读校验。' % len(diffs))
            except Exception as e:  # noqa: BLE001
                self.v_status.set('保存失败：%s' % e)
                self.log('错误：%s' % e)
                messagebox.showerror('写频', str(e))
            finally:
                if self.link:
                    self.link.close()
                    self.link = None
                self._set_progress(0.0)
                self.app.busy.clear()

        threading.Thread(target=job, daemon=True).start()


# --------------------------------------------------------------------------- #
# 开机图片页
# --------------------------------------------------------------------------- #

def load_splash_image(path, fit='cover'):
    """Open any supported image, fit it to 128×128, return (RGB PIL image,
    RGB565 little-endian bytes) what the radio splash stores at 0x0C0000."""
    im = Image.open(path)
    im = im.convert('RGBA')
    bg = Image.new('RGBA', im.size, (0, 0, 0, 255))
    bg.alpha_composite(im)
    rgb = bg.convert('RGB')
    W, H = cp.PIC_W, cp.PIC_H
    if fit == 'cover':
        s = max(W / rgb.width, H / rgb.height)
    else:
        s = min(W / rgb.width, H / rgb.height)
    nw, nh = max(1, round(rgb.width * s)), max(1, round(rgb.height * s))
    rs = rgb.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGB', (W, H), (0, 0, 0))
    canvas.paste(rs, ((W - nw) // 2, (H - nh) // 2))
    return canvas, rgb_to_rgb565(canvas)


def rgb_to_rgb565(im):
    """128×128 RGB PIL image -> RGB565 little-endian bytes."""
    px = im.load()
    out = bytearray(cp.PIC_BYTES)
    o = 0
    for y in range(cp.PIC_H):
        for x in range(cp.PIC_W):
            r, g, b = px[x, y]
            v = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            out[o] = v & 0xFF
            out[o + 1] = v >> 8
            o += 2
    return bytes(out)


def rgb565_to_image(pix):
    """RGB565 LE bytes -> 128×128 RGB PIL image (read-back / preview)."""
    im = Image.new('RGB', (cp.PIC_W, cp.PIC_H))
    px = im.load()
    o = 0
    for y in range(cp.PIC_H):
        for x in range(cp.PIC_W):
            v = pix[o] | (pix[o + 1] << 8)
            o += 2
            r = round(((v >> 11) & 31) * 255 / 31)
            g = round(((v >> 5) & 63) * 255 / 63)
            b = round((v & 31) * 255 / 31)
            px[x, y] = (r, g, b)
    return im


class PicPage(ttk.Frame):
    PREVIEW_SCALE = 3

    def __init__(self, nb, app):
        super().__init__(nb, padding=10)
        self.app = app
        self.pix = None          # RGB565 LE bytes
        self.src_image = None    # 128×128 RGB PIL image
        self.link = None
        self.tkimg = None

        top = ttk.Frame(self)
        top.pack(fill='x')
        ttk.Label(top, text='串口').pack(side='left')
        self.v_port = tk.StringVar()
        self.port_box = ttk.Combobox(top, textvariable=self.v_port, state='readonly', width=28)
        self.port_box.pack(side='left', padx=6)
        ttk.Button(top, text='刷新', command=self.refresh_ports).pack(side='left')
        ttk.Button(top, text='打开图片', command=self.on_open).pack(side='left', padx=6)
        ttk.Button(top, text='读取电台', command=self.on_read_picture).pack(side='left', padx=6)
        ttk.Button(top, text='导入电台', command=self.on_import).pack(side='left', padx=6)
        ttk.Button(top, text='保存图片', command=self.on_save).pack(side='left', padx=6)
        self.v_pct = tk.StringVar(value='')
        self.bar = ttk.Progressbar(top, maximum=1000, length=180)
        self.bar.pack(side='right')
        ttk.Label(top, textvariable=self.v_pct, width=7, anchor='e').pack(side='right', padx=(6, 0))
        self.refresh_ports()

        body = ttk.Frame(self)
        body.pack(fill='both', expand=True, pady=6)
        pv = ttk.Frame(body)
        pv.pack(side='left', padx=6)
        self.preview = ttk.Label(pv, relief='solid', borderwidth=1, background='#000')
        self.preview.pack()
        self.v_status = tk.StringVar(
            value='尚未选择图片。支持 PNG / JPG / BMP 等格式，将自动缩放到 128×128。')
        ttk.Label(body, textvariable=self.v_status, justify='left', wraplength=300).pack(
            side='left', padx=12, fill='y')

        self.logw = tk.Text(self, height=6, state='disabled', wrap='word')
        self.logw.pack(fill='x', pady=(6, 0))

    # ---- helpers ----
    def log(self, msg):
        self.logw.configure(state='normal')
        self.logw.insert('end', str(msg) + '\n')
        self.logw.see('end')
        self.logw.configure(state='disabled')

    def refresh_ports(self):
        ports = list_ports()
        self.port_box['values'] = ports
        if not self.v_port.get() and ports:
            self.v_port.set(ports[0])

    def _set_progress(self, p):
        p = max(0.0, min(1.0, p))
        self.bar['value'] = int(p * 1000)
        self.v_pct.set('%d%%' % int(p * 100))

    def _show_preview(self, im):
        big = im.resize((cp.PIC_W * self.PREVIEW_SCALE,
                         cp.PIC_H * self.PREVIEW_SCALE), Image.NEAREST)
        self.tkimg = ImageTk.PhotoImage(big)
        self.preview.configure(image=self.tkimg)

    # ---- actions ----
    def on_open(self):
        if self.app.busy.is_set():
            return
        path = filedialog.askopenfilename(
            title='选择开机图片',
            filetypes=[('图片', '*.png *.jpg *.jpeg *.bmp *.gif *.webp'), ('所有文件', '*.*')])
        if not path:
            return
        try:
            im, pix = load_splash_image(path)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror('图片', '无法读取该图片：%s' % e)
            return
        self.src_image = im
        self.pix = pix
        self._show_preview(im)
        self.v_status.set('已载入「%s」，已转换为 128×128 RGB565。' % os.path.basename(path))
        self.log('打开图片：%s' % path)

    def on_read_picture(self):
        if self.app.busy.is_set():
            return
        port = port_of(self.v_port.get())
        if not port:
            messagebox.showerror('读取电台', '请选择串口。')
            return
        self.app.busy.set()
        self.bar['value'] = 0
        self.v_pct.set('0%')

        def job():
            try:
                self.log('连接 %s 读取开机图片 …' % port)
                with cp.CpsLink(port, logger=self.log) as link:
                    pix = link.read_picture(progress=self._set_progress)
                self.pix = pix
                if all(b == 0xFF for b in pix):
                    self.src_image = None
                    self.preview.configure(image='')
                    self.tkimg = None
                    self.v_status.set('机器当前未保存开机图片（空白）。')
                    self.log('读取完成：无开机图片（全 FF）。')
                else:
                    im = rgb565_to_image(pix)
                    self.src_image = im
                    self._show_preview(im)
                    self.v_status.set('已读回机器内的开机图片。')
                    self.log('读取完成：已读回开机图片。')
                self._set_progress(1.0)
            except Exception as e:  # noqa: BLE001
                self.log('错误：%s' % e)
                self.v_status.set('读取失败：%s' % e)
                messagebox.showerror('读取电台', str(e))
            finally:
                self.app.busy.clear()

        threading.Thread(target=job, daemon=True).start()

    def on_save(self):
        if self.app.busy.is_set():
            return
        if self.pix is None and self.src_image is None:
            messagebox.showerror('保存图片', '请先打开图片或从电台读取图片。')
            return
        im = self.src_image or rgb565_to_image(self.pix)
        path = filedialog.asksaveasfilename(
            title='保存开机图片',
            defaultextension='.png',
            initialfile='splash-128x128.png',
            filetypes=[('PNG 图片（可再次打开导入）', '*.png'),
                       ('RGB565 裸位图备份', '*.bin')])
        if not path:
            return
        try:
            if path.lower().endswith('.bin'):
                pix = self.pix if self.pix is not None else rgb_to_rgb565(im)
                with open(path, 'wb') as f:
                    f.write(pix)
            else:
                im.save(path, 'PNG')
            self.v_status.set('已保存到：%s' % path)
            self.log('保存图片：%s' % path)
        except Exception as e:  # noqa: BLE001
            self.v_status.set('保存失败：%s' % e)
            messagebox.showerror('保存图片', str(e))

    def on_import(self):
        if self.app.busy.is_set():
            return
        if self.pix is None:
            messagebox.showerror('导入电台', '请先打开图片。')
            return
        port = port_of(self.v_port.get())
        if not port:
            messagebox.showerror('导入电台', '请选择串口。')
            return
        if not messagebox.askyesno(
                '导入开机图片',
                '把开机图片写入 %s 上的电台？\n\n电台回到主屏幕、插好编程线，不要让其他程序占用串口，重启后显示。' % port,
                icon='warning'):
            return
        self.app.busy.set()
        self.bar['value'] = 0
        self.v_pct.set('0%')

        def job():
            try:
                self.log('连接 %s 写入开机图片 …' % port)
                with cp.CpsLink(port, logger=self.log) as link:
                    link.write_picture(self.pix, progress=lambda p: self._set_progress(p * 0.5))
                self.log('写入完成，重新连接回读校验 …')
                with cp.CpsLink(port, logger=self.log) as link:
                    link.verify_picture(self.pix, progress=lambda p: self._set_progress(0.5 + p * 0.5))
                self.v_status.set('开机图片已写入并回读校验通过，重启电台后显示。')
                self._set_progress(1.0)
            except Exception as e:  # noqa: BLE001
                self.log('错误：%s' % e)
                self.v_status.set('写入失败：%s' % e)
                messagebox.showerror('导入电台', str(e))
            finally:
                self.app.busy.clear()

        threading.Thread(target=job, daemon=True).start()


class AboutPage(ttk.Frame):
    REPO_URL = 'https://github.com/BA4IPJ/5Rmini-tool'

    def __init__(self, nb, app):
        super().__init__(nb, padding=20)
        self.app = app
        box = ttk.Frame(self)
        box.pack(expand=True)

        ttk.Label(box, text='5Rmini-tool', font=('TkDefaultFont', 20, 'bold')).pack(pady=(0, 6))
        ttk.Label(box, text='UV-5R Mini 刷机 / 写频 / 开机图片工具  v%s' % APP_VERSION).pack()

        ttk.Label(box, text='项目地址', foreground='#777').pack(pady=(20, 2))
        link = ttk.Label(box, text=self.REPO_URL, foreground='#1a6dd9', cursor='hand2',
                         font=('TkDefaultFont', 11, 'underline'))
        link.pack()
        link.bind('<Button-1>', lambda _e: webbrowser.open(self.REPO_URL))

        ttk.Label(box, text='BA4IPJ', font=('TkDefaultFont', 13)).pack(pady=(16, 0))

        ttk.Label(box, text='汉化思路来自 BA4KKG；刷机协议基于上游 Open-UV5R-Mini。',
                  foreground='#777').pack(pady=(18, 0))


if __name__ == '__main__':
    app = App()
    app.mainloop()
