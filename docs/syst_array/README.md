# Systolic array module contracts

| Module contract | Purpose |
| --- | --- |
| [syst_array_core](syst_array_core.md) | Multiplies each A row by the loaded B matrix through a valid-only interface. |
| [syst_array_core_rv](syst_array_core_rv.md) | Wraps the core with ready/valid flow control on A, B and C. |
| [axi4_master_top](axi4_master_top.md) | Reads A and B from memory and writes their product C through an AXI4 master interface. |
| [syst_array_ctrl](syst_array_ctrl.md) | Exposes AXI4-Lite registers to start matrix operations and read their completion status. |
