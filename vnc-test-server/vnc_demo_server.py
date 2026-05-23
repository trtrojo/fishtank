#!/usr/bin/env python3
"""
Demo VNC server — speaks RFB 3.8, shows a test pattern at a configurable
resolution, with optional password authentication.  Zero external dependencies.

Displays live keystroke log and mouse position on the framebuffer.

Usage:
    python vnc_demo_server.py [--port 5900] [--width 1024] [--height 768] [--password secret]

Connect with any VNC client (TigerVNC, RealVNC, macOS Screen Sharing, etc.)
"""

import argparse
import datetime
import os
import socket
import struct
import threading
import time
import zlib

# ── RFB constants ───────────────────────────────────────────────────

RFB_VERSION = b"RFB 003.008\n"
SEC_NONE = 1
SEC_VNC_AUTH = 2
ENC_RAW = 0
ENC_ZLIB = 6

MSG_SET_PIXEL_FORMAT = 0
MSG_SET_ENCODINGS = 2
MSG_FB_UPDATE_REQUEST = 3
MSG_KEY_EVENT = 4
MSG_POINTER_EVENT = 5
MSG_CLIENT_CUT_TEXT = 6


# ── Pure-Python DES for VNC authentication ──────────────────────────

_IP = [58,50,42,34,26,18,10,2,60,52,44,36,28,20,12,4,
       62,54,46,38,30,22,14,6,64,56,48,40,32,24,16,8,
       57,49,41,33,25,17,9,1,59,51,43,35,27,19,11,3,
       61,53,45,37,29,21,13,5,63,55,47,39,31,23,15,7]
_FP = [40,8,48,16,56,24,64,32,39,7,47,15,55,23,63,31,
       38,6,46,14,54,22,62,30,37,5,45,13,53,21,61,29,
       36,4,44,12,52,20,60,28,35,3,43,11,51,19,59,27,
       34,2,42,10,50,18,58,26,33,1,41,9,49,17,57,25]
_E = [32,1,2,3,4,5,4,5,6,7,8,9,8,9,10,11,12,13,12,13,14,15,16,17,
      16,17,18,19,20,21,20,21,22,23,24,25,24,25,26,27,28,29,28,29,30,31,32,1]
_P = [16,7,20,21,29,12,28,17,1,15,23,26,5,18,31,10,
      2,8,24,14,32,27,3,9,19,13,30,6,22,11,4,25]
_S = [
 [[14,4,13,1,2,15,11,8,3,10,6,12,5,9,0,7],[0,15,7,4,14,2,13,1,10,6,12,11,9,5,3,8],
  [4,1,14,8,13,6,2,11,15,12,9,7,3,10,5,0],[15,12,8,2,4,9,1,7,5,11,3,14,10,0,6,13]],
 [[15,1,8,14,6,11,3,4,9,7,2,13,12,0,5,10],[3,13,4,7,15,2,8,14,12,0,1,10,6,9,11,5],
  [0,14,7,11,10,4,13,1,5,8,12,6,9,3,2,15],[13,8,10,1,3,15,4,2,11,6,7,12,0,5,14,9]],
 [[10,0,9,14,6,3,15,5,1,13,12,7,11,4,2,8],[13,7,0,9,3,4,6,10,2,8,5,14,12,11,15,1],
  [13,6,4,9,8,15,3,0,11,1,2,12,5,10,14,7],[1,10,13,0,6,9,8,7,4,15,14,3,11,5,2,12]],
 [[7,13,14,3,0,6,9,10,1,2,8,5,11,12,4,15],[13,8,11,5,6,15,0,3,4,7,2,12,1,10,14,9],
  [10,6,9,0,12,11,7,13,15,1,3,14,5,2,8,4],[3,15,0,6,10,1,13,8,9,4,5,11,12,7,2,14]],
 [[2,12,4,1,7,10,11,6,8,5,3,15,13,0,14,9],[14,11,2,12,4,7,13,1,5,0,15,10,3,9,8,6],
  [4,2,1,11,10,13,7,8,15,9,12,5,6,3,0,14],[11,8,12,7,1,14,2,13,6,15,0,9,10,4,5,3]],
 [[12,1,10,15,9,2,6,8,0,13,3,4,14,7,5,11],[10,15,4,2,7,12,9,5,6,1,13,14,0,11,3,8],
  [9,14,15,5,2,8,12,3,7,0,4,10,1,13,11,6],[4,3,2,12,9,5,15,10,11,14,1,7,6,0,8,13]],
 [[4,11,2,14,15,0,8,13,3,12,9,7,5,10,6,1],[13,0,11,7,4,9,1,10,14,3,5,12,2,15,8,6],
  [1,4,11,13,12,3,7,14,10,15,6,8,0,5,9,2],[6,11,13,8,1,4,10,7,9,5,0,15,14,2,3,12]],
 [[13,2,8,4,6,15,11,1,10,9,3,14,5,0,12,7],[1,15,13,8,10,3,7,4,12,5,6,11,0,14,9,2],
  [7,11,4,1,9,12,14,2,0,6,10,13,15,3,5,8],[2,1,14,7,4,10,8,13,15,12,9,0,3,5,6,11]],
]
_PC1 = [57,49,41,33,25,17,9,1,58,50,42,34,26,18,10,2,59,51,43,35,27,19,11,3,60,52,44,36,
        63,55,47,39,31,23,15,7,62,54,46,38,30,22,14,6,61,53,45,37,29,21,13,5,28,20,12,4]
_PC2 = [14,17,11,24,1,5,3,28,15,6,21,10,23,19,12,4,26,8,16,7,27,20,13,2,
        41,52,31,37,47,55,30,40,51,45,33,48,44,49,39,56,34,53,46,42,50,36,29,32]
_SHIFTS = [1,1,2,2,2,2,2,2,1,2,2,2,2,2,2,1]

def _bytes_to_bits(data):
    bits = []
    for byte in data:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    return bits

def _bits_to_bytes(bits):
    out = bytearray()
    for i in range(0, len(bits), 8):
        val = 0
        for j in range(8):
            val = (val << 1) | bits[i + j]
        out.append(val)
    return bytes(out)

def _permute(bits, table):
    return [bits[t - 1] for t in table]

def _xor(a, b):
    return [x ^ y for x, y in zip(a, b)]

def _des_round(left, right, subkey):
    expanded = _permute(right, _E)
    xored = _xor(expanded, subkey)
    sbox_out = []
    for i in range(8):
        chunk = xored[i * 6:(i + 1) * 6]
        row = chunk[0] * 2 + chunk[5]
        col = chunk[1] * 8 + chunk[2] * 4 + chunk[3] * 2 + chunk[4]
        val = _S[i][row][col]
        for j in range(3, -1, -1):
            sbox_out.append((val >> j) & 1)
    return right, _xor(left, _permute(sbox_out, _P))

def _des_subkeys(key_bits):
    kp = _permute(key_bits, _PC1)
    c, d = kp[:28], kp[28:]
    subkeys = []
    for shift in _SHIFTS:
        c = c[shift:] + c[:shift]
        d = d[shift:] + d[:shift]
        subkeys.append(_permute(c + d, _PC2))
    return subkeys

def _des_encrypt_block(key8, block8):
    subkeys = _des_subkeys(_bytes_to_bits(key8))
    perm = _permute(_bytes_to_bits(block8), _IP)
    left, right = perm[:32], perm[32:]
    for i in range(16):
        left, right = _des_round(left, right, subkeys[i])
    return _bits_to_bytes(_permute(right + left, _FP))

def _reverse_bits(b):
    r = 0
    for _ in range(8):
        r = (r << 1) | (b & 1)
        b >>= 1
    return r

def vnc_encrypt_challenge(password, challenge):
    key = password.encode("latin-1")[:8].ljust(8, b"\x00")
    key = bytes(_reverse_bits(b) for b in key)
    return _des_encrypt_block(key, challenge[:8]) + _des_encrypt_block(key, challenge[8:16])


# ── 5x7 bitmap font ────────────────────────────────────────────────

_FONT_RAW = {
    '0':"01110 10001 10011 10101 11001 10001 01110",
    '1':"00100 01100 00100 00100 00100 00100 01110",
    '2':"01110 10001 00001 00010 00100 01000 11111",
    '3':"11111 00010 00100 00010 00001 10001 01110",
    '4':"00010 00110 01010 10010 11111 00010 00010",
    '5':"11111 10000 11110 00001 00001 10001 01110",
    '6':"00110 01000 10000 11110 10001 10001 01110",
    '7':"11111 00001 00010 00100 01000 01000 01000",
    '8':"01110 10001 10001 01110 10001 10001 01110",
    '9':"01110 10001 10001 01111 00001 00010 01100",
    'A':"01110 10001 10001 11111 10001 10001 10001",
    'B':"11110 10001 10001 11110 10001 10001 11110",
    'C':"01110 10001 10000 10000 10000 10001 01110",
    'D':"11100 10010 10001 10001 10001 10010 11100",
    'E':"11111 10000 10000 11110 10000 10000 11111",
    'F':"11111 10000 10000 11110 10000 10000 10000",
    'G':"01110 10001 10000 10111 10001 10001 01111",
    'H':"10001 10001 10001 11111 10001 10001 10001",
    'I':"01110 00100 00100 00100 00100 00100 01110",
    'J':"00111 00010 00010 00010 00010 10010 01100",
    'K':"10001 10010 10100 11000 10100 10010 10001",
    'L':"10000 10000 10000 10000 10000 10000 11111",
    'M':"10001 11011 10101 10101 10001 10001 10001",
    'N':"10001 10001 11001 10101 10011 10001 10001",
    'O':"01110 10001 10001 10001 10001 10001 01110",
    'P':"11110 10001 10001 11110 10000 10000 10000",
    'Q':"01110 10001 10001 10001 10101 10010 01101",
    'R':"11110 10001 10001 11110 10100 10010 10001",
    'S':"01110 10001 10000 01110 00001 10001 01110",
    'T':"11111 00100 00100 00100 00100 00100 00100",
    'U':"10001 10001 10001 10001 10001 10001 01110",
    'V':"10001 10001 10001 10001 01010 01010 00100",
    'W':"10001 10001 10001 10101 10101 10101 01010",
    'X':"10001 10001 01010 00100 01010 10001 10001",
    'Y':"10001 10001 01010 00100 00100 00100 00100",
    'Z':"11111 00001 00010 00100 01000 10000 11111",
    'a':"00000 00000 01110 00001 01111 10001 01111",
    'b':"10000 10000 10110 11001 10001 10001 11110",
    'c':"00000 00000 01110 10000 10000 10001 01110",
    'd':"00001 00001 01101 10011 10001 10001 01111",
    'e':"00000 00000 01110 10001 11111 10000 01110",
    'f':"00110 01001 01000 11100 01000 01000 01000",
    'g':"00000 00000 01111 10001 01111 00001 01110",
    'h':"10000 10000 10110 11001 10001 10001 10001",
    'i':"00100 00000 01100 00100 00100 00100 01110",
    'j':"00010 00000 00110 00010 00010 10010 01100",
    'k':"10000 10000 10010 10100 11000 10100 10010",
    'l':"01100 00100 00100 00100 00100 00100 01110",
    'm':"00000 00000 11010 10101 10101 10001 10001",
    'n':"00000 00000 10110 11001 10001 10001 10001",
    'o':"00000 00000 01110 10001 10001 10001 01110",
    'p':"00000 00000 11110 10001 11110 10000 10000",
    'q':"00000 00000 01101 10011 01111 00001 00001",
    'r':"00000 00000 10110 11001 10000 10000 10000",
    's':"00000 00000 01110 10000 01110 00001 11110",
    't':"01000 01000 11100 01000 01000 01001 00110",
    'u':"00000 00000 10001 10001 10001 10011 01101",
    'v':"00000 00000 10001 10001 01010 01010 00100",
    'w':"00000 00000 10001 10001 10101 10101 01010",
    'x':"00000 00000 10001 01010 00100 01010 10001",
    'y':"00000 00000 10001 10001 01111 00001 01110",
    'z':"00000 00000 11111 00010 00100 01000 11111",
    ' ':"00000 00000 00000 00000 00000 00000 00000",
    '!':"00100 00100 00100 00100 00100 00000 00100",
    '@':"01110 10001 10111 10101 10110 10000 01110",
    '#':"01010 01010 11111 01010 11111 01010 01010",
    '$':"00100 01111 10100 01110 00101 11110 00100",
    '%':"11001 11001 00010 00100 01000 10011 10011",
    '^':"00100 01010 10001 00000 00000 00000 00000",
    '&':"01100 10010 10100 01000 10101 10010 01101",
    '*':"00000 00100 10101 01110 10101 00100 00000",
    '(':"00010 00100 01000 01000 01000 00100 00010",
    ')':"01000 00100 00010 00010 00010 00100 01000",
    '-':"00000 00000 00000 11111 00000 00000 00000",
    '_':"00000 00000 00000 00000 00000 00000 11111",
    '+':"00000 00100 00100 11111 00100 00100 00000",
    '=':"00000 00000 11111 00000 11111 00000 00000",
    '[':"01110 01000 01000 01000 01000 01000 01110",
    ']':"01110 00010 00010 00010 00010 00010 01110",
    '{':"00110 01000 01000 10000 01000 01000 00110",
    '}':"01100 00010 00010 00001 00010 00010 01100",
    '\\':"10000 10000 01000 00100 00010 00001 00001",
    '|':"00100 00100 00100 00100 00100 00100 00100",
    ';':"00000 00100 00100 00000 00100 00100 01000",
    "'":"00100 00100 00100 00000 00000 00000 00000",
    '"':"01010 01010 01010 00000 00000 00000 00000",
    ',':"00000 00000 00000 00000 00000 00100 01000",
    '.':"00000 00000 00000 00000 00000 01100 01100",
    '/':"00001 00001 00010 00100 01000 10000 10000",
    '?':"01110 10001 00001 00010 00100 00000 00100",
    '<':"00010 00100 01000 10000 01000 00100 00010",
    '>':"01000 00100 00010 00001 00010 00100 01000",
    '~':"00000 00000 01000 10101 00010 00000 00000",
    '`':"01000 00100 00010 00000 00000 00000 00000",
    ':':"00000 00100 00100 00000 00100 00100 00000",
}

_FONT = {ch: rows.split() for ch, rows in _FONT_RAW.items()}


# ── Pre-computed glyph runs ─────────────────────────────────────────
# Instead of per-pixel writes, each glyph is decomposed into horizontal
# runs of set pixels.  At render time each run is a single slice assign.

_GLYPH_CACHE = {}

def _get_glyph_runs(ch, scale):
    key = (ch, scale)
    runs = _GLYPH_CACHE.get(key)
    if runs is not None:
        return runs
    rows = _FONT.get(ch) or _FONT.get('?') or []
    runs = []
    for ri, row in enumerate(rows):
        run_start = None
        for ci in range(len(row) + 1):
            on = ci < len(row) and row[ci] == '1'
            if on and run_start is None:
                run_start = ci
            elif not on and run_start is not None:
                for sy in range(scale):
                    runs.append((ri * scale + sy,
                                 run_start * scale,
                                 (ci - run_start) * scale))
                run_start = None
    _GLYPH_CACHE[key] = runs
    return runs


# ── Drawing primitives ──────────────────────────────────────────────

def _draw_rect(fb, width, height, rx, ry, rw, rh, rgb):
    r, g, b = rgb
    x0, x1 = max(0, rx), min(rx + rw, width)
    y0, y1 = max(0, ry), min(ry + rh, height)
    if x0 >= x1 or y0 >= y1:
        return
    fill = struct.pack("BBBB", b, g, r, 255) * (x1 - x0)
    stride = width * 4
    off = y0 * stride + x0 * 4
    n = len(fill)
    for _ in range(y1 - y0):
        fb[off:off + n] = fill
        off += stride


def _draw_text(fb, width, height, text, x, y, rgb, scale=1):
    r, g, b = rgb
    pixel4 = struct.pack("BBBB", b, g, r, 255)
    max_run = 5 * scale
    fill = pixel4 * max_run
    fill_mv = memoryview(fill)
    stride = width * 4
    for ch in text:
        runs = _get_glyph_runs(ch, scale)
        for dy, dx, run_len in runs:
            py = y + dy
            if not (0 <= py < height):
                continue
            px = x + dx
            if px >= width or px + run_len <= 0:
                continue
            cl = max(0, -px)
            n = min(run_len - cl, width - px - cl)
            if n > 0:
                off = py * stride + (px + cl) * 4
                fb[off:off + n * 4] = fill_mv[:n * 4]
        x += 6 * scale


def _draw_crosshair(fb, width, height, mx, my, rgb, size=15):
    r, g, b = rgb
    pixel = struct.pack("BBBB", b, g, r, 255)
    outline = struct.pack("BBBB", 0, 0, 0, 255)
    stride = width * 4
    for i in range(-size, size + 1):
        px = mx + i
        if 0 <= px < width and 0 <= my < height:
            off = my * stride + px * 4
            fb[off:off+4] = pixel
            for d in (-1, 1):
                py = my + d
                if 0 <= py < height:
                    fb[py * stride + px * 4:py * stride + px * 4 + 4] = outline
        py = my + i
        if 0 <= mx < width and 0 <= py < height:
            off = py * stride + mx * 4
            fb[off:off+4] = pixel
            for d in (-1, 1):
                px2 = mx + d
                if 0 <= px2 < width:
                    fb[py * stride + px2 * 4:py * stride + px2 * 4 + 4] = outline


# ── X11 keysym handling ─────────────────────────────────────────────

_KEYSYM_NAMES = {
    0xFF08: "Backspace", 0xFF09: "Tab", 0xFF0D: "Return", 0xFF1B: "Escape",
    0xFF50: "Home", 0xFF51: "Left", 0xFF52: "Up", 0xFF53: "Right",
    0xFF54: "Down", 0xFF55: "PageUp", 0xFF56: "PageDown", 0xFF57: "End",
    0xFF63: "Insert", 0xFFFF: "Delete",
    0xFFE1: "Shift_L", 0xFFE2: "Shift_R",
    0xFFE3: "Ctrl_L", 0xFFE4: "Ctrl_R",
    0xFFE5: "CapsLock", 0xFFE6: "NumLock",
    0xFFE7: "Meta_L", 0xFFE8: "Meta_R",
    0xFFE9: "Alt_L", 0xFFEA: "Alt_R",
    0xFFEB: "Super_L", 0xFFEC: "Super_R",
}
for _i in range(12):
    _KEYSYM_NAMES[0xFFBE + _i] = f"F{_i + 1}"


def _keysym_name(keysym):
    if 0x20 <= keysym <= 0x7E:
        return repr(chr(keysym))
    return _KEYSYM_NAMES.get(keysym, f"0x{keysym:04X}")


_KEYSYM_DISPLAY = {
    0xFF08: "\b", 0xFF09: "\t", 0xFF0D: "\n",
    0xFF1B: "[Esc]",
    0xFF50: "[Home]", 0xFF51: "[Left]", 0xFF52: "[Up]",
    0xFF53: "[Right]", 0xFF54: "[Down]",
    0xFF55: "[PgUp]", 0xFF56: "[PgDn]", 0xFF57: "[End]",
    0xFF63: "[Ins]", 0xFFFF: "[Del]",
    0xFFE1: "[Shift]", 0xFFE2: "[Shift]",
    0xFFE3: "[Ctrl]", 0xFFE4: "[Ctrl]",
    0xFFE5: "[Caps]", 0xFFE6: "[Num]",
    0xFFE7: "[Meta]", 0xFFE8: "[Meta]",
    0xFFE9: "[Alt]", 0xFFEA: "[Alt]",
    0xFFEB: "[Win]", 0xFFEC: "[Win]",
}
for _i in range(12):
    _KEYSYM_DISPLAY[0xFFBE + _i] = f"[F{_i+1}]"


def _keysym_to_char(keysym):
    if 0x20 <= keysym <= 0x7E:
        return chr(keysym)
    return _KEYSYM_DISPLAY.get(keysym)


# ── Shared server state ─────────────────────────────────────────────

class ServerState:
    def __init__(self, base_fb, width, height):
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.width = width
        self.height = height
        self.key_buffer = []
        self.mouse_x = width // 2
        self.mouse_y = height // 2
        self.mouse_buttons = 0
        self.version = 0

        # Layout constants
        self.scale = max(1, min(width, height) // 300)
        s = self.scale
        self.char_w = 6 * s
        self.char_h = 7 * s
        self.pad = 8 * s

        self.panel_y = height * 2 // 3 + 8
        self.panel_h = height // 3 - 16
        self.key_panel_x = 8
        self.key_panel_w = width // 2 - 16
        self.mouse_panel_x = width // 2 + 8
        self.mouse_panel_w = width // 2 - 16

        self.max_cols = max(1, (self.key_panel_w - 2 * self.pad) // self.char_w)
        self.max_rows = max(1, (self.panel_h - 3 * self.pad - self.char_h)
                           // (self.char_h + s))

        self._text_x = self.key_panel_x + self.pad
        self._text_y = self.panel_y + 2 * self.pad + self.char_h

        mp = self.mouse_panel_x + self.pad
        self._mouse_tx = mp
        self._mouse_line1_y = self.panel_y + 2 * self.pad + self.char_h
        self._mouse_line2_y = self.panel_y + 3 * self.pad + 2 * self.char_h

        self._bar_h = max(4, self.char_h // 2)
        self._bar_x = mp + 3 * self.char_w
        self._bar_y1 = self.panel_y + 4 * self.pad + 3 * self.char_h + s
        self._bar_y2 = self._bar_y1 + self._bar_h + s * 2
        self._bar_w = self.mouse_panel_w - 2 * self.pad - 3 * self.char_w

        # Byte offset where the panel area begins (for partial restore)
        self._panel_row = max(0, self.panel_y)
        self._panel_byte = self._panel_row * width * 4

        # Clock layout — centered, just below the title at the top
        base_scale = max(1, min(width, height) // 200)
        title_scale = base_scale * 3
        title_top = title_scale * 5
        title_h = 7 * title_scale
        clock_scale = title_scale
        clock_cw = 6 * clock_scale
        clock_ch = 7 * clock_scale
        clock_text_w = 8 * clock_cw  # "HH:MM:SS"
        self._clock_scale = clock_scale
        self._clock_x = (width - clock_text_w) // 2
        self._clock_y = title_top + title_h + title_scale
        self._clock_row0 = max(0, self._clock_y - 4)
        self._clock_row1 = min(height, self._clock_y + clock_ch + 4)
        self._clock_byte0 = self._clock_row0 * width * 4
        self._clock_byte1 = self._clock_row1 * width * 4

        # Bake panel backgrounds and static labels into the base framebuffer
        fb = bytearray(base_fb)
        _draw_rect(fb, width, height, self.key_panel_x, self.panel_y,
                   self.key_panel_w, self.panel_h, (15, 15, 25))
        _draw_text(fb, width, height, "KEYSTROKES",
                   self.key_panel_x + self.pad, self.panel_y + self.pad,
                   (0, 200, 0), s)
        _draw_rect(fb, width, height, self.mouse_panel_x, self.panel_y,
                   self.mouse_panel_w, self.panel_h, (15, 15, 25))
        _draw_text(fb, width, height, "MOUSE",
                   self.mouse_panel_x + self.pad, self.panel_y + self.pad,
                   (0, 200, 0), s)
        _draw_text(fb, width, height, "X:", mp, self._bar_y1,
                   (180, 180, 180), s)
        _draw_text(fb, width, height, "Y:", mp, self._bar_y2,
                   (180, 180, 180), s)

        self.base_fb = bytes(fb)
        self._working_fb = bytearray(self.base_fb)
        self._prev_mx = width // 2
        self._prev_my = height // 2

        # Render cache shared across clients
        self._cached_frame = None
        self._cached_ver = -1

        # Start clock tick thread
        self._clock_thread = threading.Thread(target=self._tick_clock,
                                              daemon=True)
        self._clock_thread.start()

    def _tick_clock(self):
        while True:
            now = datetime.datetime.now()
            delay = 1.0 - now.microsecond / 1_000_000
            time.sleep(delay)
            with self.cond:
                self.version += 1
                self._cached_frame = None
                self.cond.notify_all()

    def on_key(self, keysym, down):
        if not down:
            return
        ch = _keysym_to_char(keysym)
        if ch is None:
            return
        with self.cond:
            if ch == '\b':
                if self.key_buffer:
                    self.key_buffer.pop()
            else:
                self.key_buffer.append(ch)
                if len(self.key_buffer) > 500:
                    self.key_buffer = self.key_buffer[-500:]
            self.version += 1
            self._cached_frame = None
            self.cond.notify_all()

    def on_pointer(self, x, y, buttons):
        with self.cond:
            self.mouse_x = x
            self.mouse_y = y
            self.mouse_buttons = buttons
            self.version += 1
            self._cached_frame = None
            self.cond.notify_all()

    def render(self):
        with self.lock:
            if self._cached_frame is not None:
                return self._cached_frame, self._cached_ver
            keys = list(self.key_buffer)
            mx, my, mb = self.mouse_x, self.mouse_y, self.mouse_buttons
            ver = self.version

        w, h = self.width, self.height
        fb = self._working_fb
        s = self.scale
        cw, ch_px, pad = self.char_w, self.char_h, self.pad
        stride = w * 4

        # ── Partial restore: bottom panel area from base ────────
        fb[self._panel_byte:] = self.base_fb[self._panel_byte:]

        # ── Restore old crosshair region (if in upper portion) ──
        omx, omy = self._prev_mx, self._prev_my
        xr = 16
        cr_y0 = max(0, omy - xr)
        cr_y1 = min(self._panel_row, omy + xr + 1)
        if cr_y0 < cr_y1:
            cr_x0 = max(0, omx - xr) * 4
            cr_x1 = min(w, omx + xr + 1) * 4
            cr_w = cr_x1 - cr_x0
            for row in range(cr_y0, cr_y1):
                off = row * stride + cr_x0
                fb[off:off + cr_w] = self.base_fb[off:off + cr_w]

        # ── Restore and draw clock ──────────────────────────────
        fb[self._clock_byte0:self._clock_byte1] = \
            self.base_fb[self._clock_byte0:self._clock_byte1]
        clock_str = datetime.datetime.now().strftime("%H:%M:%S")
        _draw_text(fb, w, h, clock_str,
                   self._clock_x, self._clock_y,
                   (255, 255, 255), self._clock_scale)

        # ── Keystroke text ──────────────────────────────────────
        text = "".join(keys)
        lines = []
        for segment in text.split('\n'):
            if not segment:
                lines.append("")
            else:
                while len(segment) > self.max_cols:
                    lines.append(segment[:self.max_cols])
                    segment = segment[self.max_cols:]
                lines.append(segment)
        visible = lines[-self.max_rows:]
        ty = self._text_y
        for line in visible:
            display = line.replace('\t', '    ')
            _draw_text(fb, w, h, display, self._text_x, ty,
                       (220, 220, 220), s)
            ty += ch_px + s

        if visible:
            cur_col = len(visible[-1].replace('\t', '    '))
            cur_line = len(visible) - 1
            cx = self._text_x + cur_col * cw
            cy = self._text_y + cur_line * (ch_px + s)
            _draw_rect(fb, w, h, cx, cy, max(2, s), ch_px, (220, 220, 220))

        # ── Mouse info ──────────────────────────────────────────
        pos_str = f"Position: ({mx}, {my})"
        _draw_text(fb, w, h, pos_str,
                   self._mouse_tx, self._mouse_line1_y,
                   (220, 220, 220), s)

        btn_l = "L" if mb & 1 else " "
        btn_m = "M" if mb & 2 else " "
        btn_r = "R" if mb & 4 else " "
        _draw_text(fb, w, h, f"Buttons:  [{btn_l}] [{btn_m}] [{btn_r}]",
                   self._mouse_tx, self._mouse_line2_y,
                   (220, 220, 220), s)

        # ── Position bars ───────────────────────────────────────
        bx, bw = self._bar_x, self._bar_w
        bh = self._bar_h

        _draw_rect(fb, w, h, bx, self._bar_y1, bw, bh, (40, 40, 40))
        xf = int(bw * min(mx, w) / max(w, 1))
        if xf > 0:
            _draw_rect(fb, w, h, bx, self._bar_y1, xf, bh, (0, 180, 220))

        _draw_rect(fb, w, h, bx, self._bar_y2, bw, bh, (40, 40, 40))
        yf = int(bw * min(my, h) / max(h, 1))
        if yf > 0:
            _draw_rect(fb, w, h, bx, self._bar_y2, yf, bh, (220, 140, 0))

        # ── Mouse crosshair ────────────────────────────────────
        _draw_crosshair(fb, w, h, mx, my, (255, 255, 0), size=12)
        self._prev_mx, self._prev_my = mx, my

        result = bytes(fb)
        with self.lock:
            if self.version == ver:
                self._cached_frame = result
                self._cached_ver = ver
        return result, ver


# ── Test-pattern base framebuffer ───────────────────────────────────

def generate_base_pattern(width, height, title="DEMO VNC SERVER"):
    bar_colors = [
        (192, 192, 192), (192, 192, 0), (0, 192, 192), (0, 192, 0),
        (192, 0, 192), (192, 0, 0), (0, 0, 192),
    ]
    bar_h = height * 2 // 3
    bar_w = width // len(bar_colors)

    bar_row = bytearray()
    for i, (r, g, b) in enumerate(bar_colors):
        seg_w = bar_w if i < len(bar_colors) - 1 else width - i * bar_w
        bar_row.extend(struct.pack("BBBB", b, g, r, 255) * seg_w)
    fb = bytearray(bytes(bar_row) * bar_h)

    grad_row = bytearray()
    for x in range(width):
        v = 255 * x // max(width - 1, 1)
        grad_row.extend(struct.pack("BBBB", v, v, v, 255))
    fb.extend(bytes(grad_row) * (height - bar_h))

    grid = struct.pack("BBBB", 80, 80, 80, 255)
    for x in range(0, width, 64):
        for y in range(height):
            off = (y * width + x) * 4
            fb[off:off+4] = grid
    for y in range(0, height, 64):
        row_start = y * width * 4
        for x in range(width):
            fb[row_start + x * 4:row_start + x * 4 + 4] = grid

    cx, cy = width // 2, height // 2
    green = struct.pack("BBBB", 0, 255, 0, 255)
    for i in range(-30, 31):
        if 0 <= cx + i < width:
            off = (cy * width + cx + i) * 4
            fb[off:off+4] = green
        if 0 <= cy + i < height:
            off = ((cy + i) * width + cx) * 4
            fb[off:off+4] = green

    scale = max(1, min(width, height) // 200)
    title_scale = scale * 3
    res_scale = scale * 2
    _draw_text(fb, width, height, title,
               cx - len(title) * 6 * title_scale // 2,
               title_scale * 5,
               (255, 255, 255), title_scale)
    res_label = f"{width}x{height}"
    _draw_text(fb, width, height, res_label,
               cx - len(res_label) * 6 * res_scale // 2,
               cy - 7 * res_scale // 2,
               (255, 255, 0), res_scale)

    return bytes(fb)


# ── RFB protocol ────────────────────────────────────────────────────

def _recv(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("client disconnected")
        buf += chunk
    return buf


def _handle_client(conn, addr, state, password):
    width, height = state.width, state.height
    stride = width * 4
    try:
        print(f"[+] Client connected: {addr}")

        conn.sendall(RFB_VERSION)
        client_ver = _recv(conn, 12)
        print(f"    Version: {client_ver.strip().decode(errors='replace')}")

        if password:
            conn.sendall(struct.pack("!BB", 1, SEC_VNC_AUTH))
            if _recv(conn, 1)[0] != SEC_VNC_AUTH:
                conn.sendall(struct.pack("!I", 1))
                return
            challenge = os.urandom(16)
            conn.sendall(challenge)
            response = _recv(conn, 16)
            if response != vnc_encrypt_challenge(password, challenge):
                conn.sendall(struct.pack("!I", 1))
                print("    Auth FAILED")
                return
            conn.sendall(struct.pack("!I", 0))
            print("    Auth OK")
        else:
            conn.sendall(struct.pack("!BB", 1, SEC_NONE))
            _recv(conn, 1)
            conn.sendall(struct.pack("!I", 0))

        _recv(conn, 1)  # ClientInit

        name = b"Demo VNC Server"
        pixel_fmt = struct.pack("!BBBBHHHBBBxxx",
                                32, 24, 0, 1, 255, 255, 255, 16, 8, 0)
        conn.sendall(struct.pack("!HH", width, height) + pixel_fmt +
                     struct.pack("!I", len(name)) + name)

        last_version = -1
        cached_fb, last_version = state.render()

        use_enc = ENC_RAW
        zlib_obj = None
        prev_buttons = 0

        while True:
            msg = _recv(conn, 1)[0]

            if msg == MSG_SET_PIXEL_FORMAT:
                _recv(conn, 19)

            elif msg == MSG_SET_ENCODINGS:
                _recv(conn, 1)
                n_enc = struct.unpack("!H", _recv(conn, 2))[0]
                encs = [struct.unpack("!i", _recv(conn, 4))[0]
                        for _ in range(n_enc)]
                supported = {ENC_RAW, ENC_ZLIB}
                use_enc = ENC_RAW
                for enc in encs:
                    if enc in supported:
                        use_enc = enc
                        break
                if use_enc == ENC_ZLIB and zlib_obj is None:
                    zlib_obj = zlib.compressobj(1)
                enc_name = {ENC_RAW: "raw", ENC_ZLIB: "zlib"}.get(use_enc)
                print(f"    Encoding: {enc_name} (client offered {len(encs)})")

            elif msg == MSG_FB_UPDATE_REQUEST:
                data = _recv(conn, 9)
                incremental, rx, ry, rw, rh = struct.unpack("!BHHHH", data)

                rendered = False
                if state.version != last_version:
                    cached_fb, last_version = state.render()
                    rendered = True

                if use_enc == ENC_ZLIB:
                    rw = min(rw, width - rx)
                    rh = min(rh, height - ry)
                    if rx == 0 and rw == width:
                        raw = cached_fb[ry * stride:(ry + rh) * stride]
                    else:
                        mv = memoryview(cached_fb)
                        parts = []
                        for row in range(ry, ry + rh):
                            s = row * stride + rx * 4
                            parts.append(mv[s:s + rw * 4])
                        raw = b"".join(parts)
                    comp = (zlib_obj.compress(raw)
                            + zlib_obj.flush(zlib.Z_SYNC_FLUSH))
                    hdr = struct.pack("!BxHHHHHiI",
                                      0, 1, rx, ry, rw, rh,
                                      ENC_ZLIB, len(comp))
                    conn.sendall(hdr)
                    conn.sendall(comp)
                elif rx == 0 and ry == 0 and rw >= width and rh >= height:
                    conn.sendall(struct.pack("!BxHHHHHi",
                                             0, 1, 0, 0, width, height,
                                             ENC_RAW))
                    conn.sendall(cached_fb)
                else:
                    rw = min(rw, width - rx)
                    rh = min(rh, height - ry)
                    hdr = struct.pack("!BxHHHHHi",
                                      0, 1, rx, ry, rw, rh, ENC_RAW)
                    mv = memoryview(cached_fb)
                    pieces = [hdr]
                    for row in range(ry, ry + rh):
                        s = row * stride + rx * 4
                        pieces.append(mv[s:s + rw * 4])
                    conn.sendall(b"".join(pieces))

            elif msg == MSG_KEY_EVENT:
                data = _recv(conn, 7)
                down = data[0]
                keysym = struct.unpack("!I", data[3:7])[0]
                action = "DN" if down else "UP"
                print(f"    KEY {action} {_keysym_name(keysym)}")
                state.on_key(keysym, down)

            elif msg == MSG_POINTER_EVENT:
                data = _recv(conn, 5)
                buttons = data[0]
                px, py = struct.unpack("!HH", data[1:5])
                if buttons != prev_buttons:
                    parts = []
                    for bit, name in ((1,"L"), (2,"M"), (4,"R"),
                                      (8,"ScrollUp"), (16,"ScrollDn")):
                        was = prev_buttons & bit
                        now = buttons & bit
                        if now and not was:
                            parts.append(f"+{name}")
                        elif was and not now:
                            parts.append(f"-{name}")
                    print(f"    MOUSE ({px},{py}) {' '.join(parts)}")
                    prev_buttons = buttons
                state.on_pointer(px, py, buttons)

            elif msg == MSG_CLIENT_CUT_TEXT:
                _recv(conn, 3)
                length = struct.unpack("!I", _recv(conn, 4))[0]
                _recv(conn, length)
            else:
                print(f"    Unknown message type {msg}")
                break

    except (ConnectionError, ConnectionResetError, OSError) as e:
        print(f"[-] {addr}: {e}")
    finally:
        conn.close()
        print(f"[-] Disconnected: {addr}")


def main():
    ap = argparse.ArgumentParser(description="Demo VNC server with test pattern")
    ap.add_argument("--port",     type=int, default=5900,      help="listen port (default 5900)")
    ap.add_argument("--width",    type=int, default=1024,      help="framebuffer width (default 1024)")
    ap.add_argument("--height",   type=int, default=768,       help="framebuffer height (default 768)")
    ap.add_argument("--password", type=str, default=None,      help="VNC password (max 8 chars)")
    ap.add_argument("--bind",     type=str, default="0.0.0.0", help="bind address (default 0.0.0.0)")
    ap.add_argument("--title",    type=str, default="DEMO VNC SERVER", help="title text on test pattern")
    args = ap.parse_args()

    if args.password and len(args.password) > 8:
        print("Warning: VNC passwords are truncated to 8 characters")
        args.password = args.password[:8]

    print(f"Generating {args.width}x{args.height} test pattern...")
    base_fb = generate_base_pattern(args.width, args.height, args.title)
    state = ServerState(base_fb, args.width, args.height)
    print(f"Framebuffer ready ({len(base_fb):,} bytes)")

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((args.bind, args.port))
    srv.listen(5)
    srv.settimeout(1.0)

    auth = "password-protected" if args.password else "no authentication"
    print(f"Listening on {args.bind}:{args.port} ({auth})")
    print(f"Connect with:  vncviewer localhost:{args.port}")
    print("Ctrl+C to stop\n")

    try:
        while True:
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=_handle_client,
                             args=(conn, addr, state, args.password),
                             daemon=True).start()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
