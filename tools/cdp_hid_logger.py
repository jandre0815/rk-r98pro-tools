# SPDX-License-Identifier: GPL-2.0-or-later
"""Attach to a browser started with --remote-debugging-port=9222 and log all WebHID traffic
of every page tab to a file. Read-only observer: it only wraps the page's HID calls to log them."""
import json
import sys
import threading
import time
import urllib.request

import websocket

PORT = 9222
LOG = sys.argv[1]

HOOK = r"""
(() => {
  if (!window.HIDDevice || HIDDevice.prototype.__hidLogHooked) return;
  HIDDevice.prototype.__hidLogHooked = true;
  const hex = (b) => Array.from(b instanceof DataView ? new Uint8Array(b.buffer, b.byteOffset, b.byteLength)
                    : (b instanceof ArrayBuffer ? new Uint8Array(b) : new Uint8Array(b.buffer || b)))
                    .map(x => x.toString(16).padStart(2, '0')).join(' ');
  const tag = (d) => `${d.productName}[${d.collections.map(c => c.usagePage.toString(16)).join(',')}]`;
  const P = HIDDevice.prototype;
  const sf = P.sendFeatureReport, rf = P.receiveFeatureReport, sr = P.sendReport;
  P.sendFeatureReport = function (id, data) { console.debug(`[HID] SET_FEATURE ${tag(this)} id=${id} len=${data.byteLength} ${hex(data)}`); return sf.call(this, id, data); };
  P.receiveFeatureReport = async function (id) { const r = await rf.call(this, id); console.debug(`[HID] GET_FEATURE ${tag(this)} id=${id} len=${r.byteLength} ${hex(r)}`); return r; };
  P.sendReport = function (id, data) { console.debug(`[HID] OUTPUT ${tag(this)} id=${id} len=${data.byteLength} ${hex(data)}`); return sr.call(this, id, data); };
  const ae = P.addEventListener;
  P.addEventListener = function (t, fn, o) {
    if (t === 'inputreport') { const f = fn; fn = (e) => { console.debug(`[HID] INPUT ${tag(this)} id=${e.reportId} ${hex(e.data)}`); return f(e); }; }
    return ae.call(this, t, fn, o);
  };
  console.debug('[HID] hook installed');
})();
"""

lock = threading.Lock()
attached = set()


def log(line):
    with lock, open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')}.{int(time.time() * 1000) % 1000:03d} {line}\n")


def attach(target):
    ws = websocket.create_connection(target["webSocketDebuggerUrl"], suppress_origin=True)
    n = 0

    def send(method, params=None):
        nonlocal n
        n += 1
        ws.send(json.dumps({"id": n, "method": method, "params": params or {}}))

    send("Runtime.enable")
    send("Page.enable")
    send("Page.addScriptToEvaluateOnNewDocument", {"source": HOOK})
    send("Runtime.evaluate", {"expression": HOOK})
    log(f"attached to {target['url']}")
    try:
        while True:
            msg = json.loads(ws.recv())
            if msg.get("method") == "Runtime.consoleAPICalled":
                text = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"]["args"])
                if "[HID]" in text or "SetFeature" in text or "SetReport" in text or "Push " in text:
                    log(text)
            elif msg.get("method") == "Page.frameNavigated" and not msg["params"]["frame"].get("parentId"):
                log(f"navigated: {msg['params']['frame']['url']}")
    except Exception as e:
        log(f"detached ({e.__class__.__name__})")
    finally:
        attached.discard(target["id"])


log("logger started")
while True:
    try:
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
    except Exception:
        time.sleep(1)
        continue
    for t in targets:
        if t.get("type") == "page" and t["id"] not in attached and "webSocketDebuggerUrl" in t:
            attached.add(t["id"])
            threading.Thread(target=attach, args=(t,), daemon=True).start()
    time.sleep(1)
