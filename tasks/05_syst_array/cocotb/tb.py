"""Drive the command interface of axi4_master_top directly."""

from cocotb.triggers import FallingEdge, Timer

from syst_array_axi import AxiTB


class TB(AxiTB):
    def __init__(self, dut):
        super().__init__(dut, cmd_start=dut.i_cmd_start, cmd_done=dut.o_cmd_done,
                         cmd_resp=dut.o_cmd_resp)

    async def start(self):
        self.dut.i_cmd_start.value = 0
        self.drive_fields(0, 0, 0, 0)
        await super().start()

    def drive_fields(self, a, b, c, rows):
        self.dut.i_cmd_addr_a.value = a
        self.dut.i_cmd_addr_b.value = b
        self.dut.i_cmd_addr_c.value = c
        self.dut.i_cmd_num_rows.value = rows

    async def program(self, arguments):
        self.drive_fields(*arguments)

    async def launch(self, cmd, *, decoy=None, faults=()):
        launch_edge = self.cycle + 1
        self.expect(cmd, faults)
        self.dut.i_cmd_start.value = 1
        await self.sample_edge()
        if decoy is not None:
            await Timer(1, unit="step")  # Change the pins just after the sampling edge.
            await self.program(decoy.arguments)
            self.dut.i_cmd_start.value = 0
        await FallingEdge(self.dut.clk)
        self.dut.i_cmd_start.value = 0
        assert self.started_at == launch_edge, self.location("missed command start")
