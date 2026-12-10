# The interface between the test bench and our system

**Date:** 2026-12-09. **Status:** proposal, built and run with the DT stub (`../dt_stub/`; called the test double until 2026-12-10); our side confirms or changes it. **Reference:** `02-scope/02-Experimental-setup.md`, Section 7, and `02-scope/03-Prompt-specs/00-README.md`, Sections 3 to 6, in the paper repository at commit 406c9f5.

The **test bench** is the program around SUMO. It runs SUMO, plays everything outside our system (the users, their phones, the events, the passing of time) and judges the answers. **Our system** is the DT, the calls the LLM makes to it, the LLM workflow and the serving of the LLM. This document is the only thing the two share, apart from the map. The web page's `/api/state` (`app/server.py`) serves the true state to people watching; it is never a channel for our system.

## 1. Where the line runs

1. Our system is a separate process. It holds no TraCI connection and imports no code of the test bench; the test bench imports none of our system. With `--system-cmd` the test bench only starts the other process and tells it the port.
2. Everything our system learns about the world arrives through the messages below.
3. The test bench holds no parameter of the DT: what is observed, how often, how old the state may be, what context the LLM gets, how ways are found. Our side states what it observes in `subscribe` and `pull`.
4. Our system holds no parameter of the world: events, who asks, adoption, deadlines.
5. The test bench writes into SUMO only what the world does: the closures of its schedule, and the routes that users chose to follow.
6. No field of the hidden record and no SUMO vehicle id crosses to our system. Requests cross exactly in the format of `requests.schema.json`. Road pieces, lanes, junctions and detectors are named by their map ids.

## 2. Transport

One TCP connection on 127.0.0.1. The test bench listens; our system connects to the port given in the environment variable `TEST_BENCH_PORT`. Each message is one JSON object on one line, UTF-8, ending with `\n`. Every message carries `time_s`, the simulated clock in seconds of the day; `hello` is sent before the clock exists and carries `null`.

The test bench writes every line in both directions to `messages-to-system.jsonl` and `messages-from-system.jsonl` in the run folder.

## 3. At the start: the map, the same on both sides

| Order | Direction | Message |
|---|---|---|
| 1 | system → bench | `{"type":"hello","time_s":null,"system":"<name>","system_config":"<its config>"}` |
| 2 | bench → system | `{"type":"start","time_s":47700,"begin_s":47700,"end_s":55200,"step_s":1,"map":{"file":"runs/test-bench/maps/cell-map-<sha16>.json","sha256":"…"},"sources":{"pull":[…],"push":[…]},"the_clock":"…"}` |
| 3 | system → bench | any number of `subscribe` (Section 5) |
| 4 | system → bench | `{"type":"ready","time_s":47700,"map_sha256":"…"}`; the test bench stops if the checksum differs |

**The map bundle** (`cell-map-<sha16>.json`, written by `cellmap.py`; no traffic in it):

- `scenario_files`: the sha256 of `cell.net.xml`, `cell-net-tables.json`, `edges-inside-cell.txt` and `cell.detectors.add.xml`. Our side may read the net itself.
- `road_pieces`: the 847 car road pieces. Each has its id, street (or null), road class, end junctions, length, speed limit, inside the cell or not, its lanes (id, index, open to cars, length), its place name ("street at cross street"), the cross street ahead and behind, and the pieces it connects to.
- `streets`: per street, all its pieces; inside the cell, its chains in each direction with the corner they lead towards, and their sections (from cross street, to cross street, road pieces).
- `detectors`: the 344 lane-area detectors, with lane, road piece, start and end along the lane in m, and the start and end of the lane in net coordinates.

Names follow the rule of D34 exactly as coded in `build_dataset.py` of prompt dataset version 1, which the test bench imports unchanged (`vendor/prompt-dataset-v1/`). "Inside the cell" is the list of 251 road pieces in `edges-inside-cell.txt` (assumed, D32).

## 4. The clock

The test bench owns simulated time and steps SUMO by one second.

1. SUMO steps to second t. The test bench reads the true state of t.
2. The test bench sends one `step` message: `{"type":"step","time_s":t,"messages":[…]}`. It holds the requests, device updates and pushed observations of second t.
3. Our system may now send any number of `pull`, `reply`, `log`, `dt_message` and `subscribe` messages, all with `time_s` equal to t. Each `pull` is answered at once with an `observation` of the state of t.
4. Our system sends `{"type":"done","time_s":t}`. Only then does the test bench step from t to t+1, writing first any route a user adopted at t.

Our system decides how much simulated time its own work takes. It sends each output in the step of the second at which it is ready. The test bench never computes or assumes an inference time. This is the virtual clock of the proposal in D11; D11 stays open.

**Seconds and deadlines.** The state of second t is the state after SUMO's step to t. SUMO stamps a car that leaves a road piece during the step from t to t+1 with exit time t, the time in its route output. A reply sent at t therefore comes before that move, so a deadline is **met when the delivery second is at or before the deadline second**, both in SUMO's exit-time convention. The same holds for insertions: a car with depart t is inserted during the step from t to t+1. A closure from `start_s` to `end_s` holds in the states with `start_s < t <= end_s`; every run checks this against SUMO's lane permissions.

At `end_s` the test bench sends `{"type":"end","time_s":55200}` and closes the connection.

## 5. Test bench to our system

**request**: `{"type":"request","time_s":t,"request":{…}}`. The inner object is one line of `requests.jsonl`, valid under `requests.schema.json`: prompt id, category, mode, request time, request text, device context. It is sent at its request time. The prompt id is numbered in order of drawing and says nothing about the hidden record.

**device_update**: `{"type":"device_update","time_s":t,"prompt_id":"…","device_context":{…}}`. One per open request and second, from the second after the request until the reply. The device context is in the same format as in the request and is computed by the rules of version 1 from the car's own position and route at t. A car not yet departed keeps "parked before a trip". A car in a junction counts as on the piece it enters next, as in version 1. A car that has left the network, or is being teleported, gets no update. "Here" and "my way" in a call mean this context at the second of the call.

**observation**: `{"type":"observation","time_s":t,"source":"…","records":[…]}`, with `in_reply_to` (the pull id) or `subscription_id`. Every record carries `observed_at_s`; our system applies any delay itself. Two sources:

| Source (exact string) | How | Record |
|---|---|---|
| `stand-in: true state of road pieces, not a sensor` | pulled, for named road pieces | `road_piece`, `observed_at_s`, `open`, `mean_speed_mps` (SUMO's mean of the last step; the speed limit when the piece is empty), `vehicles`, `halting`, `lanes`: [`lane`, `jam_m`] |
| `lane-area detectors of the scenario` | pulled for named detectors, or pushed by subscription | `detector`, `observed_at_s`, `vehicles`, `mean_speed_mps` (null when empty), `halting`, `jam_m`, `occupancy_pct`, all of the last step |

The stand-in is for the first runs only and is labelled in every record. For lanes with a detector the jam is the detector's own. For lanes without one (outside the cell) it is computed by the same rule from the cars on the lane: halting below 5/3.6 m/s, gaps of at most 10 m (D24).

## 6. Our system to the test bench

**subscribe**: `{"type":"subscribe","time_s":t,"subscription_id":"…","source":"lane-area detectors of the scenario","detectors":"all"|[ids],"period_s":60}`. From then on the test bench pushes an observation whenever `(t − begin_s)` is a multiple of `period_s`. What to observe and how often is our system's choice.

**pull**: `{"type":"pull","time_s":t,"pull_id":"…","source":"…","road_pieces":[ids]}`, or `"detectors":[ids]` for the detector source. The answer is an `observation` with `in_reply_to`.

**reply**: `{"type":"reply","time_s":t,"prompt_id":"…","fields":{…},"text":"…","way":{"way_id":"…","road_pieces":[ids]}}`. Its delivery time is `time_s`. `fields` follows the schema of the category in `reply_fields.json`. `way` is present when `fields.way` is a way id and lists the way's road pieces in order. It starts on the piece the car is on at delivery, or on a piece ahead of it on its route. It ends on the destination piece. After that piece the test bench keeps the car's own route. Only the first reply to a request counts.

**dt_message**: `{"type":"dt_message","time_s":t,"kind":"plan notice"|"watch trigger",…}` (categories 7 and 8). Logged to `dt-messages.jsonl` for scoring; not used by categories 1 and 6.

**log**: `{"type":"log","time_s":t,"prompt_id":"…","system":"…","llm_calls":[{"time_s","prompt_tokens","answer_tokens",…}],"calls":[{"time_s","name","arguments","reply"…}],"snapshot":{…}}`. Sent with or after the reply.

**The snapshot**, proposed for the reference "best answer with the DT's knowledge"; our side confirms the fields:

| Field | Content |
|---|---|
| `at_s` | the second of the snapshot, normally the delivery |
| `system` | who made it |
| `road_pieces` | the DT's state per road piece it used: `road_piece`, `observed_at_s`, `open`, `mean_speed_mps`, `vehicles`, `halting`, `lanes` [`lane`, `jam_m`]; the format of the stand-in record |
| `detectors` | detector records it used, in the detector format |
| `events_known` | the events the DT holds: road piece, kind, since when (`observed_at_s`) |
| `ways_considered` | the ways the DT offered: way id and road pieces |

The test bench runs its own facts rule (category 1) or router (category 6) on this state. Pieces missing from the snapshot are taken at their speed limit and open.

**done**: `{"type":"done","time_s":t}` ends our system's turn for second t.

## 7. What the test bench does with a reply

- **Scored at once**, on the true state of the delivery second. Category 1: the facts per asked section by rule 4 of Section 4.2. The speed is the mean of SUMO's per-second mean speed over `truth_window_s` (90 s); the queue is the longest detector jam; the state word comes from the bands of `[scoring]`. Category 6: the true facts ahead and the best way under the true travel times with the closed pieces removed. Then the references: plain map, true state 600 s before delivery, and the DT's knowledge from the snapshot.
- **Adopted** only in category 6, only if the reply is on time (the car has not passed its deadline piece), its way can be joined and written, and the seeded draw with the run config's probability says so (D14, D28). The route is replaced from the car's current road piece: the part of its route up to where the way starts, then the way, then its own route after the destination. "Keep my way" writes nothing.

## 8. Cost

Every observation delivered, pulled or pushed, is written to `observations.jsonl`. Each line holds its second, whether it was pulled or pushed, its source, the road pieces or detectors it covers, and its size in bits. The size is the UTF-8 bytes of the message line as sent, without the newline, times 8. The sum per run is in `summary.json` (`observation_bits_total`): the sync cost of D17, counted in this encoding. A binary encoding is a matter for D17.
