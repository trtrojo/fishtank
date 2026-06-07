/**
 * VNCViewer — embeddable VNC viewer component.
 *
 * Pure viewer: connects to an existing session by id, renders frames,
 * proxies keyboard/mouse, and exposes helper methods for shortcuts the
 * browser would otherwise intercept (Ctrl+Alt+Del, Win, Alt+Tab, …).
 *
 * It does NOT create sessions. Use the proxy's REST API to create one
 * first (or use a predefined session from the YAML config), then pass
 * the resulting id here.
 *
 * Usage:
 *   const viewer = new VNCViewer('#container', {
 *     server:        'http://bar.local:8080',
 *     sessionId:     'workstation',     // required
 *     embedPassword: 'shared-secret',   // if VNC_PROXY_EMBED_PASSWORD is set
 *   });
 *
 *   viewer.on('meta',    (info)  => console.log('name', info.name));
 *   viewer.on('connect', ()      => console.log('connected'));
 *   viewer.on('status',  (s)     => console.log('status', s));
 *   viewer.sendCtrlAltDel();
 *   viewer.destroy();
 */
;(function (global) {
  'use strict';

  // ── Keysym tables ────────────────────────────────────────────────

  // DOM `KeyboardEvent.code`/`.key` → X11 keysym, for live keyboard input.
  const KEYSYM = {
    Backspace: 0xFF08, Tab: 0xFF09, Enter: 0xFF0D, Escape: 0xFF1B,
    Delete: 0xFFFF, Home: 0xFF50, End: 0xFF57, Insert: 0xFF63,
    ArrowLeft: 0xFF51, ArrowUp: 0xFF52, ArrowRight: 0xFF53, ArrowDown: 0xFF54,
    PageUp: 0xFF55, PageDown: 0xFF56,
    ShiftLeft: 0xFFE1, ShiftRight: 0xFFE2,
    ControlLeft: 0xFFE3, ControlRight: 0xFFE4,
    AltLeft: 0xFFE9, AltRight: 0xFFEA,
    MetaLeft: 0xFFEB, MetaRight: 0xFFEC,
    CapsLock: 0xFFE5, NumLock: 0xFFE6, ScrollLock: 0xFF14,
    F1: 0xFFBE, F2: 0xFFBF, F3: 0xFFC0, F4: 0xFFC1,
    F5: 0xFFC2, F6: 0xFFC3, F7: 0xFFC4, F8: 0xFFC5,
    F9: 0xFFC6, F10: 0xFFC7, F11: 0xFFC8, F12: 0xFFC9,
  };

  // Friendly names accepted by sendKeyCombo() / sendKeyTap().
  const KEY_ALIAS = {
    Ctrl: 0xFFE3, Control: 0xFFE3, ControlLeft: 0xFFE3, ControlRight: 0xFFE4,
    Alt: 0xFFE9, AltLeft: 0xFFE9, AltRight: 0xFFEA,
    Shift: 0xFFE1, ShiftLeft: 0xFFE1, ShiftRight: 0xFFE2,
    Win: 0xFFEB, Super: 0xFFEB, Meta: 0xFFEB,
    MetaLeft: 0xFFEB, MetaRight: 0xFFEC,
    Backspace: 0xFF08, Tab: 0xFF09, Enter: 0xFF0D, Return: 0xFF0D,
    Escape: 0xFF1B, Esc: 0xFF1B,
    Delete: 0xFFFF, Del: 0xFFFF,
    Home: 0xFF50, End: 0xFF57, Insert: 0xFF63,
    PageUp: 0xFF55, PageDown: 0xFF56,
    ArrowLeft: 0xFF51, ArrowUp: 0xFF52, ArrowRight: 0xFF53, ArrowDown: 0xFF54,
    CapsLock: 0xFFE5, NumLock: 0xFFE6, ScrollLock: 0xFF14,
    Space: 0x0020,
    F1: 0xFFBE, F2: 0xFFBF, F3: 0xFFC0, F4: 0xFFC1,
    F5: 0xFFC2, F6: 0xFFC3, F7: 0xFFC4, F8: 0xFFC5,
    F9: 0xFFC6, F10: 0xFFC7, F11: 0xFFC8, F12: 0xFFC9,
  };

  function nameToKeysym(name) {
    if (typeof name === 'number') return name;
    if (KEY_ALIAS[name] !== undefined) return KEY_ALIAS[name];
    if (typeof name === 'string' && name.length === 1) {
      return name.charCodeAt(0);
    }
    throw new Error(`VNCViewer: unknown key name "${name}"`);
  }

  function keyToKeysym(e) {
    if (KEYSYM[e.code]) return KEYSYM[e.code];
    if (KEYSYM[e.key])  return KEYSYM[e.key];
    if (e.key.length === 1) return e.key.charCodeAt(0);
    return null;
  }

  // DOM `MouseEvent.buttons` bitmask → VNC button bitmask.
  function domButtonsToVnc(b) {
    let m = 0;
    if (b & 1) m |= 1;   // left
    if (b & 4) m |= 2;   // middle
    if (b & 2) m |= 4;   // right
    return m;
  }

  // ── Built-in toolbar styles ──────────────────────────────────────
  // Two stacked rows above the canvas — same layout as the main page:
  //   row 1: session name
  //   row 2: action buttons (Ctrl+Alt+Del, Win, Alt+Tab)

  // Note: no font-family — the name row inherits whichever family the host
  // page uses. The main page's body sets 'Segoe UI', system-ui, … and we
  // want the embed to follow the same inheritance instead of locking to
  // a single fallback.
  const NAME_ROW_CSS =
    'padding:6px 14px;background:#12121f;border-bottom:1px solid #1a1a2c;' +
    'font-weight:600;font-size:13px;line-height:1.3;color:#8eb8ff;' +
    'flex-shrink:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;' +
    'user-select:none;';

  const BTN_ROW_CSS =
    'display:flex;align-items:center;gap:6px;' +
    'padding:5px 14px;background:#12121f;' +
    'border-bottom:1px solid #252538;flex-shrink:0;user-select:none;';

  const TOOLBAR_BTN_CSS =
    'font-family:ui-monospace,SFMono-Regular,Menlo,monospace;' +
    'font-size:11px;padding:3px 10px;' +
    'background:#1a1a2c;color:#b0b0c0;border:1px solid #2a2a40;' +
    'border-radius:3px;cursor:pointer;white-space:nowrap;outline:none;';

  // ── VNCViewer ────────────────────────────────────────────────────

  class VNCViewer {
    constructor(container, options) {
      if (typeof container === 'string') {
        container = document.querySelector(container);
      }
      if (!container) throw new Error('VNCViewer: container element not found');

      this._container = container;
      this._opts = Object.assign({
        server:        location.origin,
        sessionId:     null,            // required
        basePath:      null,            // full path override, e.g. /api/projects/<slug>/goldens/<gid>/console
        embedPassword: null,            // proxy embed password
        apiKey:        null,            // alias for embedPassword
        fitContainer:  true,
        autoConnect:   true,
        viewOnly:      false,
        reconnect:     true,
        reconnectMs:   3000,
        toolbar:       true,            // render the built-in control strip
      }, options || {});

      this._credential = this._opts.embedPassword || this._opts.apiKey || null;

      this._ws = null;
      this._connected = false;
      this._serverStatus = 'disconnected';
      this._sessionId = this._opts.sessionId;
      this._sessionName = null;
      this._sessionInfo = null;
      this._vncWidth = 0;
      this._vncHeight = 0;
      this._lastButtons = 0;
      this._focused = false;
      this._destroyed = false;
      this._reconnectTimer = null;
      this._listeners = {};
      this._frameCount = 0;
      this._fpsValue = 0;
      this._fpsTimer = null;

      this._buildDOM();
      this._bindInputEvents();
      this._startFpsCounter();

      if (this._opts.autoConnect && (this._sessionId || this._opts.basePath)) {
        this.connect();
      }
    }

    // ── DOM ────────────────────────────────────────────────────────

    _buildToolbar() {
      const nameRow = document.createElement('div');
      nameRow.style.cssText = NAME_ROW_CSS;
      nameRow.textContent = this._sessionId || '';

      const btnRow = document.createElement('div');
      btnRow.style.cssText = BTN_ROW_CSS;

      const makeBtn = (label, onClick) => {
        const btn = document.createElement('button');
        btn.style.cssText = TOOLBAR_BTN_CSS;
        btn.textContent = label;

        const setStyle = (bg, fg, bc) => {
          btn.style.background = bg;
          btn.style.color = fg;
          btn.style.borderColor = bc;
        };
        const release = () => {
          if (btn.matches(':hover')) setStyle('#232338', '#fff', '#3a3a55');
          else                       setStyle('#1a1a2c', '#b0b0c0', '#2a2a40');
        };

        // mousedown swallow keeps canvas focus instead of stealing it
        btn.addEventListener('mousedown', (e) => {
          e.preventDefault();
          setStyle('#2a4a6a', '#fff', '#4488cc');   // :active blue pulse
        });
        btn.addEventListener('mouseup',    release);
        btn.addEventListener('mouseleave', release);
        btn.addEventListener('blur',       release);
        btn.addEventListener('mouseenter', () => setStyle('#232338', '#fff', '#3a3a55'));
        btn.addEventListener('click', (e) => {
          e.preventDefault();
          onClick();
          this._canvas.focus();
        });

        btnRow.appendChild(btn);
        return btn;
      };

      makeBtn('Ctrl+Alt+Del', () => this.sendCtrlAltDel());
      makeBtn('Win',          () => this.sendWin());
      makeBtn('Alt+Tab',      () => this.sendAltTab());

      this._toolbarNameRow = nameRow;
      this._toolbarBtnRow = btnRow;
      this._toolbarName = nameRow;

      // Keep the name in sync with whatever metadata arrives.
      this.on('meta', (info) => {
        nameRow.textContent = info.name || this._sessionId || '';
      });
    }

    _buildDOM() {
      const wrap = document.createElement('div');
      wrap.style.cssText =
        'position:relative;width:100%;height:100%;overflow:hidden;background:#000;' +
        'display:flex;flex-direction:column;' +
        // Sensible default font for the name row / overlay text on embeds
        // where the host page hasn't set anything. The buttons override
        // this to monospace, the canvas doesn't render text at all.
        "font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;";

      if (this._opts.toolbar) {
        this._buildToolbar();
        wrap.appendChild(this._toolbarNameRow);
        wrap.appendChild(this._toolbarBtnRow);
      }

      const canvasArea = document.createElement('div');
      canvasArea.style.cssText = 'position:relative;flex:1;min-height:0;';

      const canvas = document.createElement('canvas');
      canvas.tabIndex = 0;
      canvas.style.cssText =
        'position:absolute;display:block;cursor:crosshair;outline:none;' +
        'image-rendering:auto;';
      canvas.width = 320;
      canvas.height = 240;

      const overlay = document.createElement('div');
      overlay.style.cssText =
        'position:absolute;inset:0;display:flex;align-items:center;' +
        'justify-content:center;color:#888;font:13px/1.5 system-ui,sans-serif;' +
        'text-align:center;pointer-events:none;transition:opacity .2s;';
      overlay.textContent = 'Connecting…';

      const focusHint = document.createElement('div');
      focusHint.style.cssText =
        'position:absolute;bottom:6px;left:50%;transform:translateX(-50%);' +
        'color:#666;font:11px system-ui,sans-serif;pointer-events:none;' +
        'opacity:0;transition:opacity .3s;white-space:nowrap;';
      focusHint.textContent = 'Click to enable keyboard input';

      canvasArea.appendChild(canvas);
      canvasArea.appendChild(overlay);
      canvasArea.appendChild(focusHint);
      wrap.appendChild(canvasArea);
      this._container.appendChild(wrap);

      this._wrap = wrap;
      this._canvasArea = canvasArea;
      this._canvas = canvas;
      this._ctx = canvas.getContext('2d');
      this._overlay = overlay;
      this._focusHint = focusHint;

      this._resizeObs = new ResizeObserver(() => this._updateLayout());
      this._resizeObs.observe(canvasArea);
    }

    _updateLayout() {
      if (!this._vncWidth || !this._vncHeight) return;
      const cw = this._canvasArea.clientWidth;
      const ch = this._canvasArea.clientHeight;
      if (cw <= 0 || ch <= 0) return;

      const vncAspect = this._vncWidth / this._vncHeight;
      const boxAspect = cw / ch;
      let dw, dh;

      if (this._opts.fitContainer) {
        if (vncAspect > boxAspect) {
          dw = cw;
          dh = cw / vncAspect;
        } else {
          dh = ch;
          dw = ch * vncAspect;
        }
      } else {
        dw = Math.min(this._vncWidth, cw);
        dh = Math.min(this._vncHeight, ch);
      }

      const s = this._canvas.style;
      s.width  = Math.round(dw) + 'px';
      s.height = Math.round(dh) + 'px';
      s.left   = Math.round((cw - dw) / 2) + 'px';
      s.top    = Math.round((ch - dh) / 2) + 'px';
    }

    _showOverlay(msg) {
      this._overlay.textContent = msg || '';
      this._overlay.style.opacity = msg ? '1' : '0';
    }

    // ── Input events ───────────────────────────────────────────────

    _bindInputEvents() {
      const c = this._canvas;

      c.addEventListener('focus', () => {
        this._focused = true;
        this._focusHint.style.opacity = '0';
        c.style.outline = '1px solid #4488cc';
      });
      c.addEventListener('blur', () => {
        this._focused = false;
        if (this._connected && !this._opts.viewOnly) {
          this._focusHint.style.opacity = '1';
        }
        c.style.outline = 'none';
      });

      if (this._opts.viewOnly) return;

      c.addEventListener('keydown', (e) => {
        e.preventDefault();
        const ks = keyToKeysym(e);
        if (ks !== null) this._wsSend({ type: 'key', keysym: ks, down: true });
      });
      c.addEventListener('keyup', (e) => {
        e.preventDefault();
        const ks = keyToKeysym(e);
        if (ks !== null) this._wsSend({ type: 'key', keysym: ks, down: false });
      });
      c.addEventListener('mousemove', (e) => {
        const p = this._mousePos(e);
        const b = domButtonsToVnc(e.buttons);
        this._wsSend({ type: 'mouse', x: p.x, y: p.y, buttons: b });
        this._lastButtons = b;
      });
      c.addEventListener('mousedown', (e) => {
        e.preventDefault();
        c.focus();
        const p = this._mousePos(e);
        const b = domButtonsToVnc(e.buttons);
        this._wsSend({ type: 'mouse', x: p.x, y: p.y, buttons: b });
        this._lastButtons = b;
      });
      c.addEventListener('mouseup', (e) => {
        e.preventDefault();
        const p = this._mousePos(e);
        const b = domButtonsToVnc(e.buttons);
        this._wsSend({ type: 'mouse', x: p.x, y: p.y, buttons: b });
        this._lastButtons = b;
      });
      c.addEventListener('wheel', (e) => {
        e.preventDefault();
        const p = this._mousePos(e);
        const btn = e.deltaY < 0 ? 8 : 16;
        this._wsSend({ type: 'mouse', x: p.x, y: p.y, buttons: this._lastButtons | btn });
        setTimeout(() => {
          this._wsSend({ type: 'mouse', x: p.x, y: p.y, buttons: this._lastButtons });
        }, 50);
      }, { passive: false });
      c.addEventListener('contextmenu', (e) => e.preventDefault());
    }

    _mousePos(e) {
      const rect = this._canvas.getBoundingClientRect();
      const sx = this._canvas.width / rect.width;
      const sy = this._canvas.height / rect.height;
      return {
        x: Math.max(0, Math.min(this._canvas.width  - 1, Math.floor((e.clientX - rect.left) * sx))),
        y: Math.max(0, Math.min(this._canvas.height - 1, Math.floor((e.clientY - rect.top)  * sy))),
      };
    }

    // ── FPS ────────────────────────────────────────────────────────

    _startFpsCounter() {
      this._fpsTimer = setInterval(() => {
        this._fpsValue = Math.round(this._frameCount / 2);
        this._frameCount = 0;
        this._emit('fps', this._fpsValue);
      }, 2000);
    }

    // ── Connection ─────────────────────────────────────────────────

    async connect(sessionId) {
      if (this._destroyed) throw new Error('destroyed');
      if (sessionId) this._sessionId = sessionId;
      if (!this._sessionId && !this._opts.basePath) throw new Error('VNCViewer: sessionId or basePath required');

      this._showOverlay('Connecting…');
      try {
        const info = await this._fetchMeta();
        if (this._destroyed) return info;
        this._connectWs();
        return info;
      } catch (err) {
        this._showOverlay(err.message || 'Failed to load session');
        this._emit('error', err);
        throw err;
      }
    }

    async _fetchMeta() {
      const path = this._opts.basePath
        || ('/sessions/' + encodeURIComponent(this._sessionId));
      const url = this._opts.server + path;
      const headers = {};
      if (this._credential) headers['X-API-Key'] = this._credential;

      const r = await fetch(url, { headers });
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        throw new Error(body.detail || `HTTP ${r.status}`);
      }
      const info = await r.json();
      this._sessionInfo = info;
      this._sessionName = info.name;
      this._serverStatus = info.status;
      if (info.width && info.height) {
        this._vncWidth = info.width;
        this._vncHeight = info.height;
      }
      this._emit('meta', info);
      return info;
    }

    _connectWs() {
      if (this._ws) { this._ws.close(); this._ws = null; }

      // Derive ws/wss from the *proxy's* URL, not the host page's, so
      // mixed-scheme cross-origin embeds still work.
      let wsScheme = 'ws:';
      let wsHost = location.host;
      try {
        const u = new URL(this._opts.server);
        wsScheme = u.protocol === 'https:' ? 'wss:' : 'ws:';
        wsHost = u.host;
      } catch (_) { /* fall back to ws:// + page host */ }

      const wsPath = this._opts.basePath
        ? this._opts.basePath + '/ws'
        : '/sessions/' + encodeURIComponent(this._sessionId) + '/ws';
      let wsUrl = wsScheme + '//' + wsHost + wsPath;
      if (this._credential) {
        wsUrl += '?api_key=' + encodeURIComponent(this._credential);
      }

      const ws = new WebSocket(wsUrl);
      ws.binaryType = 'blob';
      this._ws = ws;

      ws.onopen = () => {
        this._connected = true;
        this._showOverlay(null);
        if (!this._opts.viewOnly) {
          this._focusHint.style.opacity = this._focused ? '0' : '1';
        }
        this._emit('connect');
      };

      ws.onmessage = (e) => {
        if (typeof e.data === 'string') {
          try {
            const msg = JSON.parse(e.data);
            if (msg.type === 'status') {
              this._serverStatus = msg.status;
              this._emit('status', msg.status);
              // As long as the WS is alive, the server is pushing frames
              // (real ones when connected, the synthesised "Connection
              // lost — Reconnecting…" interstitial otherwise). The HTML
              // overlay would just duplicate the text baked into the
              // image, so leave the canvas to do the talking.
              this._showOverlay(null);
            }
          } catch (_) { /* ignore malformed text frames */ }
          return;
        }
        if (e.data instanceof Blob) {
          this._drawFrame(e.data);
        }
      };

      ws.onclose = (ev) => {
        const wasConnected = this._connected;
        this._connected = false;
        this._focusHint.style.opacity = '0';
        if (wasConnected) this._emit('disconnect', ev.code, ev.reason);

        if (!this._destroyed && this._opts.reconnect && wasConnected) {
          this._showOverlay('Reconnecting…');
          this._reconnectTimer = setTimeout(() => {
            if (!this._destroyed) this._connectWs();
          }, this._opts.reconnectMs);
        } else if (!this._destroyed) {
          this._showOverlay('Disconnected');
        }
      };

      ws.onerror = () => {
        this._emit('error', new Error('WebSocket error'));
      };
    }

    async _drawFrame(blob) {
      const bmp = await createImageBitmap(blob);
      if (bmp.width !== this._canvas.width || bmp.height !== this._canvas.height) {
        this._canvas.width  = bmp.width;
        this._canvas.height = bmp.height;
        this._vncWidth  = bmp.width;
        this._vncHeight = bmp.height;
        this._updateLayout();
        this._emit('resize', bmp.width, bmp.height);
      }
      this._ctx.drawImage(bmp, 0, 0);
      bmp.close();
      this._frameCount++;
      this._emit('frame');
    }

    disconnect() {
      clearTimeout(this._reconnectTimer);
      this._opts.reconnect = false;
      if (this._ws) { this._ws.close(); this._ws = null; }
      this._connected = false;
      this._showOverlay('Disconnected');
    }

    // ── Public input methods ───────────────────────────────────────

    sendKey(keysym, down) {
      this._wsSend({ type: 'key', keysym, down: down !== false });
    }

    sendKeyTap(name) {
      const ks = nameToKeysym(name);
      this._wsSend({ type: 'key', keysym: ks, down: true });
      this._wsSend({ type: 'key', keysym: ks, down: false });
    }

    /**
     * Press a combination, then release in reverse order.
     * Accepts friendly names: 'Ctrl', 'Alt', 'Shift', 'Win'/'Super'/'Meta',
     * 'Delete', 'Tab', 'Escape', 'F1'..'F12', arrows, or single characters.
     * Example: viewer.sendKeyCombo(['Ctrl', 'Alt', 'T']);
     */
    sendKeyCombo(names) {
      const keysyms = names.map(nameToKeysym);
      for (const k of keysyms) {
        this._wsSend({ type: 'key', keysym: k, down: true });
      }
      for (let j = keysyms.length - 1; j >= 0; j--) {
        this._wsSend({ type: 'key', keysym: keysyms[j], down: false });
      }
    }

    sendCtrlAltDel() { this.sendKeyCombo(['Ctrl', 'Alt', 'Delete']); }
    sendWin()        { this.sendKeyTap('Win'); }
    sendSuper()      { this.sendKeyTap('Win'); }
    sendAltTab()     { this.sendKeyCombo(['Alt', 'Tab']); }

    sendText(text) {
      for (let i = 0; i < text.length; i++) {
        const ks = text.charCodeAt(i);
        this._wsSend({ type: 'key', keysym: ks, down: true });
        this._wsSend({ type: 'key', keysym: ks, down: false });
      }
    }

    sendClick(x, y, button) {
      const mask = button === 'right' ? 4 : button === 'middle' ? 2 : 1;
      this._wsSend({ type: 'mouse', x, y, buttons: 0 });
      this._wsSend({ type: 'mouse', x, y, buttons: mask });
      setTimeout(() => {
        this._wsSend({ type: 'mouse', x, y, buttons: 0 });
      }, 50);
    }

    sendPointer(x, y, buttons) {
      this._wsSend({ type: 'mouse', x, y, buttons: buttons || 0 });
    }

    focus() { this._canvas.focus(); }

    screenshot(format = 'image/jpeg') {
      return new Promise((resolve) => this._canvas.toBlob(resolve, format));
    }

    // ── WebSocket send helper ──────────────────────────────────────

    _wsSend(obj) {
      if (this._ws && this._ws.readyState === WebSocket.OPEN) {
        this._ws.send(JSON.stringify(obj));
      }
    }

    // ── Event emitter ──────────────────────────────────────────────

    on(evt, fn) {
      (this._listeners[evt] || (this._listeners[evt] = [])).push(fn);
      return this;
    }

    off(evt, fn) {
      const arr = this._listeners[evt];
      if (!arr) return this;
      if (!fn) { this._listeners[evt] = []; return this; }
      this._listeners[evt] = arr.filter((f) => f !== fn);
      return this;
    }

    _emit(evt, ...args) {
      (this._listeners[evt] || []).forEach((fn) => fn.apply(null, args));
    }

    // ── Properties ─────────────────────────────────────────────────

    get connected()    { return this._connected; }
    get serverStatus() { return this._serverStatus; }
    get width()        { return this._vncWidth; }
    get height()       { return this._vncHeight; }
    get sessionId()    { return this._sessionId; }
    get sessionName()  { return this._sessionName; }
    get sessionInfo()  { return this._sessionInfo; }
    get fps()          { return this._fpsValue; }
    get canvas()       { return this._canvas; }

    // ── Cleanup ────────────────────────────────────────────────────

    destroy() {
      this._destroyed = true;
      clearTimeout(this._reconnectTimer);
      clearInterval(this._fpsTimer);
      if (this._resizeObs) this._resizeObs.disconnect();
      if (this._ws) { this._ws.close(); this._ws = null; }
      if (this._wrap && this._wrap.parentNode) {
        this._wrap.parentNode.removeChild(this._wrap);
      }
      this._listeners = {};
    }
  }

  // ── Export ───────────────────────────────────────────────────────

  global.VNCViewer = VNCViewer;

})(typeof window !== 'undefined' ? window : this);
