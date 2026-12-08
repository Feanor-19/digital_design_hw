import random
from collections import deque

import cocotb

from syst_array import identity_matrix, random_row
from tb import TB


async def load_matrix(tb, matrix):
    for row in reversed(matrix):
        await tb.send("B", row)


async def check_single_row(tb, gap):
    await tb.start()
    basis = identity_matrix(tb.n)
    await load_matrix(tb, basis)
    for _ in range(gap):
        await tb.tick()
    await tb.send("A", basis[0])
    await tb.finish()


@cocotb.test()
async def test_single_row(dut):
    await check_single_row(TB(dut), gap=0)


@cocotb.test()
async def test_idle_before_a(dut):
    tb = TB(dut)
    await check_single_row(tb, gap=tb.n + 2)


@cocotb.test()
async def test_input_transitions(dut):
    tb = TB(dut)
    await tb.start()
    basis = identity_matrix(tb.n)
    await load_matrix(tb, basis)
    gaps = (0, 1, tb.n + 2)
    for gap in gaps:
        for i, kind in enumerate(("A", "A", "B", "B", "A")):
            for _ in range(gap):
                await tb.tick()
            await tb.send(kind, basis[i % tb.n])
    required = {(before, after, gap) for before in "AB" for after in "AB" for gap in gaps}
    dut._log.info("Input offer gaps (previous transfer, next offer, idle edges) %s",
                  sorted(tb.offer_gaps))
    await tb.finish()
    assert required <= tb.offer_gaps, f"Missing input offers {required - tb.offer_gaps}"


@cocotb.test()
async def test_b_window(dut):
    tb = TB(dut)
    await tb.start()
    basis = identity_matrix(tb.n)
    await tb.send("A", basis[0])                  # 0 accepted B
    for row in reversed(basis[1:]):
        await tb.send("B", row)
    await tb.send("A", basis[-1])                 # N-1 accepted B
    await tb.send("B", basis[0])
    await tb.send("A", basis[0])                  # identity B
    await tb.send("B", [tb.mask] * tb.n)
    await tb.send("A", basis[0])                  # new B[0] after one replacement

    for i in range(2 * tb.n + 1):
        await tb.send("B", basis[i % tb.n])
    for row in basis:
        await tb.send("A", row)                   # read back the final B in row order
    await tb.finish()
    assert tb.coverage["early C transferred"] == 2, tb.coverage


@cocotb.test()
async def test_arithmetic(dut):
    tb = TB(dut)
    await tb.start()
    basis = identity_matrix(tb.n)
    zero = [0] * tb.n
    maximum = [tb.mask] * tb.n
    weights = [[int(j == i or j == i + 1) for j in range(tb.n)] for i in range(tb.n)]
    for matrix in ([zero] * tb.n, basis, weights, [maximum] * tb.n):
        await load_matrix(tb, matrix)
        for row in [*basis, zero, maximum, [j & tb.mask for j in range(tb.n)]]:
            await tb.send("A", row)
    await tb.finish()


@cocotb.test()
async def test_backpressure(dut):
    tb = TB(dut)
    await tb.start()
    basis = identity_matrix(tb.n)
    await tb.send("A", basis[0])
    await tb.wait_for_c_offer()
    for _ in range(3):
        await tb.tick(ready=False)                # stability applies to an early C too
    await tb.drain()

    await load_matrix(tb, basis)
    await tb.send("A", basis[0])
    pending_before_b = bool(tb.model.expected)
    tb.offer("B", [tb.mask] * tb.n)               # next cycle, even with C outstanding
    await tb.wait_for_c_offer()
    for _ in range(2 * tb.n + 1):
        await tb.tick(ready=False)
    if pending_before_b:
        assert tb.coverage["B offered with pending C"], tb.coverage
    await tb.tick(ready=True)                     # single ready pulse
    await tb.tick(ready=False)
    await tb.drain()
    await tb.send("A", basis[0])
    await tb.drain()

    for kind in ("A", "B"):
        await tb.send("A", basis[-1])
        await tb.wait_for_c_offer()
        tb.offer(kind, basis[0])
        await tb.tick(ready=True)                 # new input on the C release edge
        await tb.drain()

    # Pause before the first, middle and last C transfer. Each schedule ends
    # with continuous ready so an outstanding input can always make progress.
    length = 4 * tb.n + 3
    offered = 0
    first_c = tb.rows["C"]
    positions = {0, length // 2, length - 1}
    visited = set()
    ready_pattern = deque()
    while offered < length or tb.request or tb.model.expected or ready_pattern:
        if tb.request is None and offered < length:
            tb.offer("A", basis[offered % tb.n])
            offered += 1
        received = tb.rows["C"] - first_c
        if received in positions and received not in visited:
            visited.add(received)
            ready_pattern.extend([False] * (3 * tb.n + 5))
            ready_pattern.extend([True, False] * tb.n)
        ready = ready_pattern.popleft() if ready_pattern else True
        await tb.tick(ready=ready)
    dut._log.info("Sink pause positions within the C burst %s", sorted(visited))
    await tb.finish()
    assert visited == positions and tb.rows["C"] - first_c == length


@cocotb.test()
async def test_reset(dut):
    tb = TB(dut)
    await tb.start()
    basis = identity_matrix(tb.n)
    await tb.tick(reset=True)
    for row in reversed(basis[1:]):
        await tb.send("B", row)
    tb.offer("B", basis[0])                       # reset on the attempted Nth B
    await tb.tick(reset=True)

    await load_matrix(tb, basis)
    await tb.send("A", basis[-1])
    await tb.tick(reset=True)                     # first edge after accepting A
    for _ in range(2 * tb.n + 4):
        await tb.tick()

    for kind in ("A", "B"):
        await tb.send("A", basis[0])
        await load_matrix(tb, basis)
        await tb.send("A", basis[-1])
        await tb.wait_for_c_offer()
        # Try to leave the selected input stalled too. An implementation may
        # accept every offer in this finite window, including B while C stalls.
        for i in range(3 * tb.n + 5):
            tb.offer(kind, basis[i % tb.n])
            await tb.tick(ready=False)
            if tb.request is not None:
                break
        if tb.request is None:
            tb.offer(kind, basis[0])
        await tb.tick(reset=True, ready=True)
        for _ in range(2 * tb.n + 4):
            await tb.tick()

    for row in reversed(basis[1:]):
        await tb.send("B", row)
    await tb.send("A", basis[0])
    await tb.send("B", [tb.mask] * tb.n)
    await tb.send("A", basis[0])                  # first defined C of the new epoch
    await tb.finish()


@cocotb.test()
async def test_random_traffic(dut):
    tb = TB(dut)
    await tb.start()
    seed = cocotb.RANDOM_SEED
    source = random.Random(seed)
    sink = random.Random(seed ^ 0xC0C0)
    cycles = 2400
    resets = set(random.Random(seed ^ 0xB0B0).sample(range(32, cycles - 32), 6))
    burst_left = ready_left = 0
    for cycle in range(cycles):
        if tb.request is None and source.randrange(5):
            if burst_left == 0:
                kind = source.choice(("A", "B"))
                burst_left = source.randint(1, 2 * tb.n + 1)
            tb.offer(kind, random_row(source, tb.n, tb.width))
            burst_left -= 1
        if ready_left == 0:
            ready = sink.random() < 0.65
            ready_left = sink.randint(1, 2 * tb.n + 3)
        await tb.tick(ready=ready, reset=cycle in resets)
        ready_left -= 1
        if cycle in resets:
            burst_left = 0
    await tb.finish()
