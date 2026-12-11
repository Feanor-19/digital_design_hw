import logging
import os
from collections import Counter, defaultdict, deque

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer
from cocotbext.axi import AxiBus, AxiBurstType, AxiRam, AxiResp

from matrices import AXI_PAGE_BYTES, Geometry, directed_matrices, matrix_bytes, prepare
from syst_array import CLK_PERIOD_PS, unpack_row


RESET_CYCLES = 3
IDLE_OBSERVATION_CYCLES = 32
NO_PROGRESS_CYCLES = 1024  # Simulation watchdog, in cycles without a handshake.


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


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.g = Geometry.from_dut(dut)
        bus = AxiBus.from_prefix(dut, "m_axi")
        self.ram = AxiRam(bus, dut.clk, dut.rst_n, reset_active_level=False,
                          size=self.g.memory_size)
        self.ram.read_if.log.setLevel(logging.WARNING)
        self.channels = {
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
        self.stalled = {}
        self.reads = defaultdict(deque)   # RID -> requested beats in issue order
        self.write_addresses = deque()    # W may arrive before its AW
        self.write_data = deque()
        self.responses = Counter()        # Completed write bursts awaiting BID
        self.active = None
        self.starts = self.completions = 0
        self.cycle = self.started_at = self.done_at = 0
        self.r_beats = self.b_responses = 0
        self.last_b = None
        self.last_event = "reset"
        self.last_progress = 0
        self.first_violation = None
        default_timeout = max(NO_PROGRESS_CYCLES, IDLE_OBSERVATION_CYCLES * self.g.n)
        self.watchdog = int(os.getenv("TB_WATCHDOG_CYCLES", default_timeout))
        if self.watchdog < 1:
            raise ValueError("TB_WATCHDOG_CYCLES must be positive")

    def location(self, detail):
        return (f"cycle {self.cycle}, command {self.starts} ({self.active}), {detail}. "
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
        dut.i_cmd_start.value = 0
        self.drive_fields(0, 0, 0, 0)
        dut._log.info("Geometry %s, test seed %d", self.g, cocotb.RANDOM_SEED)
        Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start(start_high=True)
        for _ in range(RESET_CYCLES):
            await RisingEdge(dut.clk)
            await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        await self.tick()

    def drive_fields(self, a, b, c, rows):
        self.dut.i_cmd_addr_a.value = a
        self.dut.i_cmd_addr_b.value = b
        self.dut.i_cmd_addr_c.value = c
        self.dut.i_cmd_num_rows.value = rows

    async def issue(self, cmd, *, decoy=None):
        assert self.active is None
        self.active = cmd
        self.last_b = None
        self.started_at = self.last_progress = self.cycle + 1
        self.dut._log.info("Issue command %d at cycle %d: %s", self.starts + 1, self.started_at, cmd)
        self.drive_fields(cmd.a, cmd.b, cmd.c, cmd.rows)
        self.dut.i_cmd_start.value = 1
        await self.tick(decoy=decoy)
        self.dut.i_cmd_start.value = 0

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

    def read_response(self, payload):
        txn_id, last, resp = payload
        assert self.reads[txn_id], self.location(f"R without AR for id={txn_id}")
        cmd, address, expected_last = self.reads[txn_id].popleft()
        assert last == expected_last and resp == AxiResp.OKAY, self.location(
            f"R id={txn_id} addr={address:#x} last={last} expected_last={expected_last} resp={resp}")
        if cmd.b <= address < cmd.b + self.g.n * self.g.row_bytes:
            cmd.b_received.add(address)
        self.r_beats += 1
        self.transferred(f"R id={txn_id} addr={address:#x} last={last}")

    def match_writes(self):
        while self.write_addresses and self.write_data:
            address, txn_id, expected_last = self.write_addresses.popleft()
            strb, last = self.write_data.popleft()
            assert strb == (1 << self.g.row_bytes) - 1, self.location(
                f"W addr={address:#x} strb={strb:#x}")
            assert last == expected_last, self.location(
                f"W addr={address:#x} last={last} expected={expected_last}")
            self.active.c_written.add(address)
            if last:
                self.responses[txn_id] += 1
            self.transferred(f"W addr={address:#x} last={last}")

    def complete(self):
        cmd = self.active
        assert self.last_b is not None and self.last_b < self.cycle, self.location(
            f"done before or on final B handshake, last B cycle={self.last_b}")
        assert not (self.write_addresses or self.write_data or self.responses), self.location(
            f"done with {len(self.write_addresses)} pending W beats, {len(self.write_data)} "
            f"unmatched W beats, pending B responses={dict(self.responses)}")
        assert "aw" not in self.stalled and "w" not in self.stalled, self.location(
            "done while a write is still being offered")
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
        self.completions += 1
        self.done_at = self.cycle
        self.active = None

    def observe(self):
        sample = {name: port.sample() for name, port in self.channels.items()}
        done = int(self.dut.o_cmd_done.value)
        start = int(self.dut.i_cmd_start.value)
        if start:
            assert self.active is not None and self.started_at == self.cycle, self.location(
                "unexpected start")
            self.starts += 1
        for name in ("ar", "aw", "w"):
            payload, ready = sample[name]
            if name in self.stalled:
                assert payload == self.stalled[name], self.location(
                    f"{name.upper()} changed during stall: {self.stalled[name]} -> {payload}")
            if payload is not None and not ready:
                self.stalled[name] = payload
            else:
                self.stalled.pop(name, None)
            if self.active is None:
                assert payload is None, self.location(f"{name.upper()}VALID in idle")

        # Check VALID before crediting R on this edge, even if neither write channel is ready.
        cmd = self.active
        aw, awready = sample["aw"]
        w, wready = sample["w"]
        if cmd and len(cmd.b_received) < self.g.n and (aw is not None or w is not None):
            if self.first_violation is None:
                self.first_violation = self.location(
                    f"AWVALID/READY={int(aw is not None)}/{awready}, "
                    f"WVALID/READY={int(w is not None)}/{wready} "
                    f"with only {len(cmd.b_received)}/{self.g.n} distinct B rows received")
                self.dut._log.error(self.first_violation)

        transfers = {name: payload for name, (payload, ready) in sample.items()
                     if payload is not None and ready}
        if "ar" in transfers:
            ar = transfers["ar"]
            addresses = self.burst_addresses("ar", ar)
            self.reads[ar[-1]].extend((cmd, addr, i == len(addresses) - 1)
                                      for i, addr in enumerate(addresses))
        if "r" in transfers:
            self.read_response(transfers["r"])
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
            assert self.responses[txn_id] and resp == AxiResp.OKAY, self.location(
                f"unexpected B id={txn_id} resp={resp}, pending={dict(self.responses)}")
            self.responses[txn_id] -= 1
            if not self.responses[txn_id]:
                del self.responses[txn_id]
            self.b_responses += 1
            self.last_b = self.cycle
            self.transferred(f"B id={txn_id}")
        if done:
            assert cmd is not None, self.location("unexpected or repeated o_cmd_done in idle")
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

    async def tick(self, *, decoy=None):
        """Drive at falling edge, sample settled ports for the upcoming rising edge."""
        await ReadOnly()
        self.cycle += 1
        self.observe()
        await RisingEdge(self.dut.clk)
        if decoy is not None:
            await Timer(1, unit="step")  # Change command pins just after the sampling edge.
            self.drive_fields(decoy.a, decoy.b, decoy.c, decoy.rows)
            self.dut.i_cmd_start.value = 0
        await FallingEdge(self.dut.clk)

    async def wait_done(self):
        while self.active is not None:
            await self.tick()
        return self.done_at

    async def idle(self, cycles):
        for _ in range(cycles):
            await self.tick()

    async def finish(self, commands=1):
        await self.wait_done()
        await self.idle(IDLE_OBSERVATION_CYCLES)
        assert self.starts == self.completions == commands, self.location(
            f"starts={self.starts} completions={self.completions} expected={commands}")
        assert self.first_violation is None, self.first_violation
