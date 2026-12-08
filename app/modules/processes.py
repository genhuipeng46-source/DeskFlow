from dataclasses import dataclass
from collections import defaultdict
import os

from app.modules.metrics import read_cpu_times

from app.modules.windows_processes import sample_process_table


def path_key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path)) if path else ""


@dataclass(frozen=True, order=True)
class Identity:
    pid: int
    created: float | None


@dataclass(frozen=True)
class ProcessRow:
    identity: Identity
    ppid: int | None
    name: str
    path: str
    cpu: float | None
    rss: int | None
    status: str


@dataclass(frozen=True)
class ProcessGroup:
    root: ProcessRow
    members: tuple[ProcessRow, ...]

    @property
    def cpu(self) -> float | None:
        values = [item.cpu for item in self.members if item.cpu is not None]
        return min(100., sum(values)) if values else None

    @property
    def rss(self) -> int | None:
        values = [item.rss for item in self.members if item.rss is not None]
        return sum(values) if values else None


def group_rows(rows: tuple[ProcessRow, ...]) -> tuple[ProcessGroup, ...]:
    by_pid = {row.identity.pid: row for row in rows}
    keys = {row.identity: path_key(row.path) for row in rows}
    groups = defaultdict(list)
    for row in rows:
        root = row
        key = keys[row.identity]
        # Windows parent PIDs can refer to a newer, unrelated process after reuse.
        while key and root.identity.created is not None:
            parent = by_pid.get(root.ppid)
            if (
                parent is None or keys[parent.identity] != key
                or parent.identity.created is None or parent.identity.created >= root.identity.created
            ):
                break
            root = parent
        groups[root.identity].append(row)
    return tuple(
        ProcessGroup(by_pid[identity.pid], tuple(sorted(members, key=lambda row: row.identity.pid)))
        for identity, members in groups.items()
    )


class ProcessSampler:
    def __init__(self):
        self.previous = {}
        self.paths = {}
        self.previous_total = None

    def reset_interval(self):
        self.previous.clear()
        self.previous_total = None

    def sample(self) -> tuple[ProcessGroup, ...]:
        cpu_total = read_cpu_times().total
        capacity = cpu_total - self.previous_total if self.previous_total is not None else 0
        self.previous_total = cpu_total
        current = {}
        rows = []

        paths = {}
        for process in sample_process_table(self.paths):
            identity = Identity(process.pid, process.created)
            percent = None
            if process.created is not None:
                current[identity] = process.cpu_seconds
                if process.path:
                    paths[(process.pid, process.created)] = process.path
                old = self.previous.get(identity)
                if old is not None and capacity > 0 and current[identity] >= old:
                    percent = min(100., 100 * (current[identity] - old) / capacity)
            status = "observed" if process.created is not None else "limited"
            rows.append(ProcessRow(
                identity, process.ppid, process.name or f"PID {process.pid}", process.path,
                percent, process.rss, status,
            ))
        self.paths = paths
        self.previous = current
        return group_rows(tuple(rows))
