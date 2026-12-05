#!/usr/bin/env python3
"""Run Hans's sdn_router.py against an ONOS that is not on localhost, without editing his files.

Also adapts it to the 3-lot topology (srv1-srv4, s1-s7): see the patches below.

    python3 run_router.py --onos 172.17.0.5 --mode dynamic --log /tmp/router.jsonl

All arguments except --onos are passed unchanged to sdn_router.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onos_rest  # noqa: E402

args = sys.argv[1:]
if '--onos' in args:
    i = args.index('--onos')
    onos_rest.ONOS = 'http://%s:8181/onos/v1/' % args[i + 1]
    del args[i:i + 2]
sys.argv = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sdn_router.py')] + args

# On an ONOS that has never seen appId org.amn.parking, "DELETE flows/application/<app>"
# (the router's clean-slate call at start and its clean-up on exit) answers 404.
# Treat that as "nothing to delete". Must be patched before sdn_router imports `delete`.
import urllib.error  # noqa: E402

_delete = onos_rest.delete


def _delete_tolerant(path, body=None):
    try:
        return _delete(path, body)
    except urllib.error.HTTPError as e:
        if e.code == 404 and path.startswith('flows/application/'):
            return None
        raise


onos_rest.delete = _delete_tolerant

import sdn_router  # noqa: E402  (uses onos_rest.ONOS / delete patched above)
import time  # noqa: E402

# ---- 3-lot topology (parking_topo.py v3): 16 cameras, srv1-srv4 on s4-s7 ------------
SERVER_MACS = {'00:00:00:00:01:%02x' % n: 'srv%d' % n for n in range(1, 5)}


def _name(self, mac):
    return SERVER_MACS.get(mac) or 'h%d' % int(mac.split(':')[-1], 16)


def _run(self):
    """Same as Router.run, but the initial shortest paths of all 380 host pairs are
    installed in batches (a few REST calls instead of 2 per pair), and the stats line
    always shows the lot -> server links."""
    a = self.a
    sdn_router.delete('flows/application/' + sdn_router.APP)          # clean slate
    self.links, self.hosts = self.read_links(), self.read_hosts()
    items = []
    for s in sorted(self.hosts):
        for d in sorted(self.hosts):
            if s != d:
                devs, _ = self.dijkstra(self.hosts[s][0], self.hosts[d][0], lambda e: 1.0)
                if devs:
                    items.append(((s, d), devs))
    for i in range(0, len(items), 40):
        self.install_many(items[i:i + 40])
    self.say('mode=%s: installed shortest paths for %d host pairs (%d links, %d hosts); '
             'threshold %.0f%%, capacity %.0f Mbps, K=%s, margin %s, cooldown %ss, '
             'holddown %ss, min demand %s Mbps'
             % (a.mode, len(self.paths), len(self.links), len(self.hosts), 100 * a.threshold,
                a.capacity, a.k, a.margin, a.cooldown, a.holddown, a.min_demand),
             {'event': 'start', 'mode': a.mode})
    next_stats = time.time() + a.interval
    while True:
        links = self.read_links()
        if set(links) != set(self.links):
            self.failover(links)
        if time.time() >= next_stats:
            next_stats += a.interval
            self.poll_stats()
            self.report()
            if a.mode == 'dynamic':
                self.rebalance()
        time.sleep(0.1)


# default camera -> server links (parking_topo.py v3); others are shown when they carry traffic
ALWAYS_SHOWN = ('s1>s4', 's1>s5', 's2>s4', 's2>s5', 's2>s6', 's2>s7', 's3>s6', 's3>s7')


def _report_3lots(self):
    """Router.report, but the default lot -> server links are always shown (the original
    always shows s1>s3, s1>s4, s4>s3 of the old 4-switch topology); others when used."""
    u = '  '.join('%s %3.0f%%' % (self.lname(e), 100 * self.util.get(e, 0.0))
                  for e in sorted(self.links)
                  if self.util.get(e, 0.0) >= 0.01 or self.lname(e) in ALWAYS_SHOWN)
    dem = '  '.join('%s %.1f' % (self.pname(p), v / 1e6) for p, v in sorted(self.demand.items())
                    if v >= 0.2e6)
    self.say('util %s | demand Mbps %s' % (u, dem or '-'),
             {'event': 'stats', 'util': {self.lname(e): self.util.get(e, 0.0) for e in self.links},
              'demand': {self.pname(p): v for p, v in self.demand.items()},
              'paths': {self.pname(p): self.path_str(d) for p, d in self.paths.items()}})


sdn_router.Router.name = _name
sdn_router.Router.run = _run
sdn_router.Router.report = _report_3lots

sdn_router.main()
