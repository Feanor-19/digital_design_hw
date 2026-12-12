import logging
from dataclasses import dataclass

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge
from cocotbext.axi import AxiLiteBus, AxiResp
from cocotbext.axi.axil_channels import (
    AxiLiteARSource, AxiLiteARTransaction, AxiLiteAWSource, AxiLiteAWTransaction,
    AxiLiteBSink, AxiLiteRSink, AxiLiteWSource, AxiLiteWTransaction,
)

from syst_array import CLK_PERIOD_PS


ARG_NAMES = ("ADDR_A", "ADDR_B", "ADDR_C", "NUM_ROWS")
MIN_LATENCY = 12
TIMEOUT_CYCLES = 256
# At discovery this is the seed accepted by COCOTB_RANDOM_SEED on a rerun.
REGRESSION_SEED = cocotb.RANDOM_SEED


@dataclass(frozen=True)
class Field:
    lsb: int
    width: int

    @property
    def mask(self):
        return ((1 << self.width) - 1) << self.lsb

    def encode(self, value):
        return (value << self.lsb) & self.mask

    def decode(self, word):
        return (word & self.mask) >> self.lsb


class RegisterMap:
    def __init__(self):
        pkg = cocotb.packages.syst_array_pkg

        def constant(name):
            return int(getattr(pkg, name).value)

        def field(name):
            return Field(constant(f"{name}_LSB"), constant(f"{name}_W"))

        self.window = 1 << constant("REG_ADDR_W")
        self.word_mask = (1 << constant("REG_DATA_W")) - 1
        self.lanes = constant("REG_STRB_W")
        self.full_strb = (1 << self.lanes) - 1
        self.offset = {name: constant(f"{name}_OFFSET")
                       for name in ("CTRL", "STATUS", "HW_CONFIG", *ARG_NAMES)}
        self.arg_field = {name: field(f"{name}_VALUE") for name in ARG_NAMES}
        self.write_mask = {name: constant(f"{name}_SW_MASK") for name in ARG_NAMES}
        start_bit = constant("CTRL_START_BITPOS")
        self.start = 1 << start_bit
        self.start_strb = 1 << (start_bit // 8)
        self.busy = field("STATUS_BUSY")
        self.done = field("STATUS_DONE")
        self.resp = field("STATUS_RESP")
        self.arr_size = field("HW_CONFIG_ARR_SIZE")
        self.max_rows = field("HW_CONFIG_MAX_NUM_ROWS")
        self.okay = constant("CMD_RESP_OKAY")
        self.errors = tuple(constant(f"CMD_RESP_ERR_{op}") for op in ("RD_A", "RD_B", "WR_C"))
        self.cmd_mask = (1 << constant("CMD_RESP_W")) - 1


class CommandExecutor:
    """Sample command pins on a launch and drive one completion after its latency."""

    def __init__(self, dut, regs):
        self.dut = dut
        self.regs = regs
        self.samples = []
        self.completions = 0
        self.expected = None
        self.due = None
        self.response = regs.okay
        self.hold = False

    @property
    def idle(self):
        return self.expected is None and self.due is None

    def expect(self, arguments, response, delay, hold):
        assert self.idle and delay >= MIN_LATENCY
        self.expected = arguments
        self.response = response
        self.delay = delay
        self.hold = hold

    def drive(self, cycle):
        done = self.due is not None and cycle >= self.due and not self.hold
        self.dut.i_cmd_done.value = int(done)
        # A capture one clock early or late sees the complement.
        self.dut.i_cmd_resp.value = self.response if done else self.response ^ self.regs.cmd_mask

    def sample(self, cycle):
        if self.dut.o_cmd_start.value:
            args = tuple(int(getattr(self.dut, f"o_cmd_{name.lower()}").value) for name in ARG_NAMES)
            assert args == self.expected, (
                f"cycle {cycle}, launch {len(self.samples) + 1}: pins {args}, expected {self.expected}"
            )
            self.samples.append(args)
            self.expected = None
            self.due = cycle + self.delay
        if self.dut.i_cmd_done.value:
            self.completions += 1
            self.due = None


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.regs = RegisterMap()
        self.executor = CommandExecutor(dut, self.regs)
        self.arr_size = int(dut.ARR_SIZE.value)
        self.max_rows = (1 << int(dut.NUM_ROWS_W.value)) - 1
        self.hw_config = (self.regs.arr_size.encode(self.arr_size)
                          | self.regs.max_rows.encode(self.max_rows))
        csr_addr_width = min(self.regs.arg_field[name].width for name in ARG_NAMES[:3])
        self.address_space = 1 << min(len(dut.o_cmd_addr_a), csr_addr_width)
        self.alias = self.regs.window if self.regs.window < 1 << len(dut.s_axil_araddr) else 0

        bus = AxiLiteBus.from_prefix(dut, "s_axil")
        clock_reset = (dut.clk, dut.rst_n, False)
        self.aw = AxiLiteAWSource(bus.write.aw, *clock_reset)
        self.w = AxiLiteWSource(bus.write.w, *clock_reset)
        self.b = AxiLiteBSink(bus.write.b, *clock_reset)
        self.ar = AxiLiteARSource(bus.read.ar, *clock_reset)
        self.r = AxiLiteRSink(bus.read.r, *clock_reset)
        self.channels = {"aw": self.aw, "w": self.w, "b": self.b, "ar": self.ar, "r": self.r}
        for channel in self.channels.values():
            channel.log.setLevel(logging.WARNING)

        self.shadow = {}
        self.cycle = 0
        self.reads = self.writes = 0
        self.transfers = dict.fromkeys(self.channels, 0)
        self.stalled = {}
        self.start_write = 0

    def where(self, detail):
        return (f"cycle {self.cycle}, launches {len(self.executor.samples)}, "
                f"COCOTB_RANDOM_SEED={REGRESSION_SEED}: {detail}")

    async def start(self):
        self.dut.rst_n.value = 0
        self.dut.i_cmd_done.value = 0
        self.dut.i_cmd_resp.value = self.regs.okay
        Clock(self.dut.clk, CLK_PERIOD_PS, unit="ps").start(start_high=False)
        for _ in range(4):
            await RisingEdge(self.dut.clk)
            await FallingEdge(self.dut.clk)
        self.dut.rst_n.value = 1
        await self.tick()

    def observe_axi(self):
        for name, sink, fields in (("r", self.r, ("rdata", "rresp")), ("b", self.b, ("bresp",))):
            payload = None
            if sink.valid.value:
                payload = tuple(getattr(sink.bus, field).value for field in fields)
                requests = (self.transfers["ar"] if name == "r"
                            else min(self.transfers["aw"], self.transfers["w"]))
                assert self.transfers[name] < requests, self.where(f"unexpected {name.upper()} response")
            if name in self.stalled:
                assert payload == self.stalled[name], self.where(
                    f"{name.upper()} changed during stall: {self.stalled[name]} -> {payload}")
            if payload is not None and not sink.ready.value:
                self.stalled[name] = payload
            else:
                self.stalled.pop(name, None)
        for name, channel in self.channels.items():
            if channel.valid.value and channel.ready.value:
                self.transfers[name] += 1
        if self.dut.o_cmd_start.value:
            assert min(self.transfers["aw"], self.transfers["w"]) >= self.start_write, self.where(
                "o_cmd_start before both halves of the CTRL write were accepted")

    async def tick(self):
        """Drive at falling edge and sample settled pins for the upcoming rising edge."""
        self.cycle += 1
        self.executor.drive(self.cycle)
        await ReadOnly()
        self.executor.sample(self.cycle)
        self.observe_axi()
        await RisingEdge(self.dut.clk)
        await FallingEdge(self.dut.clk)

    async def idle(self, cycles):
        for _ in range(cycles):
            await self.tick()

    async def wait_for(self, condition, detail):
        deadline = self.cycle + TIMEOUT_CYCLES
        while not condition():
            assert self.cycle < deadline, self.where(
                f"timeout waiting for {detail}, transfers {self.transfers}")
            await self.tick()

    async def write(self, address, data, strb=None, *, expect=AxiResp.OKAY, skew=0, b_stall=0):
        if strb is None:
            strb = self.regs.full_strb
        if b_stall:
            self.b.pause = True
            await self.wait_for(lambda: not self.b.ready.value, "BREADY low")

        aw = AxiLiteAWTransaction(awaddr=address)
        w = AxiLiteWTransaction(wdata=data, wstrb=strb)
        # Schedule the second VALID independently of the first channel's READY.
        self.writes += 1
        if skew < 0:
            self.w.send_nowait(w)
            await self.idle(-skew)
            self.aw.send_nowait(aw)
        else:
            self.aw.send_nowait(aw)
            await self.idle(skew)
            self.w.send_nowait(w)

        if b_stall:
            await self.wait_for(lambda: self.b.valid.value, f"BVALID for {address:#x}")
            await self.idle(b_stall)
            self.b.pause = False
        await self.wait_for(lambda: not self.b.empty(), f"B response for {address:#x}")
        resp = int(self.b.recv_nowait().bresp)
        assert resp == expect, self.where(
            f"write {address:#x} data={data:#x} strb={strb:#x}: BRESP={resp}, expected {expect.name}")

    def request_read(self, address):
        self.reads += 1
        self.ar.send_nowait(AxiLiteARTransaction(araddr=address))

    async def read_response(self, address, expect=AxiResp.OKAY):
        await self.wait_for(lambda: not self.r.empty(), f"R response for {address:#x}")
        txn = self.r.recv_nowait()
        resp = int(txn.rresp)
        assert resp == expect, self.where(f"read {address:#x}: RRESP={resp}, expected {expect.name}")
        if expect == AxiResp.OKAY:
            return int(txn.rdata)

    async def read(self, address, *, expect=AxiResp.OKAY):
        self.request_read(address)
        return await self.read_response(address, expect)

    async def write_arg(self, name, data, strb=None, *, alias=0, **timing):
        reg = self.regs
        strb = reg.full_strb if strb is None else strb
        await self.write(reg.offset[name] | alias, data, strb, **timing)
        enabled = sum(0xff << (8 * i) for i in range(reg.lanes) if strb & (1 << i))
        mask = enabled & reg.write_mask[name]
        # Each test initializes its shadow with a full write before any partial updates.
        old = 0 if strb == reg.full_strb else self.shadow[name]
        self.shadow[name] = (old & ~mask) | (data & mask)

    async def check_arg(self, name, *, alias=0):
        word = await self.read(self.regs.offset[name] | alias)
        assert word == self.shadow[name], self.where(
            f"{name} read {word:#x}, expected {self.shadow[name]:#x}")

    async def check_hw_config(self, *, alias=0):
        word = await self.read(self.regs.offset["HW_CONFIG"] | alias)
        assert word == self.hw_config, self.where(f"HW_CONFIG={word:#x}, expected {self.hw_config:#x}")

    def arguments(self, rows, rng):
        # A, B and C occupy separate slots aligned to a 16-beat burst of 16-bit elements.
        rows_per_slot = ((max(rows, self.arr_size) + 15) // 16) * 16
        slot_bytes = rows_per_slot * self.arr_size * 2
        slots = rng.sample(range(self.address_space // slot_bytes), 3)
        return (*(slot * slot_bytes for slot in slots), rows)

    async def program(self, arguments, **timing):
        for name, value in zip(ARG_NAMES, arguments):
            await self.write_arg(name, self.regs.arg_field[name].encode(value), **timing)

    async def launch(self, arguments, response, *, delay=MIN_LATENCY, hold=False,
                     data=None, strb=None, alias=0, **timing):
        self.start_write = self.writes + 1
        self.executor.expect(arguments, response, delay, hold)
        await self.write(self.regs.offset["CTRL"] | alias, self.regs.start if data is None else data,
                         strb, **timing)

    def check_status(self, word, *, busy=False, response=None):
        reg = self.regs
        expected = reg.busy.encode(busy) | reg.done.encode(response is not None)
        mask = reg.word_mask
        if response is None:
            mask &= ~reg.resp.mask
        else:
            expected |= reg.resp.encode(response)
        assert word & mask == expected, self.where(
            f"STATUS={word:#x}, expected {expected:#x} under mask {mask:#x}")

    async def expect_status(self, **expected):
        self.check_status(await self.read(self.regs.offset["STATUS"]), **expected)

    async def poll_done(self, response):
        deadline = self.cycle + TIMEOUT_CYCLES
        while self.cycle < deadline:
            word = await self.read(self.regs.offset["STATUS"])
            if self.regs.done.decode(word):
                self.check_status(word, response=response)
                assert self.executor.idle, self.where("STATUS.DONE before the executor completed")
                return
            self.check_status(word, busy=True)
        raise AssertionError(self.where("timeout polling STATUS.DONE"))

    async def finish(self, commands):
        await self.idle(MIN_LATENCY)
        assert len(self.executor.samples) == self.executor.completions == commands, self.where(
            f"expected {commands} commands, observed {self.executor.completions} completions")
        expected = dict(aw=self.writes, w=self.writes, b=self.writes, ar=self.reads, r=self.reads)
        assert self.transfers == expected, self.where(f"handshakes {self.transfers}, expected {expected}")
