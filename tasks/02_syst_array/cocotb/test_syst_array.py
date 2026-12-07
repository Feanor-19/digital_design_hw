import random

import cocotb

from tb import TB


NUM_RANDOM_STEPS = 1000
MAX_ROW_IDLE = 3
TEST_TIMEOUT_US = 100


def identity_matrix(n):
    return [[int(i == j) for j in range(n)] for i in range(n)]


@cocotb.test(timeout_time=TEST_TIMEOUT_US, timeout_unit="us")
async def test_b_row_stream(dut):
    tb = TB(dut)
    await tb.reset()
    n = tb.n
    identity = identity_matrix(n)
    stream = [
        [(i + 1 + j) & tb.mask for j in range(n)]
        for i in range(2 * n + 1)
    ]
    replacement = [value ^ tb.mask for value in stream[-1]]

    try:
        # Multiplying by I returns each row of the current B in order.
        for length in (n + 1, 2 * n + 1):
            await tb.send_rows("B", stream[:length])
            await tb.send_matrix("A", identity)
        await tb.send_rows("B", [replacement])
        await tb.send_matrix("A", identity)

        await tb.finish()
        assert {1, n + 1, 2 * n + 1} <= tb.stats.b_run_lengths.keys(), tb.stats.b_run_lengths
    finally:
        tb.report()


@cocotb.test(timeout_time=TEST_TIMEOUT_US, timeout_unit="us")
async def test_directed(dut):
    tb = TB(dut)
    await tb.reset()
    n = tb.n
    identity = identity_matrix(n)
    weights = [[int(j == i or j == i + 1) for j in range(n)] for i in range(n)]
    all_max = [[tb.mask] * n for _ in range(n)]

    # Gaps count idle edges before a row. A counts only edges with busy low.
    schedule = [
        ("B", weights,  0, 0),
        ("A", identity, 0, 0),
        ("A", all_max,  0, 0),
        ("B", all_max,  0, 0),
        ("B", identity, 0, 1),
        ("A", weights,  1, 1),
        ("B", all_max,  0, 2),
        ("A", all_max,  2, 2),
        ("B", weights,  0, 3),
        ("A", identity, n + 2, 0),
    ]
    try:
        for kind, matrix, first_gap, row_gap in schedule:
            await tb.send_matrix(kind, matrix, [first_gap] + [row_gap] * (n - 1))

        stats = tb.stats
        assert set(stats.transitions) == {"A->A", "A->B", "B->A", "B->B"}, stats.transitions
        assert stats.b_run_lengths[n + 1] > 0, stats.b_run_lengths
        assert {0, 1, 2, n + 2} <= stats.b_to_a_free_gaps.keys(), stats.b_to_a_free_gaps
        assert stats.c_to_b_gaps[0] > 0, stats.c_to_b_gaps
        if n > 1:
            assert {0, 1, 2} <= stats.row_gaps["A"].keys(), stats.row_gaps["A"]
            assert {0, 1, 2, 3} <= stats.row_gaps["B"].keys(), stats.row_gaps["B"]
        await tb.finish()
    finally:
        tb.report()


@cocotb.test(timeout_time=TEST_TIMEOUT_US + NUM_RANDOM_STEPS, timeout_unit="us")
async def test_random_traffic(dut):
    tb = TB(dut)
    await tb.reset()
    rng = random.Random(cocotb.RANDOM_SEED)
    dut._log.info(
        "Seed %d, random input batches %d",
        cocotb.RANDOM_SEED, NUM_RANDOM_STEPS,
    )

    def random_rows(count):
        return [[rng.getrandbits(tb.width) for _ in range(tb.n)] for _ in range(count)]

    try:
        await tb.send_rows("B", random_rows(tb.n))
        for _ in range(NUM_RANDOM_STEPS):
            kind = rng.choice(("A", "B"))
            count = rng.randint(1, 2 * tb.n + 1) if kind == "B" else tb.n
            max_gap = rng.choice((0, MAX_ROW_IDLE))
            gaps = [rng.randint(0, max_gap) for _ in range(count)]
            await tb.send_rows(kind, random_rows(count), gaps)
        await tb.send_matrix("A", identity_matrix(tb.n))
        await tb.finish()
    finally:
        tb.report()
