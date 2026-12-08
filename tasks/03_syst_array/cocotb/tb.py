from collections import Counter

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from syst_array import CLK_PERIOD_PS, SystArrayModel, pack_row, unpack_row


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.n = int(dut.ARR_SIZE.value)
        self.width = int(dut.DATA_W.value)
        self.model = SystArrayModel(self.n, self.width)
        self.mask = self.model.mask
        self.cycle = 0
        self.request = None
        self.offer_cycle = 0
        self.last_input = None
        self.stalled_c = None
        self.rows = Counter()
        self.discarded = 0
        self.offer_gaps = set()
        self.coverage = Counter()
        self.failures = 0
        self.first_failure = None
        self.input_wait = 0
        self.output_wait = 0
        self.watchdog = max(1024, 16 * self.n)
        self.ports = ""

    async def start(self):
        dut = self.dut
        dut.rst_n.value = 0
        dut.i_a_row_vld.value = 0
        dut.i_b_row_vld.value = 0
        dut.i_c_row_rdy.value = 0
        dut._log.info("ARR_SIZE=%d DATA_W=%d test seed=%d", self.n, self.width, cocotb.RANDOM_SEED)
        Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start(start_high=False)
        await FallingEdge(dut.clk)
        await self.tick(reset=True)

    def offer(self, kind, row):
        assert self.request is None, "A row is already waiting for ready"
        assert kind in ("A", "B") and len(row) == self.n
        self.request = (kind, tuple(row))
        self.offer_cycle = self.cycle + 1

    def location(self):
        return f"Cycle {self.cycle}, {self.ports}, outstanding C={len(self.model.expected)}"

    def _record_failure(self, detail):
        self.failures += 1
        if self.first_failure is None:
            self.first_failure = f"{self.location()}, {detail}"
            self.dut._log.error(self.first_failure)

    def _check_input(self, kind, offered, sampled, c_transfer):
        if kind is None:
            return
        if self.cycle == self.offer_cycle:
            if self.last_input is not None:
                previous, cycle = self.last_input
                self.offer_gaps.add((previous, kind, self.cycle - cycle - 1))
            if kind == "B" and self.model.expected:
                self.coverage["B offered with pending C"] += 1
            if self.stalled_c is not None and c_transfer:
                self.coverage[f"{kind} offered on C release"] += 1
        if sampled is None:
            self.coverage[f"{kind} stalled"] += 1
            return
        assert tuple(sampled) == offered, f"{self.location()}, offered {offered}, sampled {sampled}"
        self.rows[kind] += 1
        self.last_input = (kind, self.cycle)
        self.request = None
        if kind == "A":
            self.model.accept_a(sampled)
        else:
            self.model.accept_b(sampled)
        if c_transfer:
            self.coverage[f"{kind}+C transferred"] += 1

    def _check_output(self, data, ready):
        if self.stalled_c is not None and data != self.stalled_c:
            self._record_failure(f"stalled C changed from {self.stalled_c} to {data}")
        self.stalled_c = None
        if data is None:
            return
        if not ready:
            self.stalled_c = data
            self.coverage["C stalled"] += 1
            return

        self.rows["C"] += 1
        if not self.model.expected:
            self._record_failure(f"unexpected C row {self.rows['C']}, got {data}")
            return
        expected = self.model.expected.popleft()
        if expected is None:
            self.coverage["early C transferred"] += 1
            return
        try:
            actual = unpack_row(int(data, 2), self.n, self.width)
        except ValueError:
            self._record_failure(f"C row {self.rows['C']}, expected {expected}, got {data}")
            return
        if actual != expected:
            self._record_failure(f"C row {self.rows['C']}, expected {expected}, got {actual}")

    def _check_progress(self, c_valid, c_ready):
        self.input_wait = self.input_wait + 1 if c_ready and self.request else 0
        self.output_wait = self.output_wait + 1 if c_ready and self.model.expected and not c_valid else 0
        if max(self.input_wait, self.output_wait) >= self.watchdog:
            waiting = "C valid" if self.output_wait >= self.watchdog else f"{self.request[0]} ready"
            self._record_failure(f"watchdog waiting for {waiting} with C ready high")
            raise AssertionError(self.first_failure)

    async def tick(self, *, ready=True, reset=False):
        """Drive at the falling edge and account for transfers on the next rising edge."""
        dut = self.dut
        kind, row = self.request if self.request is not None else (None, None)
        noise = [(self.cycle + j) & self.mask for j in range(self.n)]
        dut.rst_n.value = int(not reset)
        dut.i_a_row_vld.value = int(kind == "A")
        dut.i_b_row_vld.value = int(kind == "B")
        dut.i_a_row.value = pack_row(row if kind == "A" else noise, self.width)
        dut.i_b_row.value = pack_row(row if kind == "B" else noise, self.width)
        dut.i_c_row_rdy.value = int(ready)

        await ReadOnly()
        in_reset = not int(dut.rst_n.value)
        if not in_reset:
            av, ar = int(dut.i_a_row_vld.value), int(dut.o_a_row_rdy.value)
            bv, br = int(dut.i_b_row_vld.value), int(dut.o_b_row_rdy.value)
            cv, cr = int(dut.o_c_row_vld.value), int(dut.i_c_row_rdy.value)
            accepted = (av and ar) or (bv and br)
            input_row = None
            if accepted:
                input_port = dut.i_a_row if av else dut.i_b_row
                input_row = unpack_row(int(input_port.value), self.n, self.width)
            # Keep logic values so even an early C with unspecified bits must stay stable.
            c_data = str(dut.o_c_row.value) if cv else None

        await RisingEdge(dut.clk)
        self.cycle += 1
        if in_reset:
            self.discarded += len(self.model.expected)
            if self.stalled_c is not None:
                self.coverage["reset with stalled C"] += 1
            if self.request is not None and self.offer_cycle < self.cycle:
                self.coverage[f"reset with stalled {kind}"] += 1
            self.model.reset()
            self.request = self.last_input = self.stalled_c = None
            self.input_wait = self.output_wait = 0
        else:
            self.ports = f"A(v/r)={av}/{ar} B(v/r)={bv}/{br} C(v/r)={cv}/{cr}"
            assert (av, bv) == (kind == "A", kind == "B"), self.location()
            # Enqueue a same-edge A before matching C, including zero-latency transfers.
            self._check_input(kind, row, input_row, cv and cr)
            self._check_output(c_data, cr)
            self._check_progress(cv, cr)
        await FallingEdge(dut.clk)

    async def send(self, kind, row):
        self.offer(kind, row)
        while self.request is not None:
            await self.tick()

    async def wait_for_c_offer(self):
        """A receiver can wait for valid once an accepted A is awaiting its C."""
        if self.model.expected:
            for _ in range(self.watchdog):
                await self.tick(ready=False)
                if self.stalled_c is not None:
                    return
            self._record_failure("watchdog waiting for C valid with ready low")
            raise AssertionError(self.first_failure)

    async def drain(self):
        while self.request is not None or self.model.expected:
            await self.tick()

    async def finish(self):
        await self.drain()
        for _ in range(2 * self.n + 4):
            await self.tick()
        if self.rows["A"] != self.rows["C"] + self.discarded:
            self._record_failure(f"transfer counts {dict(self.rows)}, C discarded {self.discarded}")
        self.dut._log.info(
            "Cycles %d, transfers %s, C discarded by reset %d, coverage %s, failed checks %d",
            self.cycle, dict(self.rows), self.discarded, dict(self.coverage), self.failures,
        )
        if self.first_failure is not None:
            raise AssertionError(self.first_failure)
