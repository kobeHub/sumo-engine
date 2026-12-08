run folder: runs/best-baseline-day-sumo-1.29.0
statistics.xml:
  vehicles loaded 2275114 inserted 2275114 running at the end 2457 waiting for insertion at the end 0
  teleports total 34973 (jam 18729 yield 13485 wrong lane 2435)
  all finished vehicles: count 2272657 mean route length m 7904.03 mean duration s 876.65 mean speed m/s 9.23 mean waiting s 129.22 mean time loss s 263.30 mean depart delay s 2.94
  wall-clock duration s 15521.43 = h 4.31 | simulated seconds per wall-clock second 5.57

tripinfo.xml.gz (trips finished within the day):
  car trips 2246934 bus trips 25723
  car trips: mean duration s 858.3 | mean distance km 7.858 | door-to-door speed km/h 33.0
  car trips: mean waiting s 127.8 | mean time loss s 260.9 | share of trip time that is time loss 0.304 | mean depart delay s 2.8

edge output, whole day, edges that cars may use: distance driven / distance the same vehicle seconds give at the limit = 0.651
  (the README does not say how its 0,71 was computed; this is one way to compute a speed against the limits)

comparison | README | this run
  car trips | 2246917 | 2246934 | difference +0.0%
  bus trips | 25724 | 25723 | difference -0.0%
  mean trip duration s | 817 | 858.3 | difference +5.1%
  mean trip distance km | 7.9 | 7.86 | difference -0.5%
  mean speed against the limits | 0.71 | 0.651 | difference -8.3%
  teleports | 2332 | 34973 | difference +1399.7%
  run time h on a 3.4 GHz CPU | 7 | 4.31 | difference -38.4%

teleports per hour of the day (from the warnings in stdout.txt): hour | jam | yield | wrong lane | collision | all
  00 | 0 | 0 | 0 | 0 | 0
  01 | 0 | 0 | 0 | 0 | 0
  02 | 0 | 0 | 0 | 0 | 0
  03 | 0 | 0 | 0 | 0 | 0
  04 | 0 | 0 | 0 | 0 | 0
  05 | 0 | 0 | 0 | 1 | 1
  06 | 5 | 8 | 2 | 6 | 21
  07 | 8 | 33 | 2 | 4 | 47
  08 | 10 | 27 | 10 | 9 | 56
  09 | 13 | 74 | 6 | 23 | 116
  10 | 45 | 106 | 8 | 23 | 182
  11 | 32 | 96 | 4 | 16 | 148
  12 | 18 | 86 | 15 | 20 | 139
  13 | 22 | 107 | 3 | 31 | 163
  14 | 29 | 125 | 11 | 30 | 195
  15 | 29 | 218 | 9 | 26 | 282
  16 | 97 | 247 | 13 | 21 | 378
  17 | 370 | 483 | 34 | 24 | 911
  18 | 1559 | 1490 | 133 | 30 | 3212
  19 | 3832 | 2883 | 419 | 33 | 7167
  20 | 6362 | 3982 | 785 | 17 | 11146
  21 | 5027 | 2796 | 775 | 8 | 8606
  22 | 1265 | 715 | 204 | 2 | 2186
  23 | 6 | 9 | 2 | 0 | 17
  day | 18729 | 13485 | 2435 | 324 | 34973

wallclock-start.txt 2026-12-07T10:43:27-06:00
wallclock-end.txt 2026-12-07T15:02:14-06:00
time -v: Elapsed (wall clock) time (h:mm:ss or m:ss): 4:18:47
time -v: Maximum resident set size (kbytes): 2241152
