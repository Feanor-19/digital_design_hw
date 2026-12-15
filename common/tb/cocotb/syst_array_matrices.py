"""Memory layout and reference arithmetic for the AXI matrix commands."""

import sys
from dataclasses import dataclass, field

from syst_array import SystArrayModel, pack_row


BITS_PER_BYTE = 8
BYTE_MASK = (1 << BITS_PER_BYTE) - 1
AXI_PAGE_BYTES = 4096


def align_up(address, alignment):
    return -(-address // alignment) * alignment


@dataclass(frozen=True)
class Geometry:
    n: int
    width: int
    addr_width: int
    max_rows: int
    burst: int

    @classmethod
    def from_dut(cls, dut):
        return cls(int(dut.ARR_SIZE.value), int(dut.ARR_DATA_W.value),
                   int(dut.ADDR_W.value), (1 << int(dut.NUM_ROWS_W.value)) - 1,
                   1 << int(dut.LOG2_MAX_BURST_LEN.value))

    @property
    def row_bytes(self):
        return self.n * self.width // BITS_PER_BYTE

    @property
    def burst_bytes(self):
        return self.burst * self.row_bytes

    @property
    def memory_size(self):
        # AxiRam obtains its backing store's size with Python's len().
        return min(1 << self.addr_width, sys.maxsize)

    def legal_range(self, base, rows):
        end = base + rows * self.row_bytes
        return (0 <= base < end <= self.memory_size and base % self.row_bytes == 0
                and (base % self.burst_bytes == 0
                     or base // AXI_PAGE_BYTES == (end - 1) // AXI_PAGE_BYTES))

    def layout(self, row_counts, placements=None):
        """Allocate disjoint matrices, optionally positioning one at a page edge."""
        cursor = 0
        addresses = []
        if placements is None:
            placements = ["compact"] * len(row_counts)
        for rows, where in zip(row_counts, placements, strict=True):
            size = rows * self.row_bytes
            base = cursor
            if where == "end":
                base = align_up(cursor + size, AXI_PAGE_BYTES) - size
            elif where == "cross":
                assert size > self.burst_bytes
                base = align_up(cursor + self.burst_bytes, AXI_PAGE_BYTES) - self.burst_bytes
            elif where == "inside":
                # Exercise beat-only alignment when the matrix fits on one page.
                if size + self.row_bytes <= AXI_PAGE_BYTES:
                    base = align_up(cursor, AXI_PAGE_BYTES) + self.row_bytes
                else:
                    base = align_up(cursor, self.burst_bytes)
            elif where == "compact":
                if not self.legal_range(base, rows):
                    base = align_up(base, self.burst_bytes)
            else:
                raise ValueError(f"Unknown matrix placement {where!r}")
            if not self.legal_range(base, rows):
                raise ValueError(f"{rows} rows at {base:#x} do not fit ADDR_W={self.addr_width}")
            addresses.append(base)
            cursor = base + size
        return tuple(addresses)

    def fits(self, row_counts, placements=None):
        try:
            self.layout(row_counts, placements)
        except ValueError:
            return False
        return True

    @property
    def max_fitting_rows(self):
        """Largest command with disjoint A, B and C in this address space."""
        low, high = 0, self.max_rows
        while low < high:
            rows = (low + high + 1) // 2
            if self.fits((rows, self.n, rows)):
                low = rows
            else:
                high = rows - 1
        return low

    def random_layout(self, row_counts, rng):
        """Choose each base independently within a randomly assigned disjoint window."""
        count = len(row_counts)
        window = self.memory_size // (count * self.burst_bytes) * self.burst_bytes
        if max(row_counts) * self.row_bytes > window:
            return self.layout(row_counts)
        slots = rng.sample(range(count), count)
        bases = []
        for slot, rows in zip(slots, row_counts):
            last_offset = window - rows * self.row_bytes
            base = slot * window + rng.randint(0, last_offset // self.row_bytes) * self.row_bytes
            if rng.getrandbits(1) or not self.legal_range(base, rows):
                base -= base % self.burst_bytes
            bases.append(base)
        return tuple(bases)


def directed_matrices(g, rows, variant=0):
    """Distinct byte lanes in B and basis, overflowing and dense rows in A."""
    mask = (1 << g.width) - 1
    b = []
    for i in range(g.n):
        row = []
        for j in range(g.n):
            lane = variant + i * g.n + j + 1
            row.append(((lane << (g.width // 2)) + lane + i) & mask)
        b.append(row)
    a = []
    for i in range(rows):
        if 0 < i <= g.n:
            a.append([int(j == i - 1) for j in range(g.n)])
        else:
            a.append([(mask - i - j - variant) & mask for j in range(g.n)])
    return a, b


def matrix_bytes(matrix, g):
    return b"".join(pack_row(row, g.width).to_bytes(g.row_bytes, "little") for row in matrix)


@dataclass
class Command:
    a: int
    b: int
    c: int
    expected: list[list[int]]
    a_received: set[int] = field(default_factory=set)
    b_received: set[int] = field(default_factory=set)
    c_written: set[int] = field(default_factory=set)

    @property
    def rows(self):
        return len(self.expected)

    @property
    def arguments(self):
        return self.a, self.b, self.c, self.rows

    def __str__(self):
        return f"M={self.rows} A={self.a:#x} B={self.b:#x} C={self.c:#x}"


def prepare(ram, g, bases, a, b, *, load_a=True):
    """Snapshot the mathematical inputs before initializing possibly aliased RAM."""
    rows = len(a)
    assert 1 <= rows <= g.max_rows and len(b) == g.n
    assert all(len(row) == g.n for matrix in (a, b) for row in matrix)
    assert all(g.legal_range(base, count) for base, count in zip(bases, (rows, g.n, rows)))
    model = SystArrayModel(g.n, g.width)
    for row in reversed(b):
        model.accept_b(row)
    for row in a:
        model.accept_a(row)
    cmd = Command(*bases, list(model.expected))

    # Initialize C first so overlapping input bytes retain their original values.
    ram.write(cmd.c, bytes(byte ^ BYTE_MASK for byte in matrix_bytes(cmd.expected, g)))
    if load_a:
        ram.write(cmd.a, matrix_bytes(a, g))
    ram.write(cmd.b, matrix_bytes(b, g))
    return cmd
