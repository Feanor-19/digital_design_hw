
from collections import deque
from dataclasses import dataclass, field
from typing import Iterable

import cocotb
from cocotb.triggers import (
    RisingEdge,
    FallingEdge,
    ReadOnly,
    ClockCycles,
    Timer,
)

from cocotbext.axi import (
    AxiStreamBus,
    AxiStreamSource,
    AxiStreamSink,
    AxiStreamFrame,
)

@dataclass
class FifoStats:
    cycles: int = 0
    pushed: int = 0
    popped: int = 0

    max_occupancy: int = 0
    occupancies: set[int] = field(default_factory=lambda: {0})

    simultaneous: int = 0
    input_stall: int = 0
    output_stall: int = 0

class TB:
    """
    Testbench environment for a synchronous AXI-Stream FIFO.

    Synchronization contract:
        - Interface signals are sampled on the falling edge,
          after ReadOnly().
        - The reference model and statistics are updated on
          the rising edge.
        - Test sequences must read `model` and `stats` on
          the falling edge to avoid scheduling races.
        - Only the scoreboard may modify `model` and `stats`
          during normal operation.
    """

    def __init__(self, dut, fifo_depth: int):
        self.dut = dut
        self.clk = dut.clk
        self.log = dut._log

        self.fifo_depth = fifo_depth
        self.data_width = len(dut.s_axis_tdata)

        self.model: deque[int] = deque()
        self.stats = FifoStats()

        self._scoreboard_task = None

        self.source = AxiStreamSource(
            AxiStreamBus.from_prefix(dut, "s_axis"),
            dut.clk,
            dut.rst_n,
            reset_active_level=False,
            byte_lanes=1,
        )

        self.sink = AxiStreamSink(
            AxiStreamBus.from_prefix(dut, "m_axis"),
            dut.clk,
            dut.rst_n,
            reset_active_level=False,
            byte_lanes=1,
        )

    async def reset(self):
        self.log.info("Resetting DUT")

        if self._scoreboard_task is not None:
            self._scoreboard_task.cancel()
            self._scoreboard_task = None

        self.source.clear_pause_generator()
        self.sink.clear_pause_generator()

        self.source.pause = False
        self.sink.pause = True

        self.dut.rst_n.value = 1
        await Timer(1, unit="ns")

        self.dut.rst_n.value = 0
        await ClockCycles(self.clk, 5)

        self.source.clear()
        self.sink.clear()

        self.model.clear()
        self.stats = FifoStats()

        # Arm the scoreboard before reset release.
        self._scoreboard_task = cocotb.start_soon(self._scoreboard())

        await FallingEdge(self.clk)
        self.dut.rst_n.value = 1

    def enqueue_words(self, words: Iterable[int]):
        for word in words:
            self.source.send_nowait(AxiStreamFrame([word]))

    async def _scoreboard(self):
        dut = self.dut
        model = self.model
        stats = self.stats

        stalled_data = None

        while True:
            await FallingEdge(self.clk)
            await ReadOnly()

            s_valid = int(dut.s_axis_tvalid.value)
            s_ready = int(dut.s_axis_tready.value)

            m_valid = int(dut.m_axis_tvalid.value)
            m_ready = int(dut.m_axis_tready.value)

            push = bool(s_valid and s_ready)
            pop = bool(m_valid and m_ready)

            s_data = int(dut.s_axis_tdata.value) if push else None
            m_data = int(dut.m_axis_tdata.value) if m_valid else None

            # `stats` is updated at the rising edge to avoid race with coroutines from test_axis_fifo
            await RisingEdge(self.clk)

            stats.cycles += 1
            cycle = stats.cycles

            # Check output stability during backpressure
            if stalled_data is not None:
                assert m_valid, (f"Cycle {cycle}: TVALID deasserted during stall")

                assert m_data == stalled_data, (f"Cycle {cycle}: TDATA changed during stall")

            # Check output data whenever it is valid
            if m_valid:
                assert model, (f"Cycle {cycle}: output valid while FIFO is empty")

                expected = model[0]

                assert m_data == expected, (
                    f"Cycle {cycle}: data mismatch, "
                    f"expected=0x{expected:X}, "
                    f"actual=0x{m_data:X}"
                )

            if pop:
                model.popleft()
                stats.popped += 1

            if push:
                model.append(s_data)
                stats.pushed += 1

            occupancy = len(model)

            assert occupancy <= self.fifo_depth, (
                f"Cycle {cycle}: FIFO overflow, "
                f"occupancy={occupancy}, "
                f"depth={self.fifo_depth}"
            )

            stats.max_occupancy = max(stats.max_occupancy, occupancy)

            stats.occupancies.add(occupancy)

            if push and pop:
                stats.simultaneous += 1

            if s_valid and not s_ready:
                stats.input_stall += 1

            if m_valid and not m_ready:
                stats.output_stall += 1
                stalled_data = m_data
            else:
                stalled_data = None

    def check(self, expected_count: int):
        assert self.source.idle(), "Source is not idle"

        assert not self.model, (
            f"Reference model is not empty: "
            f"{len(self.model)} words remaining"
        )

        assert self.stats.pushed == expected_count, (
            f"Expected {expected_count} input words, "
            f"got {self.stats.pushed}"
        )

        assert self.stats.popped == expected_count, (
            f"Expected {expected_count} output words, "
            f"got {self.stats.popped}"
        )

    def report(self):
        stats = self.stats

        self.log.info("========== FIFO STATISTICS ==========")
        self.log.info(f"Cycles:              {stats.cycles}")
        self.log.info(f"Words pushed:        {stats.pushed}")
        self.log.info(f"Words popped:        {stats.popped}")
        self.log.info(f"Maximum occupancy:   {stats.max_occupancy}")
        self.log.info(f"Simultaneous R/W:    {stats.simultaneous}")
        self.log.info(f"Input stall cycles:  {stats.input_stall}")
        self.log.info(f"Output stall cycles: {stats.output_stall}")
        self.log.info(f"Visited occupancies: {sorted(stats.occupancies)}")
        self.log.info("=====================================")
