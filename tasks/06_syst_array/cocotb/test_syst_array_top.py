import random

import cocotb
from cocotbext.axi import AxiResp

from syst_array import random_row
from syst_array_axi import AXI_ERRORS, REGRESSION_SEED, random_pauses
from syst_array_matrices import directed_matrices, prepare
from tb import ARG_NAMES, TB


HOLD_CYCLES = 12
FAULT_CASES = ("ABC", "", "A", "B", "C", "AB", "BC", "AC")


def faults_for(matrices):
    # A combination selects injections. Only accepted responses count toward RESP.
    return [(matrix, 0, AXI_ERRORS[i % len(AXI_ERRORS)]) for i, matrix in enumerate(matrices)]


@cocotb.test()
async def test_reset_and_hw_config(dut):
    tb = TB(dut)
    await tb.start()
    for alias in (0, tb.alias):
        tb.check_status(await tb.read(tb.regs.offset["STATUS"] | alias))
        await tb.check_hw_config(alias=alias)
        await tb.idle(HOLD_CYCLES)
    await tb.finish(commands=0)


@cocotb.test()
async def test_address_decode_and_access(dut):
    tb = TB(dut)
    await tb.start()
    reg = tb.regs
    unmapped = sorted(set(range(reg.window)) - set(reg.offset.values()))
    for alias in (0, tb.alias):
        await tb.read(reg.offset["CTRL"] | alias, expect=AxiResp.SLVERR)
        for name in ("STATUS", "HW_CONFIG"):
            await tb.write(reg.offset[name] | alias, reg.word_mask, expect=AxiResp.SLVERR)
        for offset in unmapped:
            address = alias | offset
            await tb.write(address, reg.word_mask, expect=AxiResp.SLVERR)
            await tb.read(address, expect=AxiResp.SLVERR)

        for name in tb.shadow:
            await tb.check_arg(name, alias=alias)
        tb.check_status(await tb.read(reg.offset["STATUS"] | alias))
        await tb.check_hw_config(alias=alias)
        await tb.write(reg.offset["CTRL"] | alias, reg.word_mask ^ reg.start)
        for name in ARG_NAMES:
            address = alias | reg.offset[name]
            data = 0x13579bdf ^ (address * 0x01010101 & reg.word_mask)
            await tb.write_arg(name, data, alias=alias)
            await tb.check_arg(name, alias=alias ^ tb.alias)
    await tb.finish(commands=0)


@cocotb.test()
async def test_argument_byte_strobes(dut):
    tb = TB(dut)
    await tb.start()
    initial = (0x12345600, 0x89abcdef, 0x3c5a7896, 0xa5a53cc3)
    for name, word in zip(ARG_NAMES, initial):
        await tb.write_arg(name, word)

    for name in ARG_NAMES:
        for strb in range(tb.regs.full_strb + 1):
            # Every bit offered on WDATA differs from its stored value.
            await tb.write_arg(name, tb.shadow[name] ^ tb.regs.word_mask, strb)
            for other in ARG_NAMES:
                await tb.check_arg(other)
    await tb.finish(commands=0)


@cocotb.test()
async def test_start_qualification(dut):
    tb = TB(dut)
    await tb.start()
    reg = tb.regs
    cmd = tb.directed(1)
    await tb.program(cmd.arguments)
    ctrl = reg.offset["CTRL"]
    for data, strb in ((0, reg.full_strb), (reg.word_mask ^ reg.start, reg.full_strb),
                       (reg.start, 0), (reg.word_mask, reg.full_strb ^ reg.start_strb)):
        await tb.write(ctrl, data, strb)
        await tb.expect_status()

    # Withhold the final write response even after the data has reached RAM.
    b = tb.slave["b"]
    b.pause = True
    await tb.launch(cmd, data=reg.word_mask, strb=reg.start_strb, alias=tb.alias)
    while b.empty():
        await tb.tick()
    await tb.expect_status(busy=True)
    b.pause = False
    await tb.wait_done()
    await tb.write(ctrl, reg.start, reg.full_strb ^ reg.start_strb)
    await tb.expect_status(response=reg.okay)
    await tb.finish(commands=1)


@cocotb.test()
async def test_completion_masks_and_polling(dut):
    tb = TB(dut)
    await tb.start()
    g = tb.g
    rows = g.max_fitting_rows
    bases = g.random_layout((rows, g.n, rows), random.Random(5))
    await tb.program((*bases, rows))
    for index, matrices in enumerate(FAULT_CASES):
        cmd = prepare(tb.ram, g, bases, *directed_matrices(g, rows, variant=index))
        late_poll = index == len(FAULT_CASES) - 1
        tb.slave["r"].pause = not late_poll
        await tb.launch(cmd, faults=faults_for(matrices))
        if late_poll:
            await tb.wait_completion()
            await tb.expect_status(response=tb.observed_resp)
        else:
            await tb.expect_status(busy=True)
            await tb.idle(HOLD_CYCLES + index)
            await tb.expect_status(busy=True)
            tb.slave["r"].pause = False
            await tb.wait_done()
        dut._log.info("Faults on %s, accepted mask=%#x", matrices or "none", tb.observed_resp)
        await tb.idle(3)
        await tb.expect_status(response=tb.observed_resp)
    await tb.finish(commands=len(FAULT_CASES))


@cocotb.test()
async def test_prepare_next_while_busy(dut):
    tb = TB(dut)
    await tb.start()
    g = tb.g
    rng = random.Random(6)
    first = prepare(tb.ram, g, g.random_layout((1, g.n, 1), rng), *directed_matrices(g, 1))
    rows = g.max_fitting_rows
    bases = g.random_layout((rows, g.n, rows), rng)
    tb.slave["ar"].pause = True
    await tb.issue(first, faults=faults_for("A"))
    await tb.expect_status(busy=True)
    await tb.program((*bases, rows))
    for name in ARG_NAMES:
        await tb.check_arg(name)
    await tb.expect_status(busy=True)
    await tb.check_hw_config()
    tb.slave["ar"].pause = False
    await tb.wait_done()
    assert tb.observed_resp == tb.error_masks["A"]

    # Do not touch the second command's buffers while the first may still use them.
    second = prepare(tb.ram, g, bases, *directed_matrices(g, rows, variant=g.n))
    tb.slave["r"].pause = True
    await tb.launch(second)
    await tb.expect_status(busy=True)
    tb.slave["r"].pause = False
    await tb.wait_done()
    await tb.check_hw_config()
    await tb.finish(commands=2)


@cocotb.test()
async def test_channel_order_and_backpressure(dut):
    tb = TB(dut)
    await tb.start()
    g = tb.g
    rng = random.Random(7)
    status = tb.regs.offset["STATUS"]
    for skew, matrix in zip((6, -6, 0), "ABC"):
        bases = g.random_layout((1, g.n, 1), rng)
        cmd = prepare(tb.ram, g, bases, *directed_matrices(g, 1))
        await tb.program(cmd.arguments, skew=skew)
        tb.slave["r"].pause = True
        await tb.launch(cmd, faults=faults_for(matrix), skew=skew, b_stall=5)

        # Keep the BUSY read pending across the completion edge.
        tb.r.pause = True
        await tb.wait_for(lambda: not tb.r.ready.value, "RREADY low")
        tb.request_read(status)
        await tb.wait_for(lambda: tb.r.valid.value, "stalled STATUS response")
        await tb.idle(2)
        tb.check_status(int(tb.r.bus.rdata.value), busy=True)
        tb.slave["r"].pause = False
        await tb.wait_completion()
        await tb.idle(3)
        tb.r.pause = False
        tb.check_status(await tb.read_response(status), busy=True)
        await tb.expect_status(response=tb.error_masks[matrix])
    await tb.finish(commands=3)


@cocotb.test()
async def test_random_commands(dut):
    tb = TB(dut)
    await tb.start()
    g = tb.g
    seed = REGRESSION_SEED
    rng = random.Random(seed)
    for name, channel in tb.axil.items():
        channel.set_pause_generator(random_pauses(random.Random(f"{seed}/axil/{name}"), 4))
    for name, channel in tb.slave.items():
        if name != "r":
            channel.set_pause_generator(random_pauses(random.Random(f"{seed}/axi/{name}"), g.burst))
    await tb.program(tb.directed(1).arguments)
    max_rows = g.max_fitting_rows
    for index in range(16):
        rows = rng.randint(1, max_rows)
        bases = g.random_layout((rows, g.n, rows), rng)
        a = [random_row(rng, g.n, g.width) for _ in range(rows)]
        b = [random_row(rng, g.n, g.width) for _ in range(g.n)]
        cmd = prepare(tb.ram, g, bases, a, b)
        matrices = rng.choice(FAULT_CASES)
        delay = rng.randint(HOLD_CYCLES, 64)
        dut._log.info("seed=%d command=%d args=%s faults=%s delay=%d",
                      seed, index + 1, cmd.arguments, matrices or "none", delay)

        # Complementary strobes reconstruct each argument despite interleaved writes.
        writes = []
        for name, value in zip(ARG_NAMES, cmd.arguments):
            word = tb.regs.arg_field[name].encode(value)
            strb = rng.randint(0, tb.regs.full_strb)
            writes.extend(((name, word, strb), (name, word, strb ^ tb.regs.full_strb)))
        rng.shuffle(writes)
        for name, word, strb in writes:
            alias = rng.choice((0, tb.alias))
            await tb.write_arg(name, word, strb, alias=alias)
            if rng.getrandbits(1):
                await tb.check_arg(rng.choice(ARG_NAMES), alias=alias ^ tb.alias)
        tb.slave["r"].pause = True
        await tb.launch(cmd, faults=faults_for(matrices), alias=rng.choice((0, tb.alias)))
        await tb.idle(delay)
        tb.slave["r"].pause = False
        await tb.wait_done()
    await tb.finish(commands=16)
