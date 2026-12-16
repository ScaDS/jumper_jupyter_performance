---
title: Monitor
---

# Monitor

This page documents the monitoring stack under `jumper_extension.monitor`, including the core monitor and metric backends. High‑level usage is described in the [Public API](../api/index.md) and [Jupyter API](../api/jupyter.md) sections; the content below is generated directly from the Python code.

## Core

::: jumper_extension.monitor.common

## CPU

::: jumper_extension.monitor.metrics.cpu.psutil

## Memory

::: jumper_extension.monitor.metrics.memory.psutil

## IO

::: jumper_extension.monitor.metrics.io.psutil

## Process

::: jumper_extension.monitor.metrics.process.psutil

## Collector framework

Collectors are `CollectorBackend` implementations paired with a
`StorageHandler` (defined in `handlers.py`) and registered in
`config/collectors/python/collectors.yaml`. Entries under
`optional_collectors` are only built when a monitor opts in via
`extra_collectors` — the `slurm_multinode` backend enables `network` and
`infiniband`.

::: jumper_extension.monitor.metrics.handlers

::: jumper_extension.monitor.metrics.context

## Network (optional)

::: jumper_extension.monitor.metrics.network.psutil

## InfiniBand (optional)

::: jumper_extension.monitor.metrics.infiniband.sysfs

## GPU

::: jumper_extension.monitor.metrics.gpu.common

::: jumper_extension.monitor.metrics.gpu.nvml

::: jumper_extension.monitor.metrics.gpu.adlx
