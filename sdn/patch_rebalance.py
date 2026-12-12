#!/usr/bin/env python3
"""Add server REBALANCING to unity_relay.py (Python 3.5 safe, idempotent).

Before: a camera that failed over stayed on the server it picked at that moment,
so after srv1 alone took all 16 cameras and srv2 came back, the split was 12/4.
After: every --probe-every s a moved camera also checks the other servers that
are up (answered an upload in the last --probe-every s); if one has at least 2
fewer cameras than its current server it moves there. srv1+srv2 up -> 8/8.
Cameras on their own server never move for balance.

    python3 patch_rebalance.py unity_relay.py
"""
import sys

p = sys.argv[1] if len(sys.argv) > 1 else 'unity_relay.py'
s = open(p).read()
if 'REBALANCE' in s:
    print('already patched'); sys.exit(0)


def rep(a, b):
    global s
    assert s.count(a) == 1, 'pattern not found: ' + a[:60]
    s = s.replace(a, b)


rep("DOWN = {}                                       # server ip -> time it was last found unreachable\n",
    "DOWN = {}                                       # server ip -> time it was last found unreachable\n"
    "UP = {}                                         # REBALANCE: server ip -> time of its last good upload\n")

# after a failed probe of the own server, try to rebalance
rep("""            if self.send(jpg, t_rx, self.primary):
                self.move(self.primary, 'own server reachable again')
                return
""", """            if self.send(jpg, t_rx, self.primary):
                self.move(self.primary, 'own server reachable again')
                return
            if self.rebalance(jpg, t_rx):                     # REBALANCE
                return
""")

rep("""    def move(self, new, why):
        old = self.server
        with LOAD_LOCK:
            LOAD[old] -= 1
            LOAD[new] += 1
""", """    def rebalance(self, jpg, t_rx):
        \"\"\"REBALANCE: while moved, go to a live server with >= 2 fewer cameras.\"\"\"
        now = time.time()
        with LOAD_LOCK:
            live = [ip for ip in sorted(LOAD) if ip != self.server
                    and now - UP.get(ip, 0) < OPT.probe_every
                    and now - DOWN.get(ip, 0) > OPT.probe_every]
            if not live:
                return False
            best = min(live, key=lambda ip: (LOAD[ip], ip))
            if LOAD[best] > LOAD[self.server] - 2:
                return False
            before = (LOAD[self.server], LOAD[best])
            LOAD[self.server] -= 1               # reserve now, so two cameras never both
            LOAD[best] += 1                      # move for the same imbalance
        if self.send(jpg, t_rx, best):
            self.move(best, 'rebalance: %s had %d cameras, %s had %d'
                      % (SERVER_NAME[self.server], before[0], SERVER_NAME[best], before[1]),
                      counted=True)
            return True
        with LOAD_LOCK:                          # could not reach it after all: undo
            LOAD[self.server] += 1
            LOAD[best] -= 1
            DOWN[best] = time.time()
        return False

    def move(self, new, why, counted=False):
        old = self.server
        with LOAD_LOCK:
            if not counted:
                LOAD[old] -= 1
                LOAD[new] += 1
""")

rep("""        event = 'BACK' if new == self.primary else 'FAILOVER'
""", """        event = 'BACK' if new == self.primary else 'REBALANCE' if why.startswith('rebalance') else 'FAILOVER'
""")

rep("""        self.stats[rec['status']] += 1
        if rec['status'] == 'ok':
""", """        self.stats[rec['status']] += 1
        if rec['status'] == 'ok':
            UP[server] = t2                      # REBALANCE: this server is alive
""")

open(p, 'w').write(s)
print('patched', p)
