from jumper_extension.monitor.metrics.gpu import common


class _OneGpu:
    _handles = [object()]

    def setup(self):
        return {"gpu_memory": 94.0, "gpu_name": "H100"}


def _collector(monkeypatch):
    monkeypatch.setattr(
        common.GpuDiscovery,
        "discover",
        lambda self: [_OneGpu()],
    )
    return common.MultiGpuCollector(uid=0, slurm_job="")


def test_a_visible_gpu_is_reported(monkeypatch):
    monkeypatch.delenv(common.HIDE_GPUS_ENV, raising=False)

    assert _collector(monkeypatch).setup()["num_gpus"] == 1


def test_hidden_gpus_are_not_discovered(monkeypatch):
    monkeypatch.setenv(common.HIDE_GPUS_ENV, "1")
    collector = _collector(monkeypatch)

    meta = collector.setup()

    assert meta == {"num_gpus": 0, "gpu_memory": 0.0, "gpu_name": ""}
    assert collector._backends == []


def test_zero_means_not_hidden(monkeypatch):
    monkeypatch.setenv(common.HIDE_GPUS_ENV, "0")

    assert _collector(monkeypatch).setup()["num_gpus"] == 1
