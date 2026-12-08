run folder: runs/best-baseline-day
statistics.xml:
  vehicles loaded 2275114 inserted 2275114 running at the end 2460 waiting for insertion at the end 0
  teleports total 38041 (jam 20602 yield 14397 wrong lane 2741)
  all finished vehicles: count 2272654 mean route length m 7903.97 mean duration s 881.12 mean speed m/s 9.22 mean waiting s 132.75 mean time loss s 267.45 mean depart delay s 2.98
  wall-clock duration s 16125.41 = h 4.48 | simulated seconds per wall-clock second 5.36

tripinfo.xml.gz (trips finished within the day):
  car trips 2246930 bus trips 25724
  car trips: mean duration s 862.8 | mean distance km 7.858 | door-to-door speed km/h 32.8
  car trips: mean waiting s 131.3 | mean time loss s 265.0 | share of trip time that is time loss 0.307 | mean depart delay s 2.9

edge output, whole day, edges that cars may use: distance driven / distance the same vehicle seconds give at the limit = 0.647
  (the README does not say how its 0,71 was computed; this is one way to compute a speed against the limits)

comparison | README | this run
  car trips | 2246917 | 2246930 | difference +0.0%
  bus trips | 25724 | 25724 | difference +0.0%
  mean trip duration s | 817 | 862.8 | difference +5.6%
  mean trip distance km | 7.9 | 7.86 | difference -0.5%
  mean speed against the limits | 0.71 | 0.647 | difference -8.9%
  teleports | 2332 | 38041 | difference +1531.3%
  run time h on a 3.4 GHz CPU | 7 | 4.48 | difference -36.0%

teleports per hour of the day (from the warnings in stdout.txt): hour | jam | yield | wrong lane | collision | all
  00 | 0 | 0 | 0 | 0 | 0
  01 | 0 | 0 | 0 | 0 | 0
  02 | 0 | 0 | 0 | 0 | 0
  03 | 0 | 0 | 0 | 0 | 0
  04 | 0 | 0 | 0 | 0 | 0
  05 | 0 | 1 | 1 | 1 | 3
  06 | 8 | 6 | 1 | 2 | 17
  07 | 17 | 19 | 7 | 1 | 44
  08 | 18 | 27 | 15 | 13 | 73
  09 | 15 | 83 | 8 | 20 | 126
  10 | 24 | 93 | 19 | 15 | 151
  11 | 24 | 76 | 9 | 10 | 119
  12 | 22 | 114 | 17 | 13 | 166
  13 | 19 | 93 | 19 | 22 | 153
  14 | 44 | 172 | 18 | 29 | 263
  15 | 36 | 244 | 17 | 28 | 325
  16 | 111 | 331 | 36 | 21 | 499
  17 | 369 | 490 | 53 | 26 | 938
  18 | 1794 | 1593 | 148 | 32 | 3567
  19 | 3897 | 3002 | 453 | 23 | 7375
  20 | 6929 | 4177 | 838 | 28 | 11972
  21 | 5653 | 3053 | 865 | 13 | 9584
  22 | 1605 | 801 | 213 | 4 | 2623
  23 | 17 | 22 | 4 | 0 | 43
  day | 20602 | 14397 | 2741 | 301 | 38041

wallclock-start.txt 2026-12-06T14:34:49-06:00
wallclock-end.txt 2026-12-06T19:03:40-06:00
time -v: Elapsed (wall clock) time (h:mm:ss or m:ss): 4:28:51
time -v: Maximum resident set size (kbytes): 2215088
