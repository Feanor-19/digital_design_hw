from collections import Counter, deque
from dataclasses import dataclass, field

from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer


CLK_PERIOD_PS = 1000


def read_row(port):
    return [int(port[j].value) for j in range(len(port))]


@dataclass
class SystArrayStats:
    cycles: int = 0
    idle_cycles: int = 0
    rows: Counter[str] = field(default_factory=Counter)
    transitions: Counter[str] = field(default_factory=Counter)
    row_gaps: dict[str, Counter[int]] = field(
        default_factory=lambda: {"A": Counter(), "B": Counter()}
    )
    b_run_lengths: Counter[int] = field(default_factory=Counter)
    b_to_a_gaps: Counter[int] = field(default_factory=Counter)
    b_to_a_free_gaps: Counter[int] = field(default_factory=Counter)
    c_to_b_gaps: Counter[int] = field(default_factory=Counter)


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.n = len(dut.i_a_row)
        self.width = len(dut.i_a_row[0])
        self.mask = (1 << self.width) - 1
        self.b_rows = deque(maxlen=self.n)
        self.expected = deque()
        self.first_c_mismatch = None
        self.stats = SystArrayStats()

        self.load_b_busy = False
        self.busy_idle_since_input = 0
        self.b_run_length = 0
        self.last_input = None
        self.last_input_cycle = 0
        self.last_c_cycle = 0

    async def reset(self):
        dut = self.dut
        dut.rst_n.value = 0
        dut.i_a_row_vld.value = 0
        dut.i_b_row_vld.value = 0
        dut.i_a_row.value = [0] * self.n
        dut.i_b_row.value = [0] * self.n
        Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start(start_high=False)
        await ClockCycles(dut.clk, 5)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1

    def _record_input(self, kind):
        # Record transitions and gaps once per accepted A or B row.
        # Call just after the rising edge of clk, once stats.cycles includes that edge.
        stats = self.stats
        gap = stats.cycles - self.last_input_cycle - 1
        free_gap = gap - self.busy_idle_since_input if kind == "A" else gap
        if self.last_input is not None:
            transition = f"{self.last_input}->{kind}"
            stats.transitions[transition] += 1
            if self.last_input == kind:
                stats.row_gaps[kind][free_gap] += 1
            elif kind == "A":
                stats.b_to_a_gaps[gap] += 1
                stats.b_to_a_free_gaps[free_gap] += 1
            else:
                stats.c_to_b_gaps[stats.cycles - self.last_c_cycle - 1] += 1
        stats.rows[kind] += 1
        self.last_input = kind
        self.last_input_cycle = stats.cycles
        self.busy_idle_since_input = 0

    async def tick(self, kind=None, row=None):
        """Advance from one falling edge to the next and return whether an input row transferred."""
        dut = self.dut
        dut.i_b_row_vld.value = int(kind == "B")
        for j in range(self.n):
            dut.i_a_row[j].value = row[j] if kind == "A" else 0
            dut.i_b_row[j].value = row[j] if kind == "B" else 0

        if kind == "A":
            # Let busy settle after B valid drops, with time left before the sampling edge.
            await Timer(CLK_PERIOD_PS // 4, unit="ps")
            dut.i_a_row_vld.value = int(dut.o_load_b_busy.value) == 0
        else:
            dut.i_a_row_vld.value = 0

        # Snapshot settled ports before the rising edge can change the output.
        await ReadOnly()
        busy = bool(dut.o_load_b_busy.value)
        a = read_row(dut.i_a_row) if int(dut.i_a_row_vld.value) else None
        b = read_row(dut.i_b_row) if int(dut.i_b_row_vld.value) else None
        c = read_row(dut.o_c_row) if int(dut.o_c_row_vld.value) else None
        await RisingEdge(dut.clk)
        stats = self.stats
        stats.cycles += 1
        cycle = stats.cycles
        self.load_b_busy = busy
        if b is None and self.b_run_length:
            stats.b_run_lengths[self.b_run_length] += 1
            self.b_run_length = 0

        if a is not None:
            assert b is None, f"Cycle {cycle}, both input valids asserted"
            assert not busy, f"Cycle {cycle}, A valid while o_load_b_busy is high"
            assert len(self.b_rows) == self.n, f"Cycle {cycle}, A before {self.n} B rows"
            self._record_input("A")
            result = [
                sum(x * y for x, y in zip(a, column)) & self.mask
                for column in zip(*self.b_rows)
            ]
            self.expected.append(result)
        elif b is not None:
            assert not self.expected, f"Cycle {cycle}, B while C rows are pending"
            self.b_rows.appendleft(b)
            self.b_run_length += 1
            self._record_input("B")
        else:
            stats.idle_cycles += 1
            self.busy_idle_since_input += busy

        if c is not None:
            index = stats.rows["C"]
            stats.rows["C"] += 1
            self.last_c_cycle = cycle
            assert self.expected, f"Cycle {cycle}, unexpected C row {index}, got {c}"
            expected = self.expected.popleft()
            # Keep the first failure while the remaining traffic exercises the row gaps.
            if c != expected and self.first_c_mismatch is None:
                self.first_c_mismatch = (
                    f"Cycle {cycle}, C row {index}, expected {expected}, got {c}"
                )
                dut._log.error(self.first_c_mismatch)
        await FallingEdge(dut.clk)
        return a is not None or b is not None

    async def drain(self):
        while self.expected:
            await self.tick()

    async def send_rows(self, kind, rows, gaps=None):
        """Send rows in wire order. Each gap adds eligible idle cycles before its row."""
        assert kind in ("A", "B")
        if gaps is None:
            gaps = [0] * len(rows)
        assert len(rows) == len(gaps)
        previous_count = self.stats.rows[kind]
        if kind == "B":
            await self.drain()
        for row, gap in zip(rows, gaps):
            while gap > 0:
                await self.tick()
                if kind == "B" or not self.load_b_busy:
                    gap -= 1
            sent = False
            while not sent:
                sent = await self.tick(kind, row)
        assert self.stats.rows[kind] == previous_count + len(rows), f"Incomplete {kind} transfer"

    async def send_matrix(self, kind, matrix, gaps=None):
        assert len(matrix) == self.n
        rows = matrix[::-1] if kind == "B" else matrix
        await self.send_rows(kind, rows, gaps)

    async def finish(self):
        await self.drain()
        for _ in range(2 * self.n + 4):
            await self.tick()
        while self.load_b_busy:
            await self.tick()
        rows = self.stats.rows
        assert rows["C"] == rows["A"], f"Row counts {rows}"
        assert self.first_c_mismatch is None, self.first_c_mismatch

    def report(self):
        stats = self.stats
        log = self.dut._log
        log.info(
            "Cycles %d, input idle %d, rows A=%d B=%d C=%d",
            stats.cycles, stats.idle_cycles, stats.rows["A"], stats.rows["B"], stats.rows["C"],
        )
        log.info(
            "Last o_load_b_busy=%d, idle cycles with busy high since last input=%d",
            self.load_b_busy, self.busy_idle_since_input,
        )
        log.info("Input row transitions %s", dict(sorted(stats.transitions.items())))
        log.info("Eligible idle cycles between A rows %s", dict(sorted(stats.row_gaps["A"].items())))
        log.info("Idle cycles between B rows %s", dict(sorted(stats.row_gaps["B"].items())))
        log.info("Consecutive B transfers per run %s", dict(sorted(stats.b_run_lengths.items())))
        log.info("Idle cycles from last B to first A %s", dict(sorted(stats.b_to_a_gaps.items())))
        log.info(
            "Idle cycles with busy low from last B to first A %s",
            dict(sorted(stats.b_to_a_free_gaps.items())),
        )
        log.info("Idle cycles from last C to B reload %s", dict(sorted(stats.c_to_b_gaps.items())))
