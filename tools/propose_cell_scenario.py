"""Write the settings file of the cell scenario from one shortlisted disc. Every value written is a
proposal; the ones marked "assumed" in the file are assumptions of this trial (D19).

Usage:  python -I tools/propose_cell_scenario.py <shortlist-trips.json> <rank> <out.toml> [buffer_m] [output_tag] [opencellid|paper-distances]

What is derived from data here:
  the cell         centre and peak hour of the shortlisted disc
  the time window  45 min of warm-up before the peak hour, 20 min after it (one task takes 9 to 12 min)
  the base stations, one of two ways:
    opencellid       (the researcher's choice of 2026-12-06, "Use the opencelliD for now") the MBS at the site
                     ESTIMATED from the OpenCelliD cell table nearest to the disc centre, the two SBS at the
                     estimated sites nearest to the paper's distances from it; positions and distances as
                     found, nothing moved (runs/derived/estimated-site-candidates.json, copy of 2024).
                     Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0.
    paper-distances  the MBS at the disc centre, the SBS exactly at the paper's distances on the bearing with
                     the most car trips starting inside the SBS footprint in the peak hour. Not real sites.
  Both layouts are printed with the askers inside each SBS footprint; the one named is written.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, config, derived  # noqa: E402

WARM_UP_S, AFTER_S, BEARING_STEP_DEG = 2700, 1200, 5


def main(trips_file, rank, out_file, buffer_m=800.0, tag="", layout="opencellid"):
    cfg = config()
    net = Net()
    mid = net.midpoints()
    data = json.load(open(trips_file))
    disc = next(d for d in data["discs"] if d["shortlist"]["rank"] == rank)
    s = disc["shortlist"]
    c = np.array([s["x"], s["y"]])
    peak0, peak1 = s["hour"] * 3600, (s["hour"] + 1) * 3600
    starts = np.array([mid[t[1]] for t in disc["trips"] if peak0 <= t[0] < peak1 and t[2] is not None])
    radius = cfg["radio"]["sbs_radius_m"]
    print(f"disc rank {rank} at {s['lat']:.5f} N {s['lon']:.5f} E, peak hour {s['hour']}:00; {len(starts)} car trips start inside and leave the cell in that hour")
    sites = []
    mbs, mbs_note = c, "assumed: at the disc centre, not a real site"
    est = next(e for e in json.load(open(derived("estimated-site-candidates.json"))) if e["rank"] == rank)
    assert (est["x"], est["y"]) == (s["x"], s["y"]), "estimated-site-candidates.json was made for another shortlist: rerun check-estimated-sites"
    est = est["copies"]["2024"]
    em = np.array([est["mbs"]["x"], est["mbs"]["y"]])
    print(f"  OpenCelliD layout: MBS at the estimated site of {est['mbs']['operator']}, {est['mbs']['from_centre_m']:.0f} m from the disc centre"
          + (" (outside the cell)" if est["mbs"]["from_centre_m"] > cfg["disc"]["radius_m"] else ""))
    est_sites = []
    for sb in est["sbs"]:
        p = np.array([sb["x"], sb["y"]])
        n = int((np.hypot(*(starts - p).T) <= radius).sum())
        print(f"    SBS at the estimated site of {sb['operator']}, {sb['distance_m']:.0f} m from that MBS (paper: {sb['paper_distance_m']:.0f} m),"
              f" {np.hypot(*(p - c)):.0f} m from the disc centre: {n} trips start within {radius:.0f} m")
        est_sites.append((sb["distance_m"], p, n, f"estimated site of {sb['operator']} (OpenCelliD, CC BY-SA 4.0), {sb['distance_m']:.0f} m from the MBS; paper: {sb['paper_distance_m']:.0f} m"))
    print("  paper-distances layout: MBS at the disc centre")
    for dist in cfg["radio"]["sbs_distances_m"]:
        counts = []
        for b in range(0, 360, BEARING_STEP_DEG):
            p = c + dist * np.array([math.sin(math.radians(b)), math.cos(math.radians(b))])
            counts.append((int((np.hypot(*(starts - p).T) <= radius).sum()), b, p))
        n, b, p = max(counts, key=lambda x: (x[0], -x[1]))
        only = sorted(x[0] for x in counts)
        print(f"  SBS at {dist:.0f} m: trips starting within {radius:.0f} m, over {len(counts)} bearings: least {only[0]}, median {only[len(only) // 2]}, most {n} at bearing {b} degrees from north")
        sites.append((dist, p, n, f"assumed: {dist:.0f} m from the MBS at bearing {b} degrees, not a real site"))
    if layout == "opencellid":
        sites, mbs = est_sites, em
        mbs_note = (f"ESTIMATED site of {est['mbs']['operator']} from OpenCelliD (CC BY-SA 4.0), {est['mbs']['from_centre_m']:.0f} m from the disc centre;"
                    " position error of such estimates: median about 500 m")
    name = "best-congested-cell" + tag
    lines = [
        f"# Cell scenario cut from BeST around shortlisted disc rank {rank}; written by tools/propose_cell_scenario.py.",
        "# Every value is a proposal for the researcher; 'assumed' marks assumptions of this trial (D19).",
        "[paths]",
        f'scenario = "scenarios/{name}"',
        f'baseline_vehroute = "{cfg["paths"]["baseline_run"]}/vehroute.xml.gz"',
        f'runs = "runs/{name}"',
        f'output_tag = "{tag}"',
        "[cell]",
        f"centre_x = {c[0]:.1f}                 # network coordinates of BeST; {s['lat']:.5f} N {s['lon']:.5f} E",
        f"centre_y = {c[1]:.1f}",
        f"radius_m = {cfg['disc']['radius_m']:.1f}                 # D16",
        "[cut]",
        f"buffer_m = {buffer_m:.1f}                 # roads kept around the cell, so that traffic enters it as in the full run",
        "polygon_vertices = 72",
        "[window]",
        f"begin_s = {peak0 - WARM_UP_S}                   # 45 min of warm-up",
        f"end_s = {peak1 + AFTER_S}                     # 20 min after the peak hour, for the last tasks to end",
        "route_margin_s = 3600                # trips that departed up to this long before the window are cut in",
        f"peak_begin_s = {peak0}",
        f"peak_end_s = {peak1}",
        "[observations]",
        "detector_period_s = 60",
        "edge_output_period_s = 60",
        "[sim]",
        "step_length_s = 1                    # as shipped",
        f"seed = {cfg['baseline']['seed']}                        # as in the baseline day",
        "demand_factor = 1.0                  # as shipped; see the demand factor check",
        "time_to_teleport_s = 120             # as shipped",
        "[loop]",
        "state_window_s = 90                  # the twin's view: mean over this long of the per-step edge speeds",
        "min_speed_mps = 0.5",
        "just_outside_m = 500.0               # 'the same main road just outside': the edge reached this far beyond the cell",
        "offline_window_min = 3",
        "answer_delay_s = 600                 # one task takes 9 to 12 min",
        "copy_spread_s = 300",
        f"[mbs]                                # {mbs_note}",
        f"x = {mbs[0]:.1f}",
        f"y = {mbs[1]:.1f}",
    ]
    for dist, p, n, note in sites:
        lines += [f"[[sbs.sites]]                        # {note}",
                  f'name = "SBS at {dist:.0f} m"',
                  f"x = {p[0]:.1f}                          # {n} car trips start inside the footprint in the peak hour",
                  f"y = {p[1]:.1f}",
                  f"radius_m = {radius:.1f}                     # assumed: the illustration of the 2026-12-04 report"]
    lines += [
        "[follower_check]",
        "shares = [0.0, 0.25, 0.5, 0.75, 1.0]",
        "answer_delays_s = [0, 600]",
        "seeds = [251920, 251921, 251922, 251923, 251924, 251925, 251926, 251927]",
        "cases_demand_factor_and_asker_multiplier = [[1.0, 1], [1.0, 2], [1.0, 3]]   # the multiplier adds copies of askers; a parameter of the check, not of the scenario",
        'askers = ["cell", "sbs"]',
        "state_check_demand_factors = [1.0, 1.25]   # the last block of the check (other pictures of the state, and no state at all); 1.25 is the last factor before the collapse in the demand factor check",
        "parallel_runs = 12",
        "[demand_check]",
        "demand_factors = [1.0, 1.05, 1.1, 1.15, 1.2, 1.25, 1.5, 2.0]",
        "seeds = [251920, 251921, 251922]",
        "parallel_runs = 12",
    ]
    cs = cfg.get("cell_scenario", {})
    if cs.get("closure_edge") and cs.get("shortlist_rank") == rank:
        lines += ["[closure]                            # from [cell_scenario] of the trial's settings file",
                  f'edge = "{cs["closure_edge"]}"',
                  f"begin_s = {cs['closure_begin_s']}",
                  f"end_s = {cs['closure_end_s']}"]
    with open(out_file, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("written:", os.path.relpath(out_file))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 800.0, sys.argv[5] if len(sys.argv) > 5 else "",
         sys.argv[6] if len(sys.argv) > 6 else "opencellid")
