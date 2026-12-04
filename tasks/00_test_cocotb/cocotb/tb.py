import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly


@cocotb.test()
async def test_random(dut):
    rng = random.Random(42)
    mask = (1 << len(dut.val)) - 1
    expected = 0

    dut.rst_n.value = 0
    dut.en.value = 0
    Clock(dut.clk, 1, unit="ns").start(start_high=False)

    await RisingEdge(dut.clk)
    await ReadOnly()
    assert int(dut.val.value) == 0

    for i in range(2000):
        await FallingEdge(dut.clk)
        rst_n = int(rng.random() >= 0.005)
        en = rng.randrange(2)
        dut.rst_n.value = rst_n
        dut.en.value = en

        if not rst_n:
            expected = 0
        elif en:
            expected = (expected + 1) & mask

        await RisingEdge(dut.clk)
        await ReadOnly()
        actual = int(dut.val.value)
        assert actual == expected, f"Cycle {i}: expected={expected}, actual={actual}"
