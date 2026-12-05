"""Minimal ONOS REST helper shared by the experiment scripts (Python 3.5)."""
import base64
import json
import urllib.request

ONOS = 'http://localhost:8181/onos/v1/'
AUTH = base64.b64encode(b'onos:rocks').decode()


def _call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(ONOS + path, data=data, method=method)
    req.add_header('Authorization', 'Basic ' + AUTH)
    if data is not None:
        req.add_header('Content-Type', 'application/json')
    raw = urllib.request.urlopen(req, timeout=5).read().decode()
    return json.loads(raw) if raw else None


def get(path):
    return _call('GET', path)


def post(path, body):
    return _call('POST', path, body)


def delete(path, body=None):
    return _call('DELETE', path, body)


def sw(device_id):
    """of:0000000000000003 -> s3"""
    return 's%d' % int(device_id.split(':')[1], 16)
