#!/usr/bin/env python3
"""Experiment 5 receiver: HTTP image upload endpoint (stands in for an inference server).

    POST /upload   body = JPEG bytes
    headers        X-Camera, X-Seq, X-Frame, X-SHA256 (sender's hash of the body)

The server reads the whole body, recomputes SHA-256, stores the file as
<outdir>/<camera>/<seq>_<frame> and answers 200 with JSON
{"ok": hash matches, "sha256": ..., "bytes": ...}.  One thread per request,
so several cameras can upload at the same time.

    sudo ~/mininet/util/m srv1 python3 experiments/scripts/image_receiver.py \
        --port 8080 --outdir /tmp/exp5_rx --log /tmp/exp5_rx.jsonl
"""
import argparse
import hashlib
import http.server
import json
import os
import signal
import socketserver
import sys
import threading
import time

A = None
LOCK = threading.Lock()


KEEP = 3   # newest JPEGs kept per camera; older ones are deleted as soon as a new one arrives


def prune(d, keep=KEEP):
    """Delete all but the newest `keep` frames in a camera folder (VM disk is small)."""
    try:
        names = [n for n in os.listdir(d) if n.split('_', 1)[0].isdigit()]
    except OSError:
        return
    names.sort(key=lambda n: int(n.split('_', 1)[0]))
    for n in names[:-keep] if keep > 0 else []:
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass


def stamp(t):
    s = time.strftime('%H:%M:%S', time.localtime(t)) + ('.%03d' % (int(t * 1000) % 1000))
    return s + (' t=%5.1fs' % (t - A.t0) if A.t0 else '')


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def log_message(self, *args):
        pass

    def do_POST(self):
        t_hdr = time.time()
        n = int(self.headers.get('Content-Length', 0))
        cam = self.headers.get('X-Camera', 'unknown')
        seq = int(self.headers.get('X-Seq', -1))
        name = os.path.basename(self.headers.get('X-Frame', 'frame.jpg'))
        want = self.headers.get('X-SHA256', '')
        chunks, got = [], 0
        while got < n:
            c = self.rfile.read(min(65536, n - got))
            if not c:
                break
            chunks.append(c)
            got += len(c)
        body = b''.join(chunks)
        t_body = time.time()
        h = hashlib.sha256(body).hexdigest()
        ok = got == n and h == want
        d = os.path.join(A.outdir, cam)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, '%04d_%s' % (seq, name)), 'wb') as f:
            f.write(body)
        prune(d, A.keep)
        # BACKEND: the GPU behind this server stopped answering -> tell the relay this server is down
        beacon = '/tmp/backend_%s.ok' % A.name
        backend_down = A.backend_stale > 0 and (not os.path.exists(beacon) or
                                                time.time() - os.path.getmtime(beacon) > A.backend_stale)
        if backend_down:
            reply = json.dumps({'ok': False, 'backend': 'down', 'sha256': h, 'bytes': got}).encode()
            self.send_response(503)
        else:
            reply = json.dumps({'ok': ok, 'sha256': h, 'bytes': got}).encode()
            self.send_response(200 if ok else 422)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)
        rec = {'t_hdr': t_hdr, 't_body': t_body, 'cam': cam, 'seq': seq, 'frame': name,
               'bytes': got, 'expected_bytes': n, 'sha256': h, 'ok': ok, 'client': self.client_address[0]}
        with LOCK:
            A.logf.write(json.dumps(rec) + '\n')
            A.logf.flush()
            print('[%s] %s <- %-3s seq %03d  %s  %7d B  body %.3f s  sha256 %s..%s %s'
                  % (stamp(t_body), A.name, cam, seq, name, got, t_body - t_hdr, h[:6], h[-4:],
                     'OK' if ok else 'MISMATCH'))
            sys.stdout.flush()


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8080)
    ap.add_argument('--outdir', required=True)
    ap.add_argument('--log', required=True)
    ap.add_argument('--name', default='srv1')
    ap.add_argument('--keep', type=int, default=KEEP, help='frames kept per camera (0 = keep all)')
    ap.add_argument('--t0', type=float, default=0.0, help='epoch printed as t=0 (optional)')
    ap.add_argument('--backend-stale', type=float, default=0.0,
                    help='seconds without a GPU health beacon (from cloud_forwarder.py) before this server '
                         'reports itself down; no forwarder running = down. 0 = never check')
    A = ap.parse_args()
    os.makedirs(A.outdir, exist_ok=True)
    A.logf = open(A.log, 'a')
    srv = Server(('0.0.0.0', A.port), Handler)

    def stop(*_):
        threading.Thread(target=srv.shutdown).start()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print('[%s] %s image receiver listening on :%d, saving to %s'
          % (stamp(time.time()), A.name, A.port, A.outdir))
    sys.stdout.flush()
    srv.serve_forever()
    print('[%s] receiver stopped' % stamp(time.time()))


if __name__ == '__main__':
    main()
