# The test double

The simplest program on our system's side of the interface (`../testbench/INTERFACE.md`), written only to test the test bench. It is not a DT and not a design proposal. It runs in its own process, uses only the Python standard library (no TraCI, libsumo or sumolib, no code of the test bench), and every record names it "test double" with its config.

| Config | Behaviour |
|---|---|
| `configs/never-reply.toml` | answers nothing: the system of the null run |
| `configs/road-state.toml` | category 1: pulls the stand-in source for the asked street at the request, waits `answer_after_s` (30 s, arbitrary), fills the reply fields from that pull |
| `configs/closure-ahead.toml` | category 6: pulls the stand-in source for the streets of its navigation at the request; after 30 s answers "keep my way" when nothing on them is reported closed, else the shortest way by length on the map from the end of its current section that avoids the pieces reported closed. Subscribes to all detectors every 60 s, only to exercise the pushed path and its cost |
| `configs/closure-ahead-keep.toml` | category 6: always "keep my way" |

Its limits are on purpose. It reads the instantaneous speed of one pull while the truth is a 90 s mean. It reads "here" as the end of the section the phone reports, which a car may turn off before. It finds the destination by its place name, which two directions of a street can share.
