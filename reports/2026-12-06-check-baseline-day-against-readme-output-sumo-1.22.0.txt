run folder: runs/best-baseline-day-sumo-1.22.0
statistics.xml:
  vehicles loaded 2275114 inserted 2275114 running at the end 2473 waiting for insertion at the end 0
  teleports total 2332 (jam 183 yield 1590 wrong lane 166)
  all finished vehicles: count 2272641 mean route length m 7904.68 mean duration s 817.03 mean speed m/s 9.27 mean waiting s 81.44 mean time loss s 208.26 mean depart delay s 0.34
  wall-clock duration s 17079.38 = h 4.74 | simulated seconds per wall-clock second 5.06

tripinfo.xml.gz (trips finished within the day):
  car trips 2246917 bus trips 25724
  car trips: mean duration s 798.7 | mean distance km 7.858 | door-to-door speed km/h 35.4
  car trips: mean waiting s 80.1 | mean time loss s 203.7 | share of trip time that is time loss 0.255 | mean depart delay s 0.3

edge output, whole day, edges that cars may use: distance driven / distance the same vehicle seconds give at the limit = 0.736
  (the README does not say how its 0,71 was computed; this is one way to compute a speed against the limits)

comparison | README | this run
  car trips | 2246917 | 2246917 | difference +0.0%
  bus trips | 25724 | 25724 | difference +0.0%
  mean trip duration s | 817 | 798.7 | difference -2.2%
  mean trip distance km | 7.9 | 7.86 | difference -0.5%
  mean speed against the limits | 0.71 | 0.736 | difference +3.7%
  teleports | 2332 | 2332 | difference +0.0%
  run time h on a 3.4 GHz CPU | 7 | 4.74 | difference -32.3%

teleports per hour of the day (from the warnings in stdout.txt): hour | jam | yield | wrong lane | collision | all
  00 | 0 | 0 | 0 | 0 | 0
  01 | 0 | 0 | 0 | 0 | 0
  02 | 0 | 0 | 0 | 0 | 0
  03 | 0 | 0 | 0 | 0 | 0
  04 | 0 | 0 | 0 | 0 | 0
  05 | 0 | 0 | 0 | 1 | 1
  06 | 0 | 12 | 3 | 4 | 19
  07 | 1 | 20 | 7 | 10 | 38
  08 | 11 | 35 | 7 | 21 | 74
  09 | 3 | 67 | 5 | 23 | 98
  10 | 20 | 104 | 16 | 37 | 177
  11 | 15 | 101 | 10 | 22 | 148
  12 | 4 | 75 | 23 | 34 | 136
  13 | 6 | 96 | 4 | 29 | 135
  14 | 17 | 142 | 12 | 33 | 204
  15 | 25 | 218 | 13 | 39 | 295
  16 | 23 | 233 | 20 | 35 | 311
  17 | 26 | 221 | 19 | 34 | 300
  18 | 14 | 146 | 10 | 32 | 202
  19 | 12 | 92 | 9 | 26 | 139
  20 | 6 | 25 | 3 | 12 | 46
  21 | 0 | 3 | 3 | 1 | 7
  22 | 0 | 0 | 2 | 0 | 2
  23 | 0 | 0 | 0 | 0 | 0
  day | 183 | 1590 | 166 | 393 | 2332

wallclock-start.txt 2026-12-06T19:05:13-06:00
wallclock-end.txt 2026-12-06T23:49:59-06:00
time -v: Elapsed (wall clock) time (h:mm:ss or m:ss): 4:44:46
time -v: Maximum resident set size (kbytes): 2044180
