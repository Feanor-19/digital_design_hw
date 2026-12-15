"""AXI memory, command scoreboard and clock shared by the two matrix drivers."""

import logging
import os
from collections import defaultdict, deque
from itertools import repeat

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge
from cocotbext.axi import AxiBus, AxiBurstType, AxiRam, AxiResp

from syst_array import CLK_PERIOD_PS, unpack_row
from syst_array_matrices import AXI_PAGE_BYTES, Geometry, directed_matrices, matrix_bytes, prepare


RESET_CYCLES = 3
IDLE_OBSERVATION_CYCLES = 32
NO_PROGRESS_CYCLES = 1024  # Simulation watchdog, in cycles without a handshake.
AXI_ERRORS = (AxiResp.SLVERR, AxiResp.DECERR)
# At discovery this is the seed accepted by COCOTB_RANDOM_SEED on a rerun.
REGRESSION_SEED = cocotb.RANDOM_SEED


def random_pauses(rng, max_run):
    while True:
        for paused in (False, True):
            yield from repeat(paused, rng.randint(1, max_run))


class FaultInjectingRam(AxiRam):
    """Return R/B errors for selected row addresses. Host RAM access stays direct."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.faults = {}
        self._rresp = self._bresp = AxiResp.OKAY
        # AxiRam reads each beat before queuing R and writes all strobed byte
        # ranges of a burst before queuing B. Attach the code before enqueueing.
        self.read_if.read = self._read_beat
        self.write_if.write = self._write_bytes
        self._send_r = self.read_if.r_channel.send
        self._send_b = self.write_if.b_channel.send
        self.read_if.r_channel.send = self._send_read_response
        self.write_if.b_channel.send = self._send_write_response

    def _read_beat(self, address, length):
        self._rresp = self.faults.get(address, AxiResp.OKAY)
        if self._rresp != AxiResp.OKAY:
            return bytes(length)
        return self.read(address, length)

    def _write_bytes(self, address, data):
        row = address - address % self.write_if.byte_lanes
        if row in self.faults:
            self._bresp = self.faults[row]
        else:
            self.write(address, data)

    async def _send_read_response(self, beat):
        if self._rresp != AxiResp.OKAY:
            beat.rresp = self._rresp
        await self._send_r(beat)

    async def _send_write_response(self, response):
        if self._bresp != AxiResp.OKAY:
            response.bresp = self._bresp
            self._bresp = AxiResp.OKAY
        await self._send_b(response)


class Channel:
    """Cache public port handles and sample the payload only while VALID is high."""

    def __init__(self, bus, name, fields):
        self.valid = getattr(bus, name + "valid")
        self.ready = getattr(bus, name + "ready")
        self.fields = [getattr(bus, name + field) for field in fields.split()]

    def sample(self):
        ready = int(self.ready.value)
        if self.valid.value:
            return tuple(int(field.value) for field in self.fields), ready
        return None, ready


class AxiTB:
    """Task drivers supply the command signals and implement program and launch."""

    @staticmethod
    def geometry(dut):
        return Geometry.from_dut(dut)

    def __init__(self, dut, *, cmd_start, cmd_done, cmd_resp):
        self.dut = dut
        self.cmd_start = cmd_start
        self.cmd_done = cmd_done
        self.cmd_resp = cmd_resp
        self.g = self.geometry(dut)
        bus = AxiBus.from_prefix(dut, "m_axi")
        self.ram = FaultInjectingRam(bus, dut.clk, dut.rst_n, reset_active_level=False,
                                     size=self.g.memory_size)
        self.ram.read_if.log.setLevel(logging.WARNING)
        pkg = cocotb.packages.syst_array_pkg
        self.error_masks = {
            "A": int(pkg.CMD_RESP_ERR_RD_A.value),
            "B": int(pkg.CMD_RESP_ERR_RD_B.value),
            "C": int(pkg.CMD_RESP_ERR_WR_C.value),
        }
        self.axi_ports = {
            "ar": Channel(bus.read.ar, "ar", "addr len size burst id"),
            "r": Channel(bus.read.r, "r", "id last resp"),
            "aw": Channel(bus.write.aw, "aw", "addr len size burst id"),
            "w": Channel(bus.write.w, "w", "data strb last"),
            "b": Channel(bus.write.b, "b", "id resp"),
        }
        self.slave = {
            "ar": self.ram.read_if.ar_channel, "r": self.ram.read_if.r_channel,
            "aw": self.ram.write_if.aw_channel, "w": self.ram.write_if.w_channel,
            "b": self.ram.write_if.b_channel,
        }
        self.axi_stalled = {}
        self.pending_reads = defaultdict(deque)   # RID -> requested beats in issue order
        self.write_addresses = deque()    # W may arrive before its AW
        self.write_data = deque()
        self.responses = defaultdict(deque)  # BID -> expected responses in burst order
        self.pending = self.active = None
        self.command_info = "idle"
        self.observed_resp = 0
        self.starts = self.completions = 0
        self.cycle = self.started_at = self.done_at = 0
        self.r_beats = self.b_responses = 0
        self.last_b = None
        self.last_event = "reset"
        self.last_progress = 0
        default_timeout = max(NO_PROGRESS_CYCLES, IDLE_OBSERVATION_CYCLES * self.g.n)
        self.watchdog = int(os.getenv("TB_WATCHDOG_CYCLES", default_timeout))
        if self.watchdog < 1:
            raise ValueError("TB_WATCHDOG_CYCLES must be positive")

    def location(self, detail):
        return (f"cycle {self.cycle}, command {self.starts} ({self.pending or self.command_info}), "
                f"COCOTB_RANDOM_SEED={REGRESSION_SEED}, {detail}. "
                f"Last transfer: {self.last_event}")

    def transferred(self, detail):
        self.last_event = f"cycle {self.cycle} {detail}"
        self.last_progress = self.cycle

    def directed(self, rows, *, placements=None, variant=0):
        bases = self.g.layout((rows, self.g.n, rows), placements)
        a, b = directed_matrices(self.g, rows, variant)
        return prepare(self.ram, self.g, bases, a, b)

    async def start(self):
        dut = self.dut
        dut.rst_n.value = 0
        dut._log.info("Geometry %s, COCOTB_RANDOM_SEED=%d", self.g, REGRESSION_SEED)
        Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start(start_high=False)
        for _ in range(RESET_CYCLES):
            await RisingEdge(dut.clk)
            await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        await self.tick()

    async def issue(self, cmd, *, decoy=None, faults=()):
        await self.program(cmd.arguments)
        await self.launch(cmd, decoy=decoy, faults=faults)

    def expect(self, cmd, faults):
        """Each fault selects a (matrix, row index, AXI error) in a disjoint layout."""
        assert self.active is None and self.pending is None, self.location("overlapping commands")
        self.pending = cmd
        self.ram.faults = {getattr(cmd, matrix.lower()) + row * self.g.row_bytes: code
                           for matrix, row, code in faults}

    def observe_start(self):
        assert self.pending is not None, self.location("unexpected or repeated cmd_start")
        self.active, self.pending = self.pending, None
        self.command_info = str(self.active)  # Keep the addresses for subsequent STATUS checks.
        self.starts += 1
        self.started_at = self.cycle
        self.transferred("cmd_start")
        self.last_b = None
        self.observed_resp = 0
        self.partial_write = None
        self.burst_resp = AxiResp.OKAY
        self.dut._log.info("Command %d at cycle %d: %s", self.starts, self.cycle, self.active)

    def burst_addresses(self, channel, payload):
        base, length, size, burst, txn_id = payload
        beats = length + 1
        step = self.g.row_bytes
        info = f"{channel.upper()} id={txn_id} base={base:#x} beats={beats} size={size} burst={burst}"
        assert beats <= self.g.burst, self.location(f"{info} exceeds L={self.g.burst}")
        assert (1 << size) == step and base % step == 0, self.location(f"{info}, expected whole rows")
        assert burst in (AxiBurstType.FIXED, AxiBurstType.INCR, AxiBurstType.WRAP), self.location(info)
        if burst == AxiBurstType.WRAP:
            assert beats > 1 and beats & (beats - 1) == 0, self.location(f"invalid WRAP length: {info}")
        span = beats * step
        wrap_base = base // span * span
        addresses = []
        for i in range(beats):
            address = base
            if burst == AxiBurstType.INCR:
                address += i * step
            elif burst == AxiBurstType.WRAP:
                address = wrap_base + (base - wrap_base + i * step) % span
            assert base // AXI_PAGE_BYTES == (address + step - 1) // AXI_PAGE_BYTES, self.location(
                f"{info} crosses a 4 KiB boundary at {address:#x}")
            addresses.append(address)
        cmd = self.active
        ranges = [(cmd.c, cmd.rows)] if channel == "aw" else [(cmd.a, cmd.rows), (cmd.b, self.g.n)]
        first, end = min(addresses), max(addresses) + step
        assert any(start <= first and end <= start + rows * step for start, rows in ranges), (
            self.location(f"{info}, [{first:#x}, {end:#x}) outside allocated range"))
        self.transferred(info)
        return addresses

    def accept_r(self, payload):
        txn_id, last, resp = payload
        assert self.pending_reads[txn_id], self.location(f"R without AR for id={txn_id}")
        address, expected_last = self.pending_reads[txn_id].popleft()
        cmd = self.active
        expected_resp = self.ram.faults.get(address, AxiResp.OKAY)
        assert last == expected_last and resp == expected_resp, self.location(
            f"R id={txn_id} addr={address:#x} last={last} expected_last={expected_last} "
            f"resp={resp} expected_resp={expected_resp}")
        # A and B may share rows. Fault tests always use disjoint matrices.
        if cmd.a <= address < cmd.a + cmd.rows * self.g.row_bytes:
            cmd.a_received.add(address)
        is_b = cmd.b <= address < cmd.b + self.g.n * self.g.row_bytes
        if is_b:
            cmd.b_received.add(address)
        if resp in AXI_ERRORS:
            self.observed_resp |= self.error_masks["B" if is_b else "A"]
        self.r_beats += 1
        self.transferred(f"R id={txn_id} addr={address:#x} last={last}")

    def match_writes(self):
        while self.write_addresses and self.write_data:
            address, txn_id, expected_last = self.write_addresses.popleft()
            strb, last = self.write_data.popleft()
            if strb != (1 << self.g.row_bytes) - 1 and self.partial_write is None:
                self.partial_write = self.location(f"W addr={address:#x} strb={strb:#x}")
            assert last == expected_last, self.location(
                f"W addr={address:#x} last={last} expected={expected_last}")
            self.active.c_written.add(address)
            if strb and address in self.ram.faults:
                self.burst_resp = self.ram.faults[address]
            if last:
                self.responses[txn_id].append(self.burst_resp)
                self.burst_resp = AxiResp.OKAY
            self.transferred(f"W addr={address:#x} last={last}")

    def check_success(self, cmd):
        assert self.last_b is not None and self.last_b < self.cycle, self.location(
            f"done before or on final B handshake, last B cycle={self.last_b}")
        assert self.partial_write is None, self.partial_write
        assert len(cmd.a_received) == cmd.rows, self.location(
            f"done with {len(cmd.a_received)}/{cmd.rows} A rows")
        assert len(cmd.c_written) == cmd.rows, self.location(
            f"done with {len(cmd.c_written)}/{cmd.rows} C rows written")
        assert len(cmd.b_received) == self.g.n, self.location(
            f"done with {len(cmd.b_received)}/{self.g.n} B rows")
        actual = self.ram.read(cmd.c, cmd.rows * self.g.row_bytes)
        expected = matrix_bytes(cmd.expected, self.g)
        if actual != expected:
            byte = next(i for i, (x, y) in enumerate(zip(actual, expected)) if x != y)
            row = byte // self.g.row_bytes
            offset = row * self.g.row_bytes
            word = int.from_bytes(actual[offset:offset + self.g.row_bytes], "little")
            got = unpack_row(word, self.g.n, self.g.width)
            raise AssertionError(self.location(
                f"C[{row}] at {cmd.c + offset:#x}, expected {cmd.expected[row]}, got {got}"))

    def complete(self):
        reported = int(self.cmd_resp.value)
        assert reported == self.observed_resp, self.location(
            f"cmd_resp={reported:#x}, expected {self.observed_resp:#x} from accepted R/B responses")
        assert not self.ram.faults or self.observed_resp, self.location(
            f"none of the requested AXI errors were exercised: {self.ram.faults}")
        assert not any(self.pending_reads.values()), self.location("done with outstanding R beats")
        assert not (self.write_addresses or self.write_data or self.responses), self.location(
            f"done with {len(self.write_addresses)} pending W beats, {len(self.write_data)} "
            f"unmatched W beats, pending B responses={dict(self.responses)}")
        assert not self.axi_stalled, self.location(f"done with stalled AXI offers {self.axi_stalled}")
        if self.observed_resp == 0:
            self.check_success(self.active)
        self.completions += 1
        self.done_at = self.cycle
        self.active = None

    def check_stall(self, stalled, name, payload, ready):
        if name in stalled:
            assert payload == stalled[name], self.location(
                f"{name.upper()} changed during stall: {stalled[name]} -> {payload}")
        if payload is not None and not ready:
            stalled[name] = payload
        else:
            stalled.pop(name, None)

    def observe(self):
        sample = {name: port.sample() for name, port in self.axi_ports.items()}
        if self.cmd_start.value:
            self.observe_start()
        for name in ("ar", "aw", "w"):
            payload, ready = sample[name]
            self.check_stall(self.axi_stalled, name, payload, ready)
            if self.active is None:
                assert payload is None, self.location(f"{name.upper()}VALID in idle")

        # Check VALID before crediting R on this edge, even if neither write channel is ready.
        cmd = self.active
        aw, awready = sample["aw"]
        w, wready = sample["w"]
        if cmd and len(cmd.b_received) < self.g.n:
            assert aw is None and w is None, self.location(
                f"AWVALID/READY={int(aw is not None)}/{awready}, "
                f"WVALID/READY={int(w is not None)}/{wready} "
                f"with only {len(cmd.b_received)}/{self.g.n} distinct B rows received")

        transfers = {name: payload for name, (payload, ready) in sample.items()
                     if payload is not None and ready}
        if "ar" in transfers:
            ar = transfers["ar"]
            addresses = self.burst_addresses("ar", ar)
            self.pending_reads[ar[-1]].extend((addr, i == len(addresses) - 1)
                                              for i, addr in enumerate(addresses))
        if "r" in transfers:
            self.accept_r(transfers["r"])
        if "aw" in transfers:
            addresses = self.burst_addresses("aw", aw)
            self.write_addresses.extend((addr, aw[-1], i == len(addresses) - 1)
                                        for i, addr in enumerate(addresses))
        if "w" in transfers:
            self.write_data.append(w[1:])
            self.transferred(f"W last={w[-1]}")
        self.match_writes()
        if "b" in transfers:
            txn_id, resp = transfers["b"]
            assert self.responses[txn_id], self.location(
                f"unexpected B id={txn_id} resp={resp}, pending={dict(self.responses)}")
            expected_resp = self.responses[txn_id].popleft()
            assert resp == expected_resp, self.location(
                f"B id={txn_id} resp={resp} expected_resp={expected_resp}")
            if resp in AXI_ERRORS:
                self.observed_resp |= self.error_masks["C"]
            if not self.responses[txn_id]:
                del self.responses[txn_id]
            self.b_responses += 1
            self.last_b = self.cycle
            self.transferred(f"B id={txn_id}")
        if self.cmd_done.value:
            assert cmd is not None, self.location("unexpected or repeated cmd_done in idle")
            self.complete()
        if self.active:
            if self.cycle - self.last_progress >= self.watchdog:
                ports = " ".join(f"{name.upper()}={int(data is not None)}/{ready}"
                                 for name, (data, ready) in sample.items())
                raise AssertionError(self.location(
                    f"no handshake for {self.watchdog} cycles, VALID/READY {ports}, "
                    f"{len(cmd.b_received)}/{self.g.n} B rows, {len(cmd.c_written)}/{cmd.rows} "
                    f"C rows, pending B responses={dict(self.responses)}"))
            assert self.cycle - self.started_at < self.watchdog * (cmd.rows + self.g.n), self.location(
                "command watchdog with continuing bus traffic")

    async def sample_edge(self):
        """Sample both interfaces after falling-edge drives have settled."""
        await ReadOnly()
        self.cycle += 1
        self.observe()
        await RisingEdge(self.dut.clk)

    async def tick(self):
        await self.sample_edge()
        await FallingEdge(self.dut.clk)

    async def wait_completion(self):
        while self.active is not None:
            await self.tick()

    async def wait_done(self):
        await self.wait_completion()

    async def idle(self, cycles):
        for _ in range(cycles):
            await self.tick()

    async def finish(self, commands=1):
        await self.wait_done()
        await self.idle(IDLE_OBSERVATION_CYCLES)
        assert self.starts == self.completions == commands, self.location(
            f"starts={self.starts} completions={self.completions} expected={commands}")
        assert self.pending is None, self.location("command never launched")
