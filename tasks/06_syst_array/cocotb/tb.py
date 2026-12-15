import logging
from dataclasses import dataclass, replace

import cocotb
from cocotbext.axi import AxiLiteBus, AxiResp
from cocotbext.axi.axil_channels import (
    AxiLiteARSource, AxiLiteARTransaction, AxiLiteAWSource, AxiLiteAWTransaction,
    AxiLiteBSink, AxiLiteRSink, AxiLiteWSource, AxiLiteWTransaction,
)

from syst_array_axi import AxiTB


ARG_NAMES = ("ADDR_A", "ADDR_B", "ADDR_C", "NUM_ROWS")
AXIL_TIMEOUT_CYCLES = 256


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


class TB(AxiTB):
    """Drive AXI4-Lite and observe the controller-to-master interface passively."""

    @staticmethod
    def geometry(dut):
        g = AxiTB.geometry(dut)
        # A wider AXI bus does not extend the address fields in the CSRs.
        addr_bits = int(cocotb.packages.syst_array_pkg.ADDR_A_VALUE_W.value)
        return replace(g, addr_width=min(g.addr_width, addr_bits))

    def __init__(self, dut):
        top = dut.u_top
        super().__init__(dut, cmd_start=top.cmd_start, cmd_done=top.cmd_done, cmd_resp=top.cmd_resp)
        self.cmd_args = [getattr(top, f"cmd_{name.lower()}") for name in ARG_NAMES]
        self.regs = RegisterMap()
        self.hw_config = (self.regs.arr_size.encode(self.g.n)
                          | self.regs.max_rows.encode(self.g.max_rows))
        self.alias = self.regs.window if self.regs.window < 1 << len(dut.s_axil_araddr) else 0

        bus = AxiLiteBus.from_prefix(dut, "s_axil")
        clock_reset = (dut.clk, dut.rst_n, False)
        self.aw = AxiLiteAWSource(bus.write.aw, *clock_reset)
        self.w = AxiLiteWSource(bus.write.w, *clock_reset)
        self.b = AxiLiteBSink(bus.write.b, *clock_reset)
        self.ar = AxiLiteARSource(bus.read.ar, *clock_reset)
        self.r = AxiLiteRSink(bus.read.r, *clock_reset)
        self.axil = {"aw": self.aw, "w": self.w, "b": self.b, "ar": self.ar, "r": self.r}
        for channel in self.axil.values():
            channel.log.setLevel(logging.WARNING)

        self.shadow = {}
        self.reads = self.writes = 0
        self.transfers = dict.fromkeys(self.axil, 0)
        self.axil_stalled = {}
        self.start_write = 0
        self.reported = 0

    def observe_start(self):
        super().observe_start()
        assert min(self.transfers["aw"], self.transfers["w"]) >= self.start_write, self.location(
            "cmd_start before both halves of the CTRL write were accepted")
        sampled = tuple(int(pin.value) for pin in self.cmd_args)
        stored = tuple(self.regs.arg_field[name].decode(self.shadow[name]) for name in ARG_NAMES)
        assert sampled == stored == self.active.arguments, self.location(
            f"command pins {sampled}, programmed {stored}, expected {self.active.arguments}")

    def observe(self):
        for name, sink, fields in (("r", self.r, ("rdata", "rresp")), ("b", self.b, ("bresp",))):
            payload = None
            if sink.valid.value:
                payload = tuple(getattr(sink.bus, field).value for field in fields)
                requests = (self.transfers["ar"] if name == "r"
                            else min(self.transfers["aw"], self.transfers["w"]))
                assert self.transfers[name] < requests, self.location(f"unexpected {name.upper()} response")
                if name == "r" and name not in self.axil_stalled:
                    self.r_offered_at = self.cycle
            self.check_stall(self.axil_stalled, name, payload, sink.ready.value)
        for name, channel in self.axil.items():
            if channel.valid.value and channel.ready.value:
                self.transfers[name] += 1

        # The driver issues one read at a time. Sample before this edge's cmd_done.
        if self.ar.valid.value and self.ar.ready.value:
            self.busy_at_ar = self.active is not None
        super().observe()

    async def wait_for(self, condition, detail):
        deadline = self.cycle + AXIL_TIMEOUT_CYCLES
        while not condition():
            assert self.cycle < deadline, self.location(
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
        assert resp == expect, self.location(
            f"write {address:#x} data={data:#x} strb={strb:#x}: BRESP={resp}, expected {expect.name}")

    def request_read(self, address):
        self.reads += 1
        self.ar.send_nowait(AxiLiteARTransaction(araddr=address))

    async def read_response(self, address, expect=AxiResp.OKAY):
        await self.wait_for(lambda: not self.r.empty(), f"R response for {address:#x}")
        txn = self.r.recv_nowait()
        resp = int(txn.rresp)
        assert resp == expect, self.location(f"read {address:#x}: RRESP={resp}, expected {expect.name}")
        if expect == AxiResp.OKAY:
            word = int(txn.rdata)
            if address % self.regs.window == self.regs.offset["STATUS"]:
                # Completion may fall between AR and RVALID. Once offered, a
                # stalled response must retain the original value until RREADY.
                if self.regs.done.decode(word):
                    assert (self.completions and self.active is None
                            and self.done_at < self.r_offered_at), self.location("premature STATUS.DONE")
                    self.check_status(word, response=self.observed_resp)
                    self.reported = self.completions
                else:
                    assert self.busy_at_ar or not self.completions, self.location(
                        "missing STATUS.DONE after completion")
                    self.check_status(word, busy=self.busy_at_ar)
            return word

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
        assert word == self.shadow[name], self.location(
            f"{name} read {word:#x}, expected {self.shadow[name]:#x}")

    async def check_hw_config(self, *, alias=0):
        word = await self.read(self.regs.offset["HW_CONFIG"] | alias)
        assert word == self.hw_config, self.location(f"HW_CONFIG={word:#x}, expected {self.hw_config:#x}")

    async def program(self, arguments, **timing):
        for name, value in zip(ARG_NAMES, arguments, strict=True):
            await self.write_arg(name, self.regs.arg_field[name].encode(value), **timing)

    async def launch(self, cmd, *, decoy=None, faults=(), data=None, strb=None, alias=0, **timing):
        assert self.reported == self.starts, self.location("START before reading STATUS.DONE")
        self.start_write = self.writes + 1
        self.expect(cmd, faults)
        await self.write(self.regs.offset["CTRL"] | alias, self.regs.start if data is None else data,
                         strb, **timing)
        await self.wait_for(lambda: self.pending is None, "cmd_start")
        if decoy is not None:
            await self.expect_status(busy=True)
            await self.program(decoy.arguments)

    def check_status(self, word, *, busy=False, response=None):
        reg = self.regs
        expected = reg.busy.encode(busy) | reg.done.encode(response is not None)
        mask = reg.word_mask
        if response is None:
            mask &= ~reg.resp.mask
        else:
            expected |= reg.resp.encode(response)
        assert word & mask == expected, self.location(
            f"STATUS={word:#x}, expected {expected:#x} under mask {mask:#x}")

    async def expect_status(self, **expected):
        self.check_status(await self.read(self.regs.offset["STATUS"]), **expected)

    async def wait_done(self):
        # The AXI watchdog measures memory progress independently of CSR polling.
        while self.reported < self.starts:
            await self.read(self.regs.offset["STATUS"])

    async def finish(self, commands=1):
        await super().finish(commands)
        assert self.reported == commands, self.location(f"read DONE for {self.reported} commands")
        expected = dict(aw=self.writes, w=self.writes, b=self.writes, ar=self.reads, r=self.reads)
        assert self.transfers == expected, self.location(f"handshakes {self.transfers}, expected {expected}")
