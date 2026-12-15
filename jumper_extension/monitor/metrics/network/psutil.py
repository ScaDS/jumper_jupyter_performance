from __future__ import annotations

import psutil

from jumper_extension.monitor.metrics.context import CollectionContext
from jumper_extension.monitor.metrics.network.common import NetworkCollectorBackend


class PsutilNetworkCollector(NetworkCollectorBackend):
    """Network I/O backend implemented via psutil.

    Returns node-wide byte and packet counters for all physical interfaces
    combined (the loopback interface ``lo`` is excluded — it only carries
    self-traffic such as SSH tunnels or localhost MPI, not real node I/O).
    Per-process network statistics are not available via psutil on Linux without
    elevated privileges, so the ``process`` level reports zeros.  ``user`` and
    ``slurm`` levels report the same node-wide counters as ``system`` — they
    are the best available approximation on multi-node runs where the
    workload shares the node only with its own job steps.
    """

    name = "network-psutil"

    def collect(self, level: str, context: CollectionContext) -> list[int]:
        if level == "process":
            return [0, 0, 0, 0]
        sent = recv = psent = precv = 0
        for nic, net in (psutil.net_io_counters(pernic=True) or {}).items():
            if nic == "lo":
                continue
            sent += net.bytes_sent
            recv += net.bytes_recv
            psent += net.packets_sent
            precv += net.packets_recv
        return [sent, recv, psent, precv]
