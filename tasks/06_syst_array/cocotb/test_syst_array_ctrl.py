import random
from itertools import repeat

import cocotb
from cocotbext.axi import AxiResp

from tb import ARG_NAMES, MIN_LATENCY, REGRESSION_SEED, TB


def responses(regs):
    a, b, c = regs.errors
    return (a | b | c, regs.okay, a, b, c, a | b, b | c, a | c)


@cocotb.test()
async def test_reset_and_hw_config(dut):
    tb = TB(dut)
    await tb.start()
    for alias in (0, tb.alias):
        tb.check_status(await tb.read(tb.regs.offset["STATUS"] | alias))
        await tb.check_hw_config(alias=alias)
        await tb.idle(MIN_LATENCY)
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
    args = tb.arguments(1, random.Random(4))
    await tb.program(args)
    ctrl = reg.offset["CTRL"]
    for data, strb in ((0, reg.full_strb), (reg.word_mask ^ reg.start, reg.full_strb),
                       (reg.start, 0), (reg.word_mask, reg.full_strb ^ reg.start_strb)):
        await tb.write(ctrl, data, strb)
        await tb.expect_status()

    await tb.launch(args, reg.okay, hold=True, data=reg.word_mask, strb=reg.start_strb, alias=tb.alias)
    await tb.expect_status(busy=True)
    tb.executor.hold = False
    await tb.poll_done(reg.okay)
    await tb.write(ctrl, reg.start, reg.full_strb ^ reg.start_strb)
    await tb.expect_status(response=reg.okay)
    await tb.finish(commands=1)


@cocotb.test()
async def test_completion_masks_and_polling(dut):
    tb = TB(dut)
    await tb.start()
    args = tb.arguments(tb.max_rows, random.Random(5))
    await tb.program(args)
    masks = responses(tb.regs)
    for index, mask in enumerate(masks):
        late_poll = index == len(masks) - 1
        await tb.launch(args, mask, delay=MIN_LATENCY + index, hold=not late_poll)
        if late_poll:
            await tb.wait_for(lambda: tb.executor.idle, "completion before the first STATUS poll")
            await tb.expect_status(response=mask)
        else:
            await tb.expect_status(busy=True)
            await tb.idle(MIN_LATENCY)
            await tb.expect_status(busy=True)
            tb.executor.hold = False
            await tb.poll_done(mask)
        await tb.idle(3)
        await tb.expect_status(response=mask)
    await tb.finish(commands=len(masks))


@cocotb.test()
async def test_prepare_next_while_busy(dut):
    tb = TB(dut)
    await tb.start()
    rng = random.Random(6)
    first = tb.arguments(1, rng)
    second = tb.arguments(tb.max_rows, rng)
    error = tb.regs.errors[0]
    await tb.program(first)
    await tb.launch(first, error, hold=True)
    await tb.expect_status(busy=True)
    await tb.program(second)
    for name in ARG_NAMES:
        await tb.check_arg(name)
    await tb.expect_status(busy=True)
    await tb.check_hw_config()
    tb.executor.hold = False
    await tb.poll_done(error)

    await tb.launch(second, tb.regs.okay, hold=True)
    await tb.expect_status(busy=True)
    tb.executor.hold = False
    await tb.poll_done(tb.regs.okay)
    await tb.check_hw_config()
    assert tb.executor.samples == [first, second]
    await tb.finish(commands=2)


@cocotb.test()
async def test_channel_order_and_backpressure(dut):
    tb = TB(dut)
    await tb.start()
    rng = random.Random(7)
    status = tb.regs.offset["STATUS"]
    for skew, response in zip((6, -6, 0), tb.regs.errors):
        args = tb.arguments(1, rng)
        await tb.program(args, skew=skew)
        await tb.launch(args, response, hold=True, skew=skew, b_stall=5)

        # Keep the BUSY read pending across the completion edge.
        tb.r.pause = True
        await tb.wait_for(lambda: not tb.r.ready.value, "RREADY low")
        tb.request_read(status)
        await tb.wait_for(lambda: tb.r.valid.value, "stalled STATUS response")
        await tb.idle(2)
        tb.check_status(int(tb.r.bus.rdata.value), busy=True)
        tb.executor.hold = False
        await tb.wait_for(lambda: tb.executor.idle, "completion while R is stalled")
        await tb.idle(3)
        tb.r.pause = False
        tb.check_status(await tb.read_response(status), busy=True)
        await tb.expect_status(response=response)
    await tb.finish(commands=3)


def pauses(rng):
    while True:
        for paused in (False, True):
            yield from repeat(paused, rng.randint(1, 4))


@cocotb.test()
async def test_random_commands(dut):
    tb = TB(dut)
    await tb.start()
    seed = REGRESSION_SEED
    rng = random.Random(seed)
    for name, channel in tb.channels.items():
        channel.set_pause_generator(pauses(random.Random(f"{seed}/{name}")))
    await tb.program(tb.arguments(1, rng))
    masks = responses(tb.regs)
    for index in range(16):
        args = tb.arguments(rng.randint(1, tb.max_rows), rng)
        response = rng.choice(masks)
        delay = rng.randint(MIN_LATENCY, 64)
        dut._log.info("seed=%d command=%d args=%s response=%#x delay=%d",
                      seed, index + 1, args, response, delay)

        # Complementary strobes reconstruct each argument despite interleaved writes.
        writes = []
        for name, value in zip(ARG_NAMES, args):
            word = tb.regs.arg_field[name].encode(value)
            strb = rng.randint(0, tb.regs.full_strb)
            writes.extend(((name, word, strb), (name, word, strb ^ tb.regs.full_strb)))
        rng.shuffle(writes)
        for name, word, strb in writes:
            alias = rng.choice((0, tb.alias))
            await tb.write_arg(name, word, strb, alias=alias)
            if rng.getrandbits(1):
                await tb.check_arg(rng.choice(ARG_NAMES), alias=alias ^ tb.alias)
        await tb.launch(args, response, delay=delay, alias=rng.choice((0, tb.alias)))
        await tb.poll_done(response)
    await tb.finish(commands=16)
