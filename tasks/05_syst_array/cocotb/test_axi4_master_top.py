import os
import random
from itertools import cycle, product, repeat

import cocotb
from cocotbext.axi import AxiResp

from matrices import Geometry, directed_matrices, matrix_bytes, prepare
from syst_array import random_row
from tb import AXI_ERRORS, IDLE_OBSERVATION_CYCLES, TB


# Discover concrete single-command cases from the elaborated parameters.
G = Geometry.from_dut(cocotb.top)
READY_PATTERN_CYCLES = 4  # Let the RAM sinks settle and sample each READY pair.
RESPONSE_DELAY_CYCLES = 8
DEFAULT_RANDOM_COMMANDS = 12


def largest_fitting_rows():
    low, high = 0, G.max_rows
    while low < high:
        rows = (low + high + 1) // 2
        if G.fits((rows, G.n, rows)):
            low = rows
        else:
            high = rows - 1
    return low


MAX_ROWS = largest_fitting_rows()
assert MAX_ROWS, "Address space cannot hold B and one separate row each of A and C"
ROW_CASES = sorted(m for m in {G.n - 1, G.n, G.n + 1, G.burst - 1, G.burst, G.burst + 1,
                               2 * G.burst, 2 * G.burst + 1, MAX_ROWS} if 1 <= m <= MAX_ROWS)

PAGE_CASES = []
for index, matrix in enumerate("ABC"):
    rows = 1 if matrix == "B" else G.burst + 1
    counts = (rows, G.n, rows)
    if rows > MAX_ROWS or counts[index] <= G.burst:
        continue
    for other in ("inside", "compact"):
        placements = tuple("cross" if i == index else other for i in range(len(counts)))
        if G.fits(counts, placements):
            PAGE_CASES.append((matrix, rows, placements))
            break


@cocotb.test()
async def test_single_row(dut):
    tb = TB(dut)
    await tb.start()
    cmd = tb.directed(1, placements=("compact", "compact", "end")
                      if G.fits((1, G.n, 1), ("compact", "compact", "end")) else None)
    tb.drive_fields(cmd.a, cmd.b, cmd.c, cmd.rows)
    await tb.idle(IDLE_OBSERVATION_CYCLES)
    await tb.issue(cmd)
    await tb.finish()


@cocotb.test()
@cocotb.parametrize(rows=ROW_CASES)
async def test_row_counts(dut, rows):
    tb = TB(dut)
    await tb.start()
    await tb.issue(tb.directed(rows))
    await tb.finish()


LATCH_ROWS = min(G.n + 1, MAX_ROWS)
LATCH_COUNTS = (LATCH_ROWS, G.n, LATCH_ROWS, 1, G.n, 1)


@cocotb.test(skip=not G.fits(LATCH_COUNTS))
async def test_command_latching(dut):
    tb = TB(dut)
    await tb.start()
    bases = G.layout(LATCH_COUNTS)
    cmd = prepare(tb.ram, G, bases[:3], *directed_matrices(G, LATCH_ROWS))
    decoy = prepare(tb.ram, G, bases[3:], *directed_matrices(G, 1, variant=G.n))
    initial = tb.ram.read(decoy.c, G.row_bytes)
    tb.slave["ar"].pause = True
    await tb.idle(READY_PATTERN_CYCLES)
    await tb.issue(cmd, decoy=decoy)
    await tb.idle(RESPONSE_DELAY_CYCLES)
    tb.slave["ar"].pause = False
    await tb.finish()
    assert tb.ram.read(decoy.c, G.row_bytes) == initial, "C from the unsampled command was modified"


@cocotb.test(skip=not PAGE_CASES)
@cocotb.parametrize(matrix=[case[0] for case in PAGE_CASES] or ["A"])
async def test_page_boundaries(dut, matrix):
    tb = TB(dut)
    await tb.start()
    _, rows, placements = next(case for case in PAGE_CASES if case[0] == matrix)
    await tb.issue(tb.directed(rows, placements=placements))
    await tb.finish()


@cocotb.test()
async def test_b_before_writes(dut):
    tb = TB(dut)
    await tb.start()
    cmd = tb.directed(min(G.n + 1, MAX_ROWS))
    r = tb.slave["r"]
    r.pause = True
    await tb.issue(cmd)

    # Offer one R beat at a time, in whatever address order the master requested.
    # Closing the gate while RVALID is offered prevents the *next* beat from escaping.
    while len(cmd.b_received) < G.n - 1:
        r.pause = False
        while not dut.m_axi_rvalid.value:
            await tb.tick()
        r.pause = True
        prior = tb.r_beats
        while tb.r_beats == prior:
            await tb.tick()

    observed = set()
    for aw_ready, w_ready in product((False, True), repeat=2):
        tb.slave["aw"].pause = not aw_ready
        tb.slave["w"].pause = not w_ready
        for _ in range(READY_PATTERN_CYCLES):
            await tb.tick()
            observed.add((int(dut.m_axi_awready.value), int(dut.m_axi_wready.value)))
    assert len(cmd.b_received) == G.n - 1, "The RAM did not hold the final B row"
    assert observed == set(product((0, 1), repeat=2)), (
        tb.first_violation or f"Observed READY pairs {observed}")
    r.pause = False
    await tb.finish()


@cocotb.test()
async def test_delayed_write_response(dut):
    tb = TB(dut)
    await tb.start()
    b = tb.slave["b"]
    b.pause = True
    # Stagger address and data acceptance, including cycles with opposite READYs.
    tb.slave["ar"].set_pause_generator(cycle((True, False)))
    tb.slave["aw"].set_pause_generator(cycle((True, True, False, False)))
    tb.slave["w"].set_pause_generator(cycle((False, False, True, True)))
    rows = min(G.burst + 1, MAX_ROWS)
    await tb.issue(tb.directed(rows))
    held = 0
    while tb.active is not None:
        if b.empty():
            await tb.tick()
            continue
        await tb.idle(RESPONSE_DELAY_CYCLES)
        b.pause = False
        while not dut.m_axi_bvalid.value:
            await tb.tick()
        b.pause = True
        prior = tb.b_responses
        while tb.b_responses == prior:
            await tb.tick()
        held += 1
    await tb.finish()
    assert held == tb.b_responses and held >= -(-rows // G.burst)


@cocotb.test()
@cocotb.parametrize(shared=["BC", "AB"])
async def test_overlap(dut, shared):
    tb = TB(dut)
    await tb.start()
    if shared == "BC":
        rows = min(max(G.n, G.burst) + 1, MAX_ROWS)
        a, b = directed_matrices(G, rows)
        addr_a, addr_bc = G.layout((rows, max(rows, G.n)))
        bases = (addr_a, addr_bc, addr_bc)
    else:
        rows = min(G.n, MAX_ROWS)
        _, b = directed_matrices(G, rows)
        a = b[:rows]
        addr_ab, addr_c = G.layout((G.n, rows))
        bases = (addr_ab, addr_ab, addr_c)
    await tb.issue(prepare(tb.ram, G, bases, a, b))
    await tb.finish()


FIRST_ROWS = min(G.n + 1, MAX_ROWS)
SECOND_ROWS = min(G.n - 1, FIRST_ROWS)
THIRD_ROWS = min(G.burst + 1, MAX_ROWS)
CHAIN_COUNTS = (FIRST_ROWS, G.n, FIRST_ROWS, G.n, SECOND_ROWS)


@cocotb.test(skip=not G.fits(CHAIN_COUNTS))
async def test_consecutive_commands(dut):
    tb = TB(dut)
    await tb.start()
    a1, b1, c1, b2, c2 = G.layout(CHAIN_COUNTS)
    first = prepare(tb.ram, G, (a1, b1, c1), *directed_matrices(G, FIRST_ROWS))
    await tb.issue(first)
    done = await tb.wait_done()
    _, weights = directed_matrices(G, SECOND_ROWS, variant=G.n)
    second = prepare(tb.ram, G, (c1, b2, c2), first.expected[:SECOND_ROWS], weights, load_a=False)
    await tb.issue(second)
    assert tb.started_at == done + 1
    done = await tb.wait_done()
    assert tb.ram.read(c1, FIRST_ROWS * G.row_bytes) == matrix_bytes(first.expected, G)
    await tb.idle(IDLE_OBSERVATION_CYCLES)
    await tb.issue(tb.directed(THIRD_ROWS, variant=G.n * G.n))
    assert tb.started_at == done + IDLE_OBSERVATION_CYCLES + 1
    await tb.finish(commands=3)


@cocotb.test()
async def test_command_error_responses(dut):
    tb = TB(dut)
    await tb.start()
    rows = min(G.burst + 1, MAX_ROWS)
    for matrix, code in product("ABC", AXI_ERRORS):
        count = G.n if matrix == "B" else rows
        row = 0 if code == AxiResp.SLVERR else count - 1
        await tb.issue(tb.directed(rows), faults=[(matrix, row, code)])
        await tb.wait_done()
        assert tb.observed_resp == tb.error_masks[matrix], (
            f"{matrix} {code.name} produced error mask {tb.observed_resp:#x}")

    # Fault the first row of each matrix. Later OKAY responses must preserve
    # each observed error, even when the master chooses to skip some accesses.
    faults = [("A", 0, AxiResp.DECERR), ("B", 0, AxiResp.SLVERR), ("C", 0, AxiResp.DECERR)]
    await tb.issue(tb.directed(rows), faults=faults)
    done = await tb.wait_done()
    dut._log.info("Combined AXI fault command reported o_cmd_resp=%#x", tb.observed_resp)
    await tb.issue(tb.directed(rows, variant=G.n))
    assert tb.started_at == done + 1
    await tb.finish(commands=3 * len(AXI_ERRORS) + 2)


def random_pauses(rng, max_run):
    while True:
        for paused in (False, True):
            yield from repeat(paused, rng.randint(1, max_run))


@cocotb.test()
async def test_random_commands(dut):
    tb = TB(dut)
    await tb.start()
    count = int(os.getenv("TB_RANDOM_COMMANDS", DEFAULT_RANDOM_COMMANDS))
    assert count >= 2, "TB_RANDOM_COMMANDS must exercise a sequence of at least two commands"
    seed = cocotb.RANDOM_SEED
    rng = random.Random(seed)
    fault_rng = random.Random(f"{seed}/faults")
    for name, channel in tb.slave.items():
        channel.set_pause_generator(random_pauses(random.Random(f"{seed}/{name}"), max(G.n, G.burst)))
    for index in range(count):
        if index:
            # Always exercise the earliest legal restart once, then vary the gap.
            await tb.idle(0 if index == 1 else rng.randint(0, G.n))
        rows = rng.choice(ROW_CASES) if rng.getrandbits(1) else rng.randint(1, MAX_ROWS)
        bases = G.random_layout((rows, G.n, rows), rng)
        a = [random_row(rng, G.n, G.width) for _ in range(rows)]
        b = [random_row(rng, G.n, G.width) for _ in range(G.n)]
        # Include a clean command and a fault even in the shortest sequence.
        faults = []
        if index == 1 or (index > 1 and fault_rng.getrandbits(1)):
            for matrix in fault_rng.sample("ABC", fault_rng.randint(1, 3)):
                matrix_rows = G.n if matrix == "B" else rows
                faults.append((matrix, fault_rng.randrange(matrix_rows), fault_rng.choice(AXI_ERRORS)))
        await tb.issue(prepare(tb.ram, G, bases, a, b), faults=faults)
        await tb.wait_done()
    await tb.finish(commands=count)
