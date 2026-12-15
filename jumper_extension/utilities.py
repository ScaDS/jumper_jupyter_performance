import os
import logging
from typing import Optional, Dict, Callable, List

import pandas as pd
import psutil

from jumper_extension.core.messages import (
    ExtensionErrorCode,
    EXTENSION_ERROR_MESSAGES,
)

logger = logging.getLogger("extension")


def filter_perfdata(cell_history_data, perfdata, compress_idle=True):
    """Filter performance data to remove idle periods if requested"""
    if cell_history_data is None or cell_history_data.empty:
        return perfdata.iloc[0:0]

    # Guard against perfdata collected before the time column was introduced.
    # Stay silent when perfdata is empty — that just means no samples were
    # collected yet (e.g. monitor not running or cells too short) and the
    # downstream "no performance data" message already covers it.
    if "time" not in perfdata.columns:
        if not perfdata.empty:
            logger.warning("[JUmPER]: perfdata is missing 'time' column")
        return perfdata.iloc[0:0]

    if compress_idle:
        # Remove idle periods between cells
        # Create time masks for each cell's execution period
        masks = []
        for _, cell in cell_history_data.iterrows():
            mask = (perfdata["time"] >= cell["start_time"]) & (
                perfdata["time"] <= cell["end_time"]
            )
            masks.append(mask)

        if masks:
            combined_mask = pd.concat(masks, axis=1).any(axis=1)
            # Use .values to avoid IndexingError when perfdata has
            # a non-unique or misaligned index (e.g. multi-level data
            # at high sampling frequencies).
            return perfdata.loc[combined_mask.values]
        else:
            return perfdata.iloc[0:0]
    else:
        """Get start time from first cell and end time from last cell in the
        range"""
        start_time = cell_history_data.iloc[0]["start_time"]
        end_time = cell_history_data.iloc[-1]["end_time"]
        return perfdata[
            (perfdata["time"] >= start_time) & (perfdata["time"] <= end_time)
        ]


ALL_LEVELS = ["user", "process", "system", "slurm"]


def is_slurm_available():
    """Check if SLURM is available by checking for SLURM_JOB_ID environment
    variable"""
    return os.environ.get("SLURM_JOB_ID") is not None


def get_available_levels():
    """Get list of available performance monitoring levels"""
    base_levels = ["user", "process", "system"]
    if is_slurm_available():
        base_levels.append("slurm")
    return base_levels


def detect_cgroup_version():
    """Detect if system is using cgroup v1 or v2"""
    return (
        "v2" if os.path.exists("/sys/fs/cgroup/cgroup.controllers") else "v1"
    )


def _own_cgroup_memory_limit():
    """Return the nearest finite memory limit (GB) of this process's cgroup.

    Walks the cgroup ancestry reported by ``/proc/self/cgroup`` upwards and
    returns the first finite ``memory.max`` (v2) or ``memory.limit_in_bytes``
    (v1) value found.  Unlike hard-coded SLURM paths this works for any
    cgroup layout, including custom ``TaskProlog``/``ConstrainRAMSpace``
    configurations.
    """
    cgroup_v = detect_cgroup_version()
    try:
        with open("/proc/self/cgroup") as f:
            entries = [line.split(":", 2) for line in f]
    except OSError:
        return None

    total_bytes = psutil.virtual_memory().total
    for entry in entries:
        if len(entry) < 3:
            continue
        controllers, rel = entry[1], entry[2].strip()
        if cgroup_v == "v2":
            if controllers != "":  # unified hierarchy has empty controllers
                continue
            root, fname = "/sys/fs/cgroup", "memory.max"
        else:
            if "memory" not in controllers.split(","):
                continue
            root, fname = "/sys/fs/cgroup/memory", "memory.limit_in_bytes"

        path = os.path.join(root, rel.lstrip("/"))
        while path.startswith(root):
            try:
                with open(os.path.join(path, fname)) as f:
                    val = f.read().strip()
                if val and val != "max":
                    limit = int(val)
                    # ignore absurdly large "unlimited" markers (v1 uses
                    # values near 2**63)
                    if limit < total_bytes * 4:
                        return round(limit / (1024**3), 2)
            except (OSError, ValueError):
                pass
            parent = os.path.dirname(path)
            if parent == path:
                break
            path = parent
    return None


def detect_memory_limit(level, uid, slurm_job):
    """Detect memory limit for a given level"""
    system_mem = round(psutil.virtual_memory().total / (1024**3), 2)

    if level == "slurm":
        own = _own_cgroup_memory_limit()
        if own is not None:
            return own
        paths = (
            [
                f"/sys/fs/cgroup/memory/slurm/uid_{uid}/job_{slurm_job}/"
                "memory.limit_in_bytes"
            ]
            if detect_cgroup_version() == "v1"
            else [
                f"/sys/fs/cgroup/system.slice/slurmstepd.scope/"
                f"job_{slurm_job}/memory.max",
                f"/sys/fs/cgroup/system.slice/slurm.service/job_{slurm_job}/"
                "memory.max",
                f"/sys/fs/cgroup/slurm/uid_{uid}/job_{slurm_job}/memory.max",
            ]
        )

        for path in paths:
            if os.path.exists(path):
                with open(path) as f:
                    limit = f.read().strip()
                    if limit != "max":
                        return round(int(limit) / (1024**3), 2)

        # Fallback: SLURM_MEM_PER_NODE (in MB)
        slurm_mem = os.environ.get("SLURM_MEM_PER_NODE")
        if slurm_mem:
            try:
                return round(int(slurm_mem) / 1024, 2)
            except ValueError:
                pass
    elif level == "process":
        try:
            import resource

            rlimit = resource.getrlimit(resource.RLIMIT_AS)[0]
            if rlimit != resource.RLIM_INFINITY:
                return round(rlimit / (1024**3), 2)
        except Exception:
            pass

        # Cgroup limit of the current process (covers SLURM job cgroup
        # regardless of the exact layout)
        own = _own_cgroup_memory_limit()
        if own is not None:
            return own

        # If no rlimit, fall back to SLURM memory limit when running under SLURM
        if slurm_job:
            slurm_mem = os.environ.get("SLURM_MEM_PER_NODE")
            if slurm_mem:
                try:
                    return round(int(slurm_mem) / 1024, 2)
                except ValueError:
                    pass

    return system_mem


def load_dataframe_from_file(
    filename: str,
    readers: Dict[str, Callable],
    required_columns: List[str],
    entity_name: str = "data",
) -> Optional[pd.DataFrame]:
    """Load a DataFrame from CSV or JSON file with validation.

    Args:
        filename: Path to the file to load
        readers: Dict mapping format (e.g., 'csv', 'json') to reader functions
        required_columns: List of column names that must be present
        entity_name: Human-readable name for logging (e.g., 'performance data')

    Returns:
        DataFrame if successful, None otherwise
    """
    if not filename:
        return None

    _, ext = os.path.splitext(filename)
    file_format = ext.lower().lstrip(".")

    try:
        reader = readers.get(file_format)
        if reader is None:
            logger.warning(
                EXTENSION_ERROR_MESSAGES[
                    ExtensionErrorCode.UNSUPPORTED_FORMAT
                ].format(
                    format=file_format or "",
                    supported_formats=", ".join(readers.keys()),
                )
            )
            return None
        df = reader(filename)
    except Exception as e:
        logger.warning(f"[JUmPER]: Failed to load {entity_name}: {e}")
        return None

    # Validate required columns
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        logger.warning(
            f"[JUmPER]: Cannot load {entity_name}. "
            f"Missing required columns: {', '.join(missing)}"
        )
        return None

    return df
