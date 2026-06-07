"""
VNC RFB 3.8 client — connects to a VNC server and maintains a local framebuffer.
Thread-safe for concurrent reads and input sends. Supports automatic reconnection.
"""

import os
import socket
import struct
import threading
import time
import zlib
from io import BytesIO

try:
    from PIL import Image
except ImportError:
    Image = None

# ── RFB protocol constants ──────────────────────────────────────────

RFB_VERSION = b"RFB 003.008\n"

SEC_NONE = 1
SEC_VNC_AUTH = 2

ENC_RAW = 0
ENC_ZLIB = 6
ENC_EXT_DESKTOP_SIZE = -308

MSG_SET_PIXEL_FORMAT = 0
MSG_SET_ENCODINGS = 2
MSG_FB_UPDATE_REQUEST = 3
MSG_KEY_EVENT = 4
MSG_POINTER_EVENT = 5
MSG_CLIENT_CUT_TEXT = 6

MSG_FB_UPDATE = 0
MSG_SET_COLOUR_MAP = 1
MSG_BELL = 2
MSG_SERVER_CUT_TEXT = 3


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


def _vnc_des_encrypt(password, challenge):
    key = password.encode("latin-1")[:8].ljust(8, b"\x00")
    key = bytes(_reverse_bits(b) for b in key)
    return (_des_encrypt_block(key, challenge[:8])
            + _des_encrypt_block(key, challenge[8:16]))


# ── VNC Client ──────────────────────────────────────────────────────

STATUS_CONNECTED = "connected"
STATUS_RECONNECTING = "reconnecting"
STATUS_DISCONNECTED = "disconnected"


class VNCClient:
    def __init__(self):
        self._sock = None
        self.width = 0
        self.height = 0
        self.server_name = ""
        self._fb = None
        self._fb_lock = threading.RLock()
        self._send_lock = threading.Lock()
        self._jpeg_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._version = 0
        self._zlib_decomp = None
        self._bpp = 4

        self._jpeg_cache = None
        self._jpeg_ver = -1
        self._jpeg_quality = -1

        # Connection params (stored for reconnect)
        self._host = None
        self._port = 5900
        self._password = None
        self._timeout = 10

        # Retry
        self._retry = False
        self._retry_interval = 5
        self._stop = threading.Event()

        # Status
        self._status = STATUS_DISCONNECTED
        self.on_status_change = None

    @property
    def status(self):
        return self._status

    @property
    def connected(self):
        return self._status == STATUS_CONNECTED

    @property
    def alive(self):
        return self._status in (STATUS_CONNECTED, STATUS_RECONNECTING)

    @property
    def version(self):
        return self._version

    def _set_status(self, new_status):
        with self._state_lock:
            if self._status == new_status:
                return
            self._status = new_status
        cb = self.on_status_change
        if cb:
            try:
                cb(new_status)
            except Exception:
                pass

    # ── connect / disconnect ────────────────────────────────────────

    def connect(self, host, port=5900, password=None, timeout=10,
                retry=False, retry_interval=5):
        self._host = host
        self._port = port
        self._password = password
        self._timeout = timeout
        self._retry = retry
        self._retry_interval = retry_interval
        self._stop.clear()
        self._do_connect()

    def start_with_retry(self, host, port=5900, password=None, timeout=10,
                         retry_interval=5):
        """Begin connecting in the background; never raises on initial failure.

        The client immediately enters RECONNECTING state and a worker thread
        keeps attempting to connect until it succeeds or `disconnect()` is
        called. Suitable for predefined servers that should appear in the
        session list even when offline.
        """
        self._host = host
        self._port = port
        self._password = password
        self._timeout = timeout
        self._retry = True
        self._retry_interval = retry_interval
        self._stop.clear()
        self._set_status(STATUS_RECONNECTING)
        threading.Thread(target=self._initial_retry_loop, daemon=True).start()

    def _initial_retry_loop(self):
        while not self._stop.is_set():
            try:
                self._do_connect()
                return
            except Exception:
                pass
            self._stop.wait(self._retry_interval)
        self._set_status(STATUS_DISCONNECTED)

    def _do_connect(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(self._timeout)
        sock.connect((self._host, self._port))
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(None)
        self._sock = sock

        self._recv(12)
        self._sock.sendall(RFB_VERSION)

        n_types = self._recv(1)[0]
        if n_types == 0:
            msg_len = struct.unpack("!I", self._recv(4))[0]
            reason = self._recv(msg_len).decode(errors="replace")
            raise ConnectionError(f"Server refused: {reason}")

        sec_types = list(self._recv(n_types))

        if self._password and SEC_VNC_AUTH in sec_types:
            self._sock.sendall(bytes([SEC_VNC_AUTH]))
            challenge = self._recv(16)
            self._sock.sendall(_vnc_des_encrypt(self._password, challenge))
        elif SEC_NONE in sec_types:
            self._sock.sendall(bytes([SEC_NONE]))
        elif self._password is None and SEC_VNC_AUTH in sec_types:
            raise ConnectionError("Server requires a password")
        else:
            raise ConnectionError(f"No supported security type in {sec_types}")

        result = struct.unpack("!I", self._recv(4))[0]
        if result != 0:
            try:
                n = struct.unpack("!I", self._recv(4))[0]
                reason = self._recv(n).decode(errors="replace")
            except Exception:
                reason = "unknown"
            raise ConnectionError(f"Auth failed: {reason}")

        self._sock.sendall(bytes([1]))

        w, h = struct.unpack("!HH", self._recv(4))
        self._recv(16)
        name_len = struct.unpack("!I", self._recv(4))[0]
        self.server_name = self._recv(name_len).decode(errors="replace")

        pf = struct.pack("!BBBBHHHBBBxxx",
                         32, 24, 0, 1, 255, 255, 255, 0, 8, 16)
        self._sock.sendall(struct.pack("!Bxxx", MSG_SET_PIXEL_FORMAT) + pf)

        encodings = [ENC_ZLIB, ENC_RAW, ENC_EXT_DESKTOP_SIZE]
        msg = struct.pack("!BxH", MSG_SET_ENCODINGS, len(encodings))
        for enc in encodings:
            msg += struct.pack("!i", enc)
        self._sock.sendall(msg)

        self._zlib_decomp = None

        if w != self.width or h != self.height or self._fb is None:
            self.width = w
            self.height = h
            with self._fb_lock:
                self._fb = bytearray(w * h * self._bpp)

        self._set_status(STATUS_CONNECTED)

        threading.Thread(target=self._recv_loop, daemon=True).start()
        threading.Thread(target=self._request_loop, daemon=True).start()

    def disconnect(self):
        self._retry = False
        self._stop.set()
        self._close_socket()
        self._set_status(STATUS_DISCONNECTED)

    def _close_socket(self):
        sock = self._sock
        self._sock = None
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    # ── connection-lost handler ─────────────────────────────────────

    def _on_connection_lost(self):
        with self._state_lock:
            if self._status != STATUS_CONNECTED:
                return
            self._close_socket()
            if not self._stop.is_set() and self._retry:
                self._status = STATUS_RECONNECTING
                start_retry = True
            else:
                self._status = STATUS_DISCONNECTED
                start_retry = False

        cb = self.on_status_change
        if cb:
            try:
                cb(self._status)
            except Exception:
                pass

        if start_retry:
            threading.Thread(target=self._retry_loop, daemon=True).start()

    def _retry_loop(self):
        while not self._stop.is_set():
            self._stop.wait(self._retry_interval)
            if self._stop.is_set():
                break
            try:
                self._do_connect()
                return
            except Exception:
                pass
        self._set_status(STATUS_DISCONNECTED)

    # ── input ───────────────────────────────────────────────────────

    def send_key(self, keysym, down=True):
        if not self.connected:
            return
        msg = struct.pack("!BBxxI", MSG_KEY_EVENT, 1 if down else 0, keysym)
        with self._send_lock:
            try:
                self._sock.sendall(msg)
            except (OSError, AttributeError):
                self._on_connection_lost()

    def send_pointer(self, x, y, buttons=0):
        if not self.connected:
            return
        x = max(0, min(x, self.width - 1))
        y = max(0, min(y, self.height - 1))
        msg = struct.pack("!BBHH", MSG_POINTER_EVENT, buttons, x, y)
        with self._send_lock:
            try:
                self._sock.sendall(msg)
            except (OSError, AttributeError):
                self._on_connection_lost()

    # ── framebuffer access ──────────────────────────────────────────

    def get_image(self):
        if Image is None:
            raise RuntimeError("Pillow required: pip install Pillow")
        with self._fb_lock:
            data = bytes(self._fb)
            ver = self._version
        img = Image.frombuffer("RGB", (self.width, self.height),
                               data, "raw", "RGBX", 0, 1)
        return img, ver

    def get_jpeg(self, quality=75):
        ver = self._version
        if (self._jpeg_cache is not None
                and self._jpeg_ver == ver
                and self._jpeg_quality == quality):
            return self._jpeg_cache, ver

        with self._jpeg_lock:
            ver = self._version
            if (self._jpeg_cache is not None
                    and self._jpeg_ver == ver
                    and self._jpeg_quality == quality):
                return self._jpeg_cache, ver

            img, ver = self.get_image()
            buf = BytesIO()
            img.save(buf, format="JPEG", quality=quality)
            jpeg_bytes = buf.getvalue()

            self._jpeg_cache = jpeg_bytes
            self._jpeg_ver = ver
            self._jpeg_quality = quality
            return jpeg_bytes, ver

    def get_png(self):
        img, ver = self.get_image()
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), ver

    # ── internal network ────────────────────────────────────────────

    def _recv(self, n):
        buf = b""
        sock = self._sock
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Server disconnected")
            buf += chunk
        return buf

    def _recv_loop(self):
        try:
            while self.connected:
                msg_type = self._recv(1)[0]
                if msg_type == MSG_FB_UPDATE:
                    self._handle_fb_update()
                elif msg_type == MSG_SET_COLOUR_MAP:
                    self._recv(3)
                    n = struct.unpack("!H", self._recv(2))[0]
                    self._recv(n * 6)
                elif msg_type == MSG_BELL:
                    pass
                elif msg_type == MSG_SERVER_CUT_TEXT:
                    self._recv(3)
                    length = struct.unpack("!I", self._recv(4))[0]
                    self._recv(length)
        except (ConnectionError, OSError):
            pass
        finally:
            self._on_connection_lost()

    def _handle_fb_update(self):
        self._recv(1)
        n_rects = struct.unpack("!H", self._recv(2))[0]
        for _ in range(n_rects):
            x, y, w, h, enc = struct.unpack("!HHHHi", self._recv(12))
            if enc == ENC_RAW:
                data = self._recv(w * h * self._bpp)
                self._blit(x, y, w, h, data)
            elif enc == ENC_ZLIB:
                length = struct.unpack("!I", self._recv(4))[0]
                compressed = self._recv(length)
                if self._zlib_decomp is None:
                    self._zlib_decomp = zlib.decompressobj()
                data = self._zlib_decomp.decompress(compressed)
                self._blit(x, y, w, h, data)
            elif enc == ENC_EXT_DESKTOP_SIZE:
                # Rect payload: U8 screen-count, U8[3] pad, then N*16-byte
                # per-screen records (id, x, y, w, h, flags). We don't track
                # multi-monitor layout, so discard the screen list and adopt
                # the new desktop dimensions from the rect header. The rect's
                # x field is a status code; non-zero is only meaningful as a
                # reply to a client SetDesktopSize (we never send one).
                n_screens = self._recv(1)[0]
                self._recv(3)
                if n_screens:
                    self._recv(n_screens * 16)
                if w > 0 and h > 0:
                    self._handle_resize(w, h)

    def _blit(self, x, y, w, h, data):
        stride = self.width * self._bpp
        row_bytes = w * self._bpp
        with self._fb_lock:
            for row in range(h):
                src = row * row_bytes
                dst = (y + row) * stride + x * self._bpp
                self._fb[dst:dst + row_bytes] = data[src:src + row_bytes]
            self._version += 1
            self._jpeg_cache = None

    def _handle_resize(self, w, h):
        with self._fb_lock:
            if w == self.width and h == self.height and self._fb is not None:
                return
            self.width = w
            self.height = h
            self._fb = bytearray(w * h * self._bpp)
            self._version += 1
            self._jpeg_cache = None
        # Ask for a full repaint at the new size; the periodic request loop
        # will resume sending incrementals after this.
        try:
            self._send_update_request(incremental=False)
        except (OSError, AttributeError):
            pass

    def _request_loop(self):
        try:
            self._send_update_request(incremental=False)
            time.sleep(0.05)
            while self.connected and not self._stop.is_set():
                self._send_update_request(incremental=True)
                time.sleep(0.033)
        except (ConnectionError, OSError):
            self._on_connection_lost()

    def _send_update_request(self, incremental=True):
        msg = struct.pack("!BBHHHH", MSG_FB_UPDATE_REQUEST,
                          1 if incremental else 0,
                          0, 0, self.width, self.height)
        with self._send_lock:
            self._sock.sendall(msg)
