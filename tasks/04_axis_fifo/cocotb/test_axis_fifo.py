
import random, os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ClockCycles

from tb import TB

NUM_WORDS = 1000
CLK_PERIOD_NS = 1

SOURCE_PAUSE_PROB = 0.3
SINK_PAUSE_PROB = 0.3

def random_pause(rng: random.Random, probability: float):
    while True:
        yield rng.random() < probability

async def fill_fifo(tb: TB):
    tb.log.info("Phase: FILL")

    tb.source.pause = False
    tb.sink.pause = True

    while (
        len(tb.model) < tb.fifo_depth
        or tb.stats.input_stall == 0
        or tb.stats.output_stall == 0
    ):
        await FallingEdge(tb.clk)

    # Keep the FIFO full for several cycles
    await ClockCycles(tb.clk, 5, edge_type=FallingEdge)

    assert len(tb.model) == tb.fifo_depth
    assert tb.stats.popped == 0

async def random_traffic(tb: TB, rng: random.Random):
    tb.log.info("Phase: RANDOM TRAFFIC")

    tb.source.set_pause_generator(random_pause(rng, SOURCE_PAUSE_PROB))

    tb.sink.set_pause_generator(random_pause(rng, SINK_PAUSE_PROB))

    while tb.stats.pushed < NUM_WORDS:
        await FallingEdge(tb.clk)

async def drain_fifo(tb: TB):
    tb.log.info("Phase: DRAIN")

    tb.source.clear_pause_generator()
    tb.sink.clear_pause_generator()

    tb.source.pause = False
    tb.sink.pause = False

    while tb.stats.popped < NUM_WORDS:
        await FallingEdge(tb.clk)

    # Continue monitoring for unexpected transactions
    await ClockCycles(tb.clk, 10, edge_type=FallingEdge)

@cocotb.test()
async def test_axis_fifo(dut):
    fifo_depth = 1 << int(os.environ["LOG2_FIFO_DEPTH"])
    tb = TB(dut, fifo_depth=fifo_depth)
    rng = random.Random(cocotb.RANDOM_SEED)

    tb.log.info(f"Random seed: {cocotb.RANDOM_SEED}")

    Clock(tb.clk, CLK_PERIOD_NS, unit="ns").start(start_high=False)

    await tb.reset()

    words = [rng.getrandbits(tb.data_width) for _ in range(NUM_WORDS)]

    tb.enqueue_words(words)

    await fill_fifo(tb)
    await random_traffic(tb, rng)
    await drain_fifo(tb)

    tb.report()
    tb.check(expected_count=NUM_WORDS)

    # Scenario-specific functional coverage requirements
    assert tb.stats.max_occupancy == fifo_depth
    assert tb.stats.input_stall > 0
    assert tb.stats.output_stall > 0
    assert tb.stats.occupancies == set(range(fifo_depth + 1))
