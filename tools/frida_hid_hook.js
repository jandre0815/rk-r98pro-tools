// SPDX-License-Identifier: GPL-2.0-or-later
// Frida script: logs the HID traffic of a Windows application (feature/output reports, ReadFile/WriteFile)
// for devices with USB VID 0x258A. Observer only: calls go through unchanged.
// Usage: frida -p <PID> -l frida_hid_hook.js
const handles = new Map();          // handle -> device path (only HID paths)
const hooked = new Set();

function hex(ptr, len) {
  if (ptr.isNull() || len <= 0) return '';
  const b = new Uint8Array(ptr.readByteArray(Math.min(len, 2048)));
  return Array.from(b, x => x.toString(16).padStart(2, '0')).join(' ');
}
const notHid = new Set();
let getAttrs = null;
function probe(h) {
  // For handles opened before we attached: ask hid.dll whether this handle is the keyboard (VID 0x258A).
  const k = h.toString();
  if (notHid.has(k)) return null;
  if (!getAttrs) {
    const m = Process.findModuleByName('hid.dll');
    const f = m && m.findExportByName('HidD_GetAttributes');
    if (!f) return null;
    getAttrs = new NativeFunction(f, 'int', ['pointer', 'pointer']);
  }
  const a = Memory.alloc(12);
  a.writeU32(12);
  if (getAttrs(h, a) && a.add(4).readU16() === 0x258a) {
    const p = `late-attach pid_${a.add(6).readU16().toString(16).padStart(4, '0')} handle=${k}`;
    handles.set(k, p);
    send({ t: 'open', h: k, path: p });
    return p;
  }
  notHid.add(k);
  return null;
}
function tag(h) {
  const p = handles.get(h.toString()) || probe(h);
  if (!p) return null;
  const m = p.match(/pid_([0-9a-f]{4})(?:&mi_(\d+))?(?:&col(\d+))?/i);
  return m ? `pid=${m[1]} mi=${m[2] || '-'} col=${m[3] || '-'}` : p;
}

function hookExport(mod, name, cb) {
  const key = mod.name.toLowerCase() + '!' + name;
  if (hooked.has(key)) return;
  const addr = mod.findExportByName(name);
  if (!addr) return;
  hooked.add(key);
  Interceptor.attach(addr, cb);
}

function hookModule(mod) {
  const n = mod.name.toLowerCase();
  if (n === 'kernelbase.dll' || n === 'kernel32.dll') {
    hookExport(mod, 'CreateFileW', {
      onEnter(a) { this.path = a[0].isNull() ? '' : a[0].readUtf16String(); },
      onLeave(r) {
        if (this.path && /hid#|vid_258a/i.test(this.path) && r.toInt32() !== -1) {
          handles.set(r.toString(), this.path.toLowerCase());
          send({ t: 'open', h: r.toString(), path: this.path });
        }
      }
    });
    hookExport(mod, 'WriteFile', {
      onEnter(a) { const t = tag(a[0]); if (t) send({ t: 'WRITE', dev: t, len: a[2].toInt32(), data: hex(a[1], a[2].toInt32()) }); }
    });
    hookExport(mod, 'ReadFile', {
      onEnter(a) { this.h = a[0]; this.buf = a[1]; this.len = a[2].toInt32(); this.dev = tag(a[0]); },
      onLeave(r) { if (this.dev && r.toInt32()) send({ t: 'READ', dev: this.dev, len: this.len, data: hex(this.buf, this.len) }); }
    });
  }
  if (n === 'hid.dll') {
    hookExport(mod, 'HidD_SetFeature', {
      onEnter(a) { send({ t: 'SET_FEATURE', dev: tag(a[0]) || a[0].toString(), len: a[2].toInt32(), data: hex(a[1], a[2].toInt32()) }); },
      onLeave(r) { if (!r.toInt32()) send({ t: 'SET_FEATURE_FAILED' }); }
    });
    hookExport(mod, 'HidD_GetFeature', {
      onEnter(a) { this.dev = tag(a[0]) || a[0].toString(); this.buf = a[1]; this.len = a[2].toInt32(); },
      onLeave(r) { send({ t: 'GET_FEATURE', ok: r.toInt32(), dev: this.dev, len: this.len, data: hex(this.buf, this.len) }); }
    });
    hookExport(mod, 'HidD_SetOutputReport', {
      onEnter(a) { send({ t: 'SET_OUTPUT', dev: tag(a[0]) || a[0].toString(), len: a[2].toInt32(), data: hex(a[1], a[2].toInt32()) }); }
    });
  }
}

Process.enumerateModules().forEach(hookModule);
Process.attachModuleObserver({ onAdded: hookModule });
send({ t: 'info', msg: 'hooks installed' });
