# -*- coding: utf-8 -*-
"""Codeplug protocol for the UV-5R Mini (CHIRP-compatible), Python port of web/lib/cps.js + src/app/program.c.

Session (115200 8N1, programming cable):
  PC "PROGRAMCOLORPROU"          radio 0x06
  PC "R" addr16 len8              radio "R" addr16 len8 + len bytes (scrambled)
  PC "W" addr16 len8 + scrambled radio 0x06
  PC "E"                          end

Scramble: XOR with cycling key b'CO 7'; a space key byte, or data 00 / FF / key / ~key, stays put.
It is its own inverse.

Channel record: 32 bytes, 999 slots from external flash 0x0000.
  0-3 RX BCD freq, 4-7 TX BCD freq (TX FF FF FF FF = RX only)
  8-9 RX tone u16, 10-11 TX tone u16
  12 group-call code, 13 PTT-ID (0 off / 1 start / 2 end / 3 both)
  14 bits0-1: non-zero = low power
  15 bit6 narrow, bit2 scan
  16-19 ours (modulation/step/squelch) — left untouched unless hasExt
  20-31 name ASCII, 0x00 / 0xFF terminator
"""
import re
import struct

HELLO = b'PROGRAMCOLORPROU'
PROG_BAUD = 115200
CHANNEL_COUNT = 999
CHANNEL_SIZE = 32
CH_AREA_LEN = CHANNEL_COUNT * CHANNEL_SIZE   # 0x7CE0
BLOCK = 0x80

# External CJK bitmap font area (src/driver/extflash_map.h EXTFLASH_ZH_LO/HI).
EXTFLASH_ZH_LO = 0x100000
EXTFLASH_ZH_HI = 0x126000
FONT_MAGIC = b'U5CF'

# Power-on picture (src/app/app.c splash, program.c "P"/"Q"): external flash
# 0x0C0000, 128x128 RGB565, low byte first (u16 LE), 32 KB. P/Q data is plain,
# not scrambled (unlike W/G). All-FF means no picture.
PIC_ADDR = 0x0C0000
PIC_W = 128
PIC_H = 128
PIC_BYTES = PIC_W * PIC_H * 2


def parse_font_header(data):
    """Validate a font.bin header. Returns (count, body_off, size) or raises ValueError."""
    if len(data) < 32:
        raise ValueError('字库文件过短（<32 字节头）')
    if data[0:4] != FONT_MAGIC:
        raise ValueError('字库头 magic 不匹配：%s（应为 U5CF）' % data[0:4].hex())
    import struct as _st
    version, glyph = _st.unpack_from('<HH', data, 4)
    count, = _st.unpack_from('<I', data, 8)
    hdr, body_off, fsize = _st.unpack_from('<III', data, 12)
    if fsize != len(data):
        raise ValueError('字库头大小 %d 与实际 %d 不符' % (fsize, len(data)))
    if body_off + count * glyph > fsize:
        raise ValueError('字库索引/字模越界')
    return count, glyph, body_off, fsize
KEY = b'CO 7'

# --- tones (src/radio/tones.c, same order as web/lib/cps.js) -----------------

CTCSS = [
    630, 670, 693, 719, 744, 770, 797, 825, 854, 885, 915, 948, 974, 1000, 1035, 1072, 1109,
    1148, 1188, 1230, 1273, 1318, 1365, 1413, 1462, 1514, 1567, 1598, 1622, 1655, 1679, 1713,
    1738, 1773, 1799, 1835, 1862, 1899, 1928, 1966, 1995, 2035, 2065, 2107, 2181, 2257, 2291,
    2336, 2418, 2503, 2541,
]

DCS = [
    19, 21, 22, 25, 26, 30, 35, 39, 41, 43, 44, 53, 57, 58, 59, 60, 76, 77, 78, 82, 85, 89, 90, 92,
    99, 101, 106, 109, 110, 114, 117, 122, 124, 133, 138, 147, 149, 150, 163, 164, 165, 166, 169, 170,
    173, 177, 179, 181, 182, 185, 188, 198, 201, 205, 213, 217, 218, 227, 230, 233, 238, 244, 245, 249,
    265, 266, 267, 275, 281, 282, 293, 294, 298, 300, 301, 306, 308, 309, 310, 323, 326, 334, 339, 342,
    346, 358, 373, 390, 394, 404, 407, 409, 410, 421, 428, 434, 436, 451, 458, 467, 473, 474, 476, 483,
    492,
]

TONE_NONE, TONE_CTCSS, TONE_DCS_N, TONE_DCS_I = 0, 1, 2, 3
PTT_IDS = ['Off', 'At start', 'At end', 'Both']

# Modulation (src/radio/radio.h Modulation_t): 0 Auto, 1 FM, 2 AM, 3 USB.
MODULATION = ['Auto', 'FM', 'AM', 'USB']
# Step grid in 10 Hz units (src/radio/radio.c RADIO_Steps), index 0-9.
STEPS = [250, 500, 625, 1000, 1250, 2000, 2500, 5000, 10000, 833]
SQUELCH_LEVELS = list(range(10))   # 0 (open) .. 9


def step_label(i):
    """Step index -> kHz label, e.g. 12.5, 6.25, 8.33."""
    i = i if 0 <= i < len(STEPS) else 4
    khz = STEPS[i] / 100.0
    s = ('%.2f' % khz).rstrip('0').rstrip('.')
    return s + ' kHz'


def crypt(data):
    """CHIRP _crypt, self-inverse."""
    out = bytearray()
    for i, x in enumerate(data):
        k = KEY[i & 3]
        if k == 0x20 or x in (0, 0xFF, k, k ^ 0xFF):
            out.append(x)
        else:
            out.append(x ^ k)
    return bytes(out)


# --- frequency (BCD, 10 Hz units, 8-digit) -----------------------------------

def bcd_freq(b, at=0):
    """Return frequency in 10 Hz units, or -1 on a non-digit nibble."""
    v = 0
    for i in range(3, -1, -1):
        hi = b[at + i] >> 4
        lo = b[at + i] & 15
        if hi > 9 or lo > 9:
            return -1
        v = v * 100 + hi * 10 + lo
    return v


def put_bcd_freq(b, at, v):
    v = int(v) & 0xFFFFFFFF
    for i in range(4):
        two = v % 100
        b[at + i] = ((two // 10) << 4) | (two % 10)
        v //= 100


def parse_freq(text):
    """MHz text -> 10 Hz units; 0 empty, -1 invalid."""
    t = str(text if text is not None else '').strip().replace(',', '.')
    if not t:
        return 0
    if not _NUM_RE.match(t):
        return -1
    return round(float(t) * 1e5)


_NUM_RE = re.compile(r'^\d+(\.\d*)?$')


def freq_text(v):
    if not v:
        return ''
    whole = v // 100000
    frac = str(v % 100000).zfill(5)
    frac = frac.rstrip('0')
    return ('%d.%s' % (whole, frac)) if frac else str(whole)


# --- tones -------------------------------------------------------------------

def tone_kind(t):
    if not t or t == 0xFFFF:
        return TONE_NONE
    if 600 <= t <= 3000:
        return TONE_CTCSS
    if t <= len(DCS):
        return TONE_DCS_N
    if t <= 2 * len(DCS):
        return TONE_DCS_I
    return TONE_NONE


def tone_code(t):
    k = tone_kind(t)
    if k == TONE_DCS_N:
        return DCS[t - 1]
    if k == TONE_DCS_I:
        return DCS[t - 1 - len(DCS)]
    return 0


def tone_text(t):
    k = tone_kind(t)
    if k == TONE_NONE:
        return 'Off'
    if k == TONE_CTCSS:
        return '%.1f' % (t / 10)
    c = tone_code(t)
    return 'D%d%d%d%s' % ((c >> 6) & 7, (c >> 3) & 7, c & 7, 'I' if k == TONE_DCS_I else 'N')


def tone_options():
    """[(value, label)] for a dropdown."""
    out = [(0, 'Off')]
    for t in CTCSS:
        out.append((t, '%.1f' % (t / 10)))
    for i, c in enumerate(DCS):
        label = 'D%d%d%d' % ((c >> 6) & 7, (c >> 3) & 7, c & 7)
        out.append((i + 1, label + 'N'))
        out.append((i + 1 + len(DCS), label + 'I'))
    return out


def _sum8(b, at):
    return (b[at] + b[at + 1] + b[at + 2]) & 0xFF


# --- channel record -----------------------------------------------------------

def decode_channel(rec):
    """Return a dict, or None when the slot is empty / frequency invalid."""
    if not rec or len(rec) < CHANNEL_SIZE or rec[0] == 0xFF:
        return None
    rx = bcd_freq(rec)
    if rx <= 0:
        return None
    tx = bcd_freq(rec, 4)
    if (rec[4] & rec[5] & rec[6] & rec[7]) == 0xFF or tx < 0:
        tx = 0
    elif tx == 0:
        tx = rx
    has_ext = ((0x5A ^ _sum8(rec, 16)) & 0xFF) == rec[19]
    # Name bytes: new codeplug stores UTF-8; older radios/tools wrote GBK. Try UTF-8 first, then GBK.
    raw = bytes(rec[20:32])
    nz = raw.split(b'\x00')[0].rstrip(b'\xff').rstrip(b' ')
    try:
        name = nz.decode('utf-8')
    except UnicodeDecodeError:
        try:
            name = nz.decode('gbk')
        except UnicodeDecodeError:
            name = ''.join(chr(b) if 0x20 <= b < 0x7F else '?' for b in nz)
    name = name.rstrip()
    rx_tone = struct.unpack_from('<H', rec, 8)[0]
    tx_tone = struct.unpack_from('<H', rec, 10)[0]
    return {
        'raw': bytes(rec[:CHANNEL_SIZE]),
        'rx': rx, 'tx': tx,
        'rx_tone': rx_tone if tone_kind(rx_tone) != TONE_NONE else 0,
        'tx_tone': tx_tone if tone_kind(tx_tone) != TONE_NONE else 0,
        'low_power': (rec[14] & 3) != 0,
        'ptt_id': rec[13] & 3,
        'narrow': (rec[15] & 0x40) != 0,
        'scan': (rec[15] & 0x04) != 0,
        'signal': rec[12],
        'has_ext': has_ext,
        'mode': has_ext and (rec[16] & 0xFF) or 0,
        'mod': has_ext and (rec[17] & 3) or 0,
        'mode_idx': has_ext and ((rec[17] >> 2) & 3) or 0,
        'step': has_ext and (rec[17] >> 4) or 4,
        'squelch': has_ext and (rec[18] & 15) or 0,
        'name': name,
    }


def encode_channel(ch, old=None):
    """Encode ch over old (kept bytes this tool does not model)."""
    rec = bytearray(CHANNEL_SIZE)
    old_ext = bool(old and len(old) >= CHANNEL_SIZE and old[0] != 0xFF)
    if old_ext:
        rec[:] = old[:CHANNEL_SIZE]
    old_mode_idx = (old[17] >> 2) & 3 if old_ext else 0
    put_bcd_freq(rec, 0, ch['rx'])
    if ch.get('tx'):
        put_bcd_freq(rec, 4, ch['tx'])
    else:
        rec[4:8] = b'\xFF\xFF\xFF\xFF'
    struct.pack_into('<H', rec, 8, int(ch.get('rx_tone', 0)) & 0xFFFF)
    struct.pack_into('<H', rec, 10, int(ch.get('tx_tone', 0)) & 0xFFFF)
    rec[12] = ch.get('signal', 0) & 0xFF
    rec[13] = (rec[13] & ~3) | (ch.get('ptt_id', 0) & 3)
    rec[14] = (rec[14] & ~3) | (1 if ch.get('low_power') else 0)
    rec[15] = (rec[15] & ~0x44) | (0x40 if ch.get('narrow') else 0) | (0x04 if ch.get('scan', True) else 0)
    # bytes 16-19: kept as old unless the channel already holds our own fields.
    if ch.get('has_ext'):
        rec[16] = ch.get('mode', 0) & 0xFF
        rec[17] = ((ch.get('mod', 0) & 3) |
                   ((ch.get('mode_idx', old_mode_idx) & 3) << 2) |
                   ((ch.get('step', 4) & 15) << 4)) & 0xFF
        rec[18] = ch.get('squelch', 0) & 15
        rec[19] = (0x5A ^ _sum8(rec, 16)) & 0xFF
    name = ch.get('name', '') or ''
    raw = name.encode('utf-8')[:12]
    while raw:                       # drop a trailing incomplete UTF-8 sequence
        try:
            raw.decode('utf-8')
            break
        except UnicodeDecodeError:
            raw = raw[:-1]
    for i in range(12):
        rec[20 + i] = raw[i] if i < len(raw) else 0
    return bytes(rec)


def empty_channel():
    return {'rx': 0, 'tx': 0, 'rx_tone': 0, 'tx_tone': 0, 'low_power': False,
            'ptt_id': 0, 'narrow': False, 'scan': True, 'signal': 0,
            'has_ext': True, 'mode': 0, 'mod': 0, 'mode_idx': 0,
            'step': 4, 'squelch': 0, 'name': ''}


# Erased / empty slot: all FF, no valid RX frequency.
BLANK = b'\xFF' * CHANNEL_SIZE


def is_empty(rec):
    """True when the slot holds no valid channel record."""
    return rec is None or decode_channel(rec) is None


# --- zones (scan lists, MMZ1 table at 0xC000) ---------------------------------

ZONES_ADDR = 0xC000
ZONES_LEN = 0x1000
ZONE_MAX = 24
ZONE_NAME_LEN = 12
ZONE_MAP_LEN = 128
_ZONE_NAMES_AT = 0x200
_ZONE_MAPS_AT = 0x400


def _crc16_xmodem(data, crc=0):
    """CRC-16/XMODEM, poly 0x1021, init 0 (src/store/zones.c crc16)."""
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc & 0xFFFF


def decode_zones(area):
    """Return [{name, members:[slot,...]}]; blank / damaged table -> []."""
    if not area or len(area) < ZONES_LEN:
        return []
    a = bytes(area)
    if a[0:4] != b'MMZ1':
        return []
    count = a[5]
    if a[4] != 1 or count > ZONE_MAX or a[6] or a[7]:
        return []
    if struct.unpack_from('<H', a, 8)[0] != CHANNEL_COUNT:
        return []
    zones = []
    crc = _crc16_xmodem(a[0:62])
    for z in range(count):
        at = _ZONE_NAMES_AT + 16 * z
        nb = a[at:at + ZONE_NAME_LEN]
        n = 0
        while n < ZONE_NAME_LEN and 0x20 <= nb[n] <= 0x7E:
            n += 1
        if n == 0:
            return []
        if any(nb[i] for i in range(n, ZONE_NAME_LEN)):
            return []
        zones.append({'name': nb[:n].decode('ascii'), 'members': []})
        crc = _crc16_xmodem(a[at:at + 16], crc)
    for z in range(count):
        base = _ZONE_MAPS_AT + ZONE_MAP_LEN * z
        if (a[base + 124] & 0x80) or a[base + 125] or a[base + 126] or a[base + 127]:
            return []
        members = [n for n in range(CHANNEL_COUNT)
                   if (a[base + (n >> 3)] >> (n & 7)) & 1]
        zones[z]['members'] = members
        crc = _crc16_xmodem(a[base:base + ZONE_MAP_LEN], crc)
    if crc != struct.unpack_from('<H', a, 62)[0]:
        return []
    return zones


def encode_zones(zones):
    """Encode zones to ZONES_LEN bytes. Empty list -> all FF (blank table)."""
    clean = []
    for z in (zones or [])[:ZONE_MAX]:
        members = sorted({m for m in z.get('members', []) if 0 <= m < CHANNEL_COUNT})
        if not members:
            continue
        name = str(z.get('name', '') or '')[:ZONE_NAME_LEN]
        if not name:
            name = 'Z%d' % (len(clean) + 1)
        clean.append({'name': name, 'members': members})
    if not clean:
        return b'\xFF' * ZONES_LEN
    out = bytearray(ZONES_LEN)
    out[0:4] = b'MMZ1'
    out[4] = 1
    out[5] = len(clean)
    struct.pack_into('<H', out, 8, CHANNEL_COUNT)
    for i, z in enumerate(clean):
        at = _ZONE_NAMES_AT + 16 * i
        nb = z['name'].encode('ascii', 'replace')[:ZONE_NAME_LEN]
        out[at:at + len(nb)] = nb
        struct.pack_into('<H', out, at + 12, len(z['members']))
        base = _ZONE_MAPS_AT + ZONE_MAP_LEN * i
        for m in z['members']:
            out[base + (m >> 3)] |= 1 << (m & 7)
    crc = _crc16_xmodem(out[0:62])
    crc = _crc16_xmodem(out[_ZONE_NAMES_AT:_ZONE_NAMES_AT + 16 * len(clean)], crc)
    crc = _crc16_xmodem(out[_ZONE_MAPS_AT:_ZONE_MAPS_AT + ZONE_MAP_LEN * len(clean)], crc)
    struct.pack_into('<H', out, 62, crc)
    out[64:_ZONE_NAMES_AT] = b'\xFF' * (_ZONE_NAMES_AT - 64)
    out[_ZONE_NAMES_AT + 16 * len(clean):_ZONE_MAPS_AT] = \
        b'\xFF' * (_ZONE_MAPS_AT - (_ZONE_NAMES_AT + 16 * len(clean)))
    out[_ZONE_MAPS_AT + ZONE_MAP_LEN * len(clean):] = \
        b'\xFF' * (ZONES_LEN - (_ZONE_MAPS_AT + ZONE_MAP_LEN * len(clean)))
    return bytes(out)


# --- serial session -----------------------------------------------------------

class CpsLink:
    """CHIRP programming session over a serial port. Context manager."""

    def __init__(self, port, baud=PROG_BAUD, timeout=2.0, logger=None):
        import serial
        # Non-blocking port: reads return whatever is buffered at once, and the
        # callers poll on their own deadlines. A blocking port timeout makes
        # read() wait the full timeout for a short reply that never fills the
        # requested size, which stalls every block for seconds.
        self.s = serial.Serial(port, baudrate=baud, timeout=0)
        self._timeout = timeout
        # Keep DTR/RTS deasserted, like the flash SerialLink: some programming
        # cables wire these to the radio's reset / direction line, and leaving
        # them at the OS default can hold the radio or silence the RX line.
        for attr in ('dtr', 'rts'):
            try:
                setattr(self.s, attr, False)
            except Exception:  # noqa: BLE001
                pass
        self._open = True
        self._logcb = logger

    def _trace(self, tag, data):
        if self._logcb:
            try:
                self._logcb('%s %s' % (tag, bytes(data).hex(' ')))
            except Exception:
                pass

    def close(self):
        if self._open:
            self.s.close()
            self._open = False

    def __enter__(self):
        self.hello()
        return self

    def __exit__(self, *exc):
        self.end()
        self.close()

    def _write(self, b):
        self._trace('TX', b)
        self.s.write(b)
        self.s.flush()

    def _drain(self, idle=0.3):
        """Read until nothing arrives for `idle` s (mirrors the page's quiet())."""
        import time
        end = time.monotonic() + 3.0
        last = time.monotonic()
        while time.monotonic() < end and time.monotonic() - last < idle:
            chunk = self.s.read(50)
            if chunk:
                last = time.monotonic()
            else:
                time.sleep(0.01)

    def _read_exact(self, n, timeout=2.0):
        import time
        end = time.monotonic() + timeout
        buf = b''
        while len(buf) < n and time.monotonic() < end:
            chunk = self.s.read(n - len(buf))
            if chunk:
                buf += chunk
        if len(buf) < n:
            raise IOError('timeout reading %d bytes (got %d)' % (n, len(buf)))
        self._trace('RX', buf)
        return buf

    def hello(self):
        last = ''
        for i in range(4):
            self.s.reset_input_buffer()
            self._write(HELLO)
            ack = self._read_exact(1, timeout=1.5)
            if b'\x06' in ack:
                self._drain()
                return
            last = ack.hex()
            self._trace('hello ack', ack)
        raise IOError('handshake failed, ack=%s (radio on main screen, cable in, another app not holding the port?)' % last)

    def read_block(self, addr, n):
        n = min(n, 0x80)
        head = bytes([ord('R'), addr >> 8, addr & 0xFF, n])
        import time
        got = b''
        for _ in range(3):
            self._write(head)
            end = time.monotonic() + 3.0
            buf = b''
            while time.monotonic() < end:
                chunk = self.s.read(200)
                if chunk:
                    buf += chunk
                else:
                    time.sleep(0.002)
                for i in range(0, len(buf) - 4 - n + 1):
                    if buf[i:i + 4] == head:
                        return crypt(buf[i + 4:i + 4 + n])
                if len(buf) > 4 + n:
                    buf = buf[-(4 + n):]
            got = buf
            self._drain()
        seen = got[:8].hex(' ')
        raise IOError('no good answer for read at 0x%04X (%d bytes came%s)'
                      % (addr, len(got), (': ' + seen) if seen else ''))

    def write_block(self, addr, data):
        if len(data) > 0x80:
            raise ValueError('block too long')
        self._write(b'W' + addr.to_bytes(2, 'big') + bytes([len(data)]) + crypt(data))
        ack = self._read_exact(1)
        if ack != b'\x06':
            raise IOError('write ack=%s at 0x%04X' % (ack.hex(), addr))

    def _write_font_block(self, addr, data):
        """New CJK command 'G': head cmd(1) addr(4 BE) len(1) + scrambled data; ack 0x06."""
        self._write(b'G' + addr.to_bytes(4, 'big') + bytes([len(data)]) + crypt(data))
        ack = self._read_exact(1)
        if ack != b'\x06':
            raise IOError('font write ack=%s at 0x%06X' % (ack.hex(), addr))

    def _read_font_block(self, addr, n):
        """New CJK command 'g': head cmd(1) addr(4 BE) len(1); reply scrambled data."""
        self._write(b'g' + addr.to_bytes(4, 'big') + bytes([n]))
        # locate the 6-byte head in the stream
        import time
        end = time.monotonic() + 3.0
        buf = b''
        while time.monotonic() < end:
            chunk = self.s.read(100)
            if chunk:
                buf += chunk
                self._trace('RX', chunk)
            else:
                time.sleep(0.002)
            for i in range(0, len(buf) - 6 - n + 1):
                if buf[i] == ord('g') and buf[i + 5] == n:
                    return crypt(buf[i + 6:i + 6 + n])
            if len(buf) > 6 + n:
                buf = buf[-(6 + n):]
        raise IOError('no font read answer at 0x%06X (got %s)' % (addr, buf.hex(' ')))

    def write_font_blocks(self, data, progress=None):
        """Write all font blocks in this session (flush happens when the session ends via end())."""
        count, glyph, body_off, fsize = parse_font_header(data)
        if fsize > EXTFLASH_ZH_HI - EXTFLASH_ZH_LO:
            raise ValueError('字库超出中文区容量')
        off = 0
        while off < fsize:
            n = min(BLOCK, fsize - off)
            self._write_font_block(EXTFLASH_ZH_LO + off, data[off:off + n])
            off += n
            if progress:
                progress(off / fsize)
        return count

    def verify_font(self, data, progress=None):
        """Reopen session and read the font back from flash, compare block by block."""
        count, glyph, body_off, fsize = parse_font_header(data)
        off = 0
        while off < fsize:
            n = min(BLOCK, fsize - off)
            back = self._read_font_block(EXTFLASH_ZH_LO + off, n)
            if bytes(back) != bytes(data[off:off + n]):
                raise IOError('字库回读不一致 @0x%06X' % (EXTFLASH_ZH_LO + off))
            off += n
            if progress:
                progress(off / fsize)
        return count

    def write_font(self, data, progress=None):
        """Write font.bin into the external CJK font area.

        The sector buffer reaches flash only when the session ends; callers that
        verify must reopen a second session, like the channel page does.
        """
        return self.write_font_blocks(data, progress=progress)

    # --- power-on picture ("P" write / "Q" read, plain bytes, not scrambled) ---

    def _write_pic_block(self, off, data):
        self._write(b'P' + off.to_bytes(2, 'big') + bytes([len(data)]) + bytes(data))
        ack = self._read_exact(1)
        if ack != b'\x06':
            raise IOError('picture write ack=%s at 0x%04X' % (ack.hex(), off))

    def _read_pic_block(self, off, n):
        self._write(b'Q' + off.to_bytes(2, 'big') + bytes([n]))
        import time
        end = time.monotonic() + 3.0
        buf = b''
        while time.monotonic() < end:
            chunk = self.s.read(200)
            if chunk:
                buf += chunk
            else:
                time.sleep(0.002)
            for i in range(0, len(buf) - 4 - n + 1):
                if buf[i] == ord('Q') and ((buf[i + 1] << 8) | buf[i + 2]) == off and buf[i + 3] == n:
                    return bytes(buf[i + 4:i + 4 + n])
            if len(buf) > 4 + n:
                buf = buf[-(4 + n):]
        raise IOError('no picture read answer at 0x%04X (got %s)' % (off, buf.hex(' ')))

    def write_picture(self, pix, progress=None):
        """Write the 32 KB RGB565 LE splash image in this session.
        The sector buffer reaches flash only when the session ends; verify in a
        second session, like the font page does."""
        if len(pix) != PIC_BYTES:
            raise ValueError('picture must be %d bytes' % PIC_BYTES)
        off = 0
        while off < PIC_BYTES:
            n = min(BLOCK, PIC_BYTES - off)
            self._write_pic_block(off, pix[off:off + n])
            off += n
            if progress:
                progress(off / PIC_BYTES)

    def verify_picture(self, pix, progress=None):
        off = 0
        while off < PIC_BYTES:
            n = min(BLOCK, PIC_BYTES - off)
            back = self._read_pic_block(off, n)
            if bytes(back) != bytes(pix[off:off + n]):
                raise IOError('picture read-back differs @0x%06X' % (PIC_ADDR + off))
            off += n
            if progress:
                progress(off / PIC_BYTES)

    def read_picture(self, progress=None):
        out = bytearray()
        off = 0
        while off < PIC_BYTES:
            n = min(BLOCK, PIC_BYTES - off)
            out += self._read_pic_block(off, n)
            off += n
            if progress:
                progress(off / PIC_BYTES)
        return bytes(out)

    def read_channels(self, progress=None):
        """Return list of 999 records (bytes, 32 each)."""
        import time
        records = []
        addr = 0
        remaining = CH_AREA_LEN
        total = CH_AREA_LEN
        while remaining > 0:
            n = min(BLOCK, remaining)
            block = self.read_block(addr, n)
            records.append(block)
            addr += n
            remaining -= n
            if progress:
                progress(1 - remaining / total)
            # Brief pause so the radio's main loop drains its UART before the
            # next request; short now that the port is non-blocking.
            time.sleep(0.002)
        raw = b''.join(records)
        return [raw[i:i + CHANNEL_SIZE] for i in range(0, CH_AREA_LEN, CHANNEL_SIZE)]

    def write_channel(self, slot, rec):
        """Write one 32-byte record, 32-byte aligned (matches CHIRP layout)."""
        addr = slot * CHANNEL_SIZE
        self.write_block(addr, rec)

    def read_area(self, addr, n, progress=None):
        """Read a raw region in BLOCK-sized chunks; returns concatenated bytes."""
        off = 0
        total = n
        chunks = []
        while off < total:
            b = min(BLOCK, total - off)
            chunks.append(self.read_block(addr + off, b))
            off += b
            if progress:
                progress(off / total)
        return b''.join(chunks)

    def write_area(self, addr, data, progress=None):
        """Write a raw region in BLOCK-sized chunks."""
        off = 0
        total = len(data)
        while off < total:
            b = min(BLOCK, total - off)
            self.write_block(addr + off, data[off:off + b])
            off += b
            if progress:
                progress(off / total)

    def end(self):
        try:
            self._write(b'E')
            self._drain()
        except Exception:
            pass
