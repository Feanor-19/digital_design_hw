from collections import deque


CLK_PERIOD_PS = 1000


def read_row(port):
    return [int(port[j].value) for j in range(len(port))]


def drive_row(port, row):
    for j, value in enumerate(row):
        port[j].value = value


def pack_row(row, width):
    """Pack unsigned elements with row[0] in the least significant bits."""
    limit = 1 << width
    word = 0
    for j, value in enumerate(row):
        if not 0 <= value < limit:
            raise ValueError(f"row[{j}]={value} does not fit in {width} unsigned bits")
        word |= value << (j * width)
    return word


def unpack_row(word, n, width):
    mask = (1 << width) - 1
    return [(word >> (j * width)) & mask for j in range(n)]


def identity_matrix(n):
    return [[int(i == j) for j in range(n)] for i in range(n)]


def random_row(rng, n, width):
    return [rng.getrandbits(width) for _ in range(n)]


class SystArrayModel:
    """Track accepted rows. None in the result queue denotes an early A."""

    def __init__(self, n, width):
        self.n = n
        self.mask = (1 << width) - 1
        self.b_rows = deque(maxlen=n)
        self.expected = deque()

    def reset(self):
        self.b_rows.clear()
        self.expected.clear()

    def accept_b(self, row):
        self.b_rows.appendleft(tuple(row))

    def accept_a(self, row):
        if len(self.b_rows) < self.n:
            self.expected.append(None)
            return
        result = [
            sum(x * y for x, y in zip(row, column)) & self.mask
            for column in zip(*self.b_rows)
        ]
        self.expected.append(result)
