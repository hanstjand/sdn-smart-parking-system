#!/usr/bin/env python3
"""Congestion-aware routing app for the smart-parking SDN (ONOS northbound REST).

Replaces ONOS 'fwd': installs proactive flow rules (match eth_src + eth_dst,
priority 20) for every host pair, and moves pairs between paths.

  mode static : hop-count shortest path installed once, never changed
                (baseline: no congestion awareness, no failover)
  mode dynamic: every --interval seconds
                  1. link utilization per direction  <- ONOS port delta stats
                  2. demand (bit/s) of every host pair <- byte counter of its
                     ingress-switch rule (ONOS flow stats)
                  3. for each pair, smallest demand first: Dijkstra with
                       cost(link) = 1 + K * max(0, u' - threshold) / (1 - threshold)
                       u' = (load(link) - own demand if already on it + demand) / capacity
                       load = sum of demands routed over the link (demand = max of
                              the pair's last 3 samples)
                     only when triggered: a link's MEASURED utilization > threshold,
                     or an active pair is off its hop-shortest path (re-optimise)
                     (pairs below --min-demand or with < 2 demand samples are skipped;
                      at most one move per round, then --holddown s of settling)
                     move the pair if the best path is cheaper than its current
                     path by more than --margin and it has not moved in the
                     last --cooldown seconds (anti-oscillation)
                and every 0.1 s: re-route pairs whose path lost a link (failover)

Run in the VM (ONOS 'fwd' must be deactivated, parking_topo.py running):
    python3 experiments/scripts/sdn_router.py --mode dynamic --log experiments/logs/exp4/router.log
"""
import argparse
import heapq
import json
import signal
import sys
import time

from onos_rest import delete, get, post, sw

APP = 'org.amn.parking'
PRIORITY = 20
INF = float('inf')


class Router(object):
    def __init__(self, a):
        self.a = a
        self.cap = a.capacity * 1e6
        self.links = {}        # (dev_a, dev_b) -> (port_on_a, port_on_b), directed
        self.hosts = {}        # mac -> (dev, port)
        self.paths = {}        # pair (src_mac, dst_mac) -> [dev, dev, ...]
        self.rules = {}        # pair -> {dev: out_port} currently installed
        self.flow_id = {}      # (pair, dev) -> ONOS flowId
        self.demand = {}       # pair -> bit/s used for decisions = max of the last 3 samples
        self.history = {}      # pair -> last 3 rate samples (bit/s)
        self.counter = {}      # pair -> (bytes, lastSeen ms) of its ingress rule
        self.util = {}         # directed link -> measured utilization (0..1+)
        self.load = {}         # directed link -> modelled load = sum of demands (bit/s)
        self.last_move = {}    # pair -> time of last move
        self.samples = {}      # pair -> number of consecutive non-zero demand samples
        self.settle = {}       # pair -> flow-stat polls still to ignore after an ingress rewrite
        self.hold_until = 0.0  # no congestion-driven moves before this time (settling)
        self.t0 = time.time()
        self.logf = open(a.log, 'a') if a.log else None

    # ---------------------------------------------------------------- output
    def say(self, msg, event=None):
        line = '[%7.2f] %s' % (time.time() - self.t0, msg)
        print(line)
        sys.stdout.flush()
        if self.logf:
            self.logf.write(json.dumps(dict(event or {}, t=time.time(), msg=msg)) + '\n')
            self.logf.flush()

    def name(self, mac):
        return {'00:00:00:00:01:01': 'srv1', '00:00:00:00:01:02': 'srv2'}.get(
            mac, 'h%d' % int(mac.split(':')[-1], 16))

    def pname(self, pair):
        return '%s>%s' % (self.name(pair[0]), self.name(pair[1]))

    def lname(self, e):
        return '%s>%s' % (sw(e[0]), sw(e[1]))

    def path_str(self, devs):
        return '-'.join(sw(d) for d in devs)

    # -------------------------------------------------------------- topology
    def read_links(self):
        return {(l['src']['device'], l['dst']['device']): (l['src']['port'], l['dst']['port'])
                for l in get('links')['links'] if l.get('state', 'ACTIVE') == 'ACTIVE'}

    def read_hosts(self):
        hosts = {}
        for h in get('hosts')['hosts']:
            loc = (h.get('locations') or [h.get('location')])[0]
            hosts[h['mac']] = (loc['elementId'], loc['port'])
        return hosts

    def edges(self, devs):
        return list(zip(devs, devs[1:]))

    def dijkstra(self, src, dst, cost):
        dist, prev, pq = {src: 0.0}, {}, [(0.0, src)]
        while pq:
            d, u = heapq.heappop(pq)
            if u == dst:
                break
            if d > dist.get(u, INF):
                continue
            for (x, y) in sorted(self.links):
                if x == u:
                    nd = d + cost((x, y))
                    if nd < dist.get(y, INF):
                        dist[y], prev[y] = nd, u
                        heapq.heappush(pq, (nd, y))
        if dst not in dist:
            return None, INF
        path = [dst]
        while path[-1] != src:
            path.append(prev[path[-1]])
        return path[::-1], dist[dst]

    # ----------------------------------------------------------------- rules
    def flow_json(self, pair, dev, port):
        return {'priority': PRIORITY, 'isPermanent': True, 'timeout': 0, 'deviceId': dev,
                'treatment': {'instructions': [{'type': 'OUTPUT', 'port': str(port)}]},
                'selector': {'criteria': [{'type': 'ETH_SRC', 'mac': pair[0]},
                                          {'type': 'ETH_DST', 'mac': pair[1]}]}}

    def install(self, pair, devs):
        self.install_many([(pair, devs)])

    def install_many(self, items):
        """Make-before-break for a batch of (pair, devs): one POST with all
        downstream rules, then one POST with all ingress rules, then one DELETE
        for rules on switches the pairs no longer cross. Batching matters on
        failover, where many pairs share the failed link."""
        downstream, ingress, stale = [], [], []
        for pair, devs in items:
            new = {}
            for i, d in enumerate(devs):
                new[d] = self.links[(d, devs[i + 1])][0] if i + 1 < len(devs) else self.hosts[pair[1]][1]
            old = self.rules.get(pair, {})
            for d in devs:
                if old.get(d) != new[d]:
                    (ingress if d == devs[0] else downstream).append((pair, d, new[d]))
            stale += [(pair, d) for d in old if d not in new]
            self.rules[pair] = new
            self.paths[pair] = devs
            if old.get(devs[0]) != new[devs[0]] and pair in self.counter:
                # ingress rule rewritten: OVS resets its counters, but ONOS may still
                # deliver one stale (pre-reset) sample -> ignore the next 2 polls.
                # The demand itself is a property of the flow and is kept.
                self.counter.pop(pair, None)
                self.settle[pair] = 2
        for batch in (downstream, ingress):
            if batch:
                res = post('flows?appId=' + APP,
                           {'flows': [self.flow_json(p, d, port) for p, d, port in batch]})
                for (p, d, _), f in zip(batch, res['flows']):   # response keeps request order
                    assert f['deviceId'] == d
                    self.flow_id[(p, d)] = f['flowId']
        if stale:
            delete('flows', {'flows': [{'deviceId': d, 'flowId': self.flow_id.pop((p, d))}
                                       for p, d in stale]})

    # ------------------------------------------------------------ statistics
    def poll_stats(self):
        st = get('statistics/delta/ports')['statistics']
        port = {(s['device'], str(p['port'])): p for s in st for p in s['ports']}
        for e, (pa, _) in self.links.items():
            p = port.get((e[0], str(pa)))
            if p and p['durationSec'] > 0:
                self.util[e] = p['bytesSent'] * 8.0 / p['durationSec'] / self.cap
        for f in get('flows/application/' + APP)['flows']:
            c = {x['type']: x.get('mac') for x in f['selector']['criteria']}
            pair = (c.get('ETH_SRC'), c.get('ETH_DST'))
            if pair not in self.paths or f['deviceId'] != self.paths[pair][0]:
                continue                     # only the ingress rule measures demand
            b, seen = f['bytes'], f['lastSeen']
            if self.settle.get(pair, 0) > 0:
                if self.counter.get(pair, (0, 0))[1] < seen:
                    self.settle[pair] -= 1
                self.counter[pair] = (b, seen)
                continue
            prev = self.counter.get(pair)
            if prev and seen > prev[1] and b >= prev[0]:
                rate = (b - prev[0]) * 8.0 / ((seen - prev[1]) / 1000.0)
                # a flow that just started is only partly inside the first window
                self.samples[pair] = self.samples.get(pair, 0) + 1 if rate > 0 else 0
                # ONOS flow-stat timing occasionally halves one sample; over-
                # estimating demand is safe, under-estimating moves flows into
                # links where they do not fit -> decide on the max of 3 samples
                h = (self.history.get(pair, []) + [rate])[-3:]
                self.history[pair] = h
                self.demand[pair] = max(h)
            if not prev or seen > prev[1]:
                self.counter[pair] = (b, seen)
        # Decisions use the demand model only (sum of demands routed over a
        # link). Measured port rates are only the congestion trigger: right
        # after a flow leaves a link that link still reads ~100% while its full
        # queue drains, which would push other flows away for no reason.
        self.load = {}
        for pair, devs in self.paths.items():
            for e in self.edges(devs):
                self.load[e] = self.load.get(e, 0.0) + self.demand.get(pair, 0.0)

    # -------------------------------------------------------------- decision
    def cost_fn(self, pair):
        if self.a.mode == 'static':
            return lambda e: 1.0
        d, mine, th = self.demand.get(pair, 0.0), set(self.edges(self.paths.get(pair, []))), self.a.threshold

        def cost(e):
            u = (self.load.get(e, 0.0) - (d if e in mine else 0.0) + d) / self.cap
            return 1.0 + self.a.k * max(0.0, u - th) / (1.0 - th)
        return cost

    def hops(self, pair):
        """hop count of the unweighted shortest path for pair"""
        devs, _ = self.dijkstra(self.hosts[pair[0]][0], self.hosts[pair[1]][0], lambda e: 1.0)
        return len(devs) - 1 if devs else INF

    def best_path(self, pair):
        return self.dijkstra(self.hosts[pair[0]][0], self.hosts[pair[1]][0], self.cost_fn(pair))

    def move(self, pair, devs, why):
        self.move_many([(pair, devs, why)])

    def move_many(self, moves):
        """Install all moves in one batch first, log afterwards (logging is
        not on the critical path of a failover)."""
        olds = [(pair, self.paths.get(pair)) for pair, _, _ in moves]
        self.install_many([(pair, devs) for pair, devs, _ in moves])
        now = time.time()
        for (pair, devs, why), (_, old) in zip(moves, olds):
            d = self.demand.get(pair, 0.0)
            for e in self.edges(old or []):
                self.load[e] = self.load.get(e, 0.0) - d
            for e in self.edges(devs):
                self.load[e] = self.load.get(e, 0.0) + d
            self.last_move[pair] = now
            self.hold_until = now + self.a.holddown
        for (pair, devs, why), (_, old) in zip(moves, olds):
            self.say('MOVE %-10s %s -> %s  (%s)' % (self.pname(pair), self.path_str(old),
                                                    self.path_str(devs), why),
                     {'event': 'move', 'pair': self.pname(pair), 'old': self.path_str(old),
                      'new': self.path_str(devs), 'why': why})

    def rebalance(self):
        """At most ONE move per round, then hold down for --holddown seconds:
        port stats lag >= 1 poll, so decisions taken right after a move would
        still see the moved flow on its old link (double counting)."""
        now = time.time()
        if now < self.hold_until:
            return
        active = [p for p in self.paths if self.demand.get(p, 0.0) >= self.a.min_demand * 1e6]
        congested = [e for e in self.links if self.util.get(e, 0.0) > self.a.threshold]
        detour = [p for p in active if len(self.paths[p]) - 1 > self.hops(p)]
        if not congested and not detour:
            return                           # trigger: measured congestion or a flow off its shortest path
        for pair in sorted(self.paths, key=lambda p: (self.demand.get(p, 0.0), p)):
            if now - self.last_move.get(pair, 0) < self.a.cooldown:
                continue
            if self.hosts[pair[0]][0] == self.hosts[pair[1]][0]:
                continue
            if self.demand.get(pair, 0.0) < self.a.min_demand * 1e6:
                continue                     # idle pairs keep their rules (no churn)
            if self.samples.get(pair, 0) < 2:
                continue                     # demand not yet measured over full windows
            cost = self.cost_fn(pair)
            cur = self.edges(self.paths[pair])
            cur_cost = sum(cost(e) for e in cur) if all(e in self.links for e in cur) else INF
            devs, best = self.best_path(pair)
            if devs and best < cur_cost - self.a.margin:
                hot = ', '.join('%s %.0f%%' % (self.lname(e), 100 * self.util.get(e, 0)) for e in cur
                                if cost(e) > 1.0)
                self.move(pair, devs, 'demand %.2f Mbps, cost %.1f -> %.1f%s'
                          % (self.demand.get(pair, 0) / 1e6, cur_cost, best,
                             ', congested: ' + hot if hot else ', re-optimise'))
                return

    def failover(self, new_links):
        gone = set(self.links) - set(new_links)
        back = set(new_links) - set(self.links)
        self.links = new_links
        moves, nopath = [], []
        if self.a.mode == 'dynamic' and gone:
            # every pair whose path used a removed link, all re-routed in one batch
            for pair, devs in sorted(self.paths.items()):
                if any(e in gone for e in self.edges(devs)):
                    new, _ = self.best_path(pair)
                    if new:
                        moves.append((pair, new, 'failover'))
                    else:
                        nopath.append(pair)
            if moves:
                self.move_many(moves)
        for e in sorted(gone):
            self.say('LINK DOWN %s' % self.lname(e), {'event': 'link_down', 'link': self.lname(e)})
        for e in sorted(back):
            self.say('LINK UP   %s' % self.lname(e), {'event': 'link_up', 'link': self.lname(e)})
        for pair in nopath:
            self.say('NO PATH for %s' % self.pname(pair))

    # ------------------------------------------------------------------ main
    def report(self):
        # links on the h1->srv1 routes are always shown, others only when carrying traffic
        u = '  '.join('%s %3.0f%%' % (self.lname(e), 100 * self.util.get(e, 0.0))
                      for e in sorted(self.links)
                      if self.util.get(e, 0.0) >= 0.01 or self.lname(e) in ('s1>s3', 's1>s4', 's4>s3'))
        dem = '  '.join('%s %.1f' % (self.pname(p), v / 1e6) for p, v in sorted(self.demand.items())
                        if v >= 0.2e6)
        self.say('util %s | demand Mbps %s' % (u, dem or '-'),
                 {'event': 'stats', 'util': {self.lname(e): self.util.get(e, 0.0) for e in self.links},
                  'demand': {self.pname(p): v for p, v in self.demand.items()},
                  'paths': {self.pname(p): self.path_str(d) for p, d in self.paths.items()}})

    def run(self):
        a = self.a
        delete('flows/application/' + APP)          # clean slate
        self.links, self.hosts = self.read_links(), self.read_hosts()
        for s in sorted(self.hosts):
            for d in sorted(self.hosts):
                if s != d:
                    devs, _ = self.dijkstra(self.hosts[s][0], self.hosts[d][0], lambda e: 1.0)
                    self.install((s, d), devs)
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


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--mode', choices=['static', 'dynamic'], default='dynamic')
    p.add_argument('--threshold', type=float, default=0.7, help='congestion threshold (0.7 = 70%%)')
    p.add_argument('--capacity', type=float, default=10.0, help='core link capacity, Mbps')
    p.add_argument('--k', type=float, default=10.0, help='penalty weight above threshold')
    p.add_argument('--margin', type=float, default=0.5, help='min cost improvement to move')
    p.add_argument('--cooldown', type=float, default=10.0, help='min seconds between moves of a pair')
    p.add_argument('--interval', type=float, default=1.0, help='statistics/decision period, s')
    p.add_argument('--min-demand', type=float, default=0.1,
                   help='pairs below this many Mbps are not rebalanced')
    p.add_argument('--holddown', type=float, default=2.0,
                   help='seconds without congestion-driven moves after any move')
    p.add_argument('--log', help='append JSON-lines events/stats to this file')
    p.add_argument('--keep-flows', action='store_true', help='do not delete rules on exit')
    a = p.parse_args()

    r = Router(a)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        r.run()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        if not a.keep_flows:
            delete('flows/application/' + APP)
            r.say('stopped, removed all %s flow rules' % APP, {'event': 'stop'})


if __name__ == '__main__':
    main()
