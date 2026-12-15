from __future__ import annotations

import glob
import os

from jumper_extension.monitor.metrics.context import CollectionContext
from jumper_extension.monitor.metrics.infiniband.common import (
    InfinibandCollectorBackend,
)


class SysfsInfinibandCollector(InfinibandCollectorBackend):
    """InfiniBand backend reading per-port counters from sysfs.

    Sums ``port_xmit_data`` / ``port_rcv_data`` (bytes transmitted/received)
    and ``port_xmit_packets`` / ``port_rcv_packets`` across all HCAs and
    ports under ``/sys/class/infiniband``.  Per the IB spec the *_data
    counters are expressed in 4-byte units, so they are multiplied by 4
    to yield bytes.

    This covers RDMA traffic such as MPI over InfiniBand/Omni-Path, which
    bypasses the kernel socket layer and is therefore invisible to
    ``net_io_counters``.  Counters are node-wide (per HCA port); there is
    no per-process or per-job attribution in sysfs, so ``process`` reports
    zeros and ``user``/``slurm`` report the same node-wide totals as
    ``system``.  On nodes without IB hardware the directory is absent and
    all counters stay at zero.
    """

    name = "infiniband-sysfs"

    _IB_GLOB = "/sys/class/infiniband/*/ports/*/counters"
    # _data counters are in 4-byte units per the IB spec
    _FIELDS = (
        ("port_xmit_data", 4),
        ("port_rcv_data", 4),
        ("port_xmit_packets", 1),
        ("port_rcv_packets", 1),
    )

    def _sum_port_counters(self) -> list[int]:
        totals = [0] * len(self._FIELDS)
        for counter_dir in glob.glob(self._IB_GLOB):
            for i, (field, scale) in enumerate(self._FIELDS):
                try:
                    with open(os.path.join(counter_dir, field)) as f:
                        totals[i] += int(f.read().strip()) * scale
                except (OSError, ValueError):
                    continue
        return totals

    def collect(self, level: str, context: CollectionContext) -> list[int]:
        if level == "process":
            return [0, 0, 0, 0]
        return self._sum_port_counters()
