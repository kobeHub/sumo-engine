"""Write the settings file of a cell scenario for another baseline day (another SUMO version): the cell, the
time window, the base stations and every other setting are copied unchanged from an existing settings file;
only the paths change.

Usage:  python -I tools/carry_cell_scenario.py <in.toml> <out.toml> <scenario name> <baseline vehroute> <note>
  <scenario name>      the scenario goes to scenarios/<name>, its runs to runs/<name>
  <baseline vehroute>  the route output of the baseline day the cars are cut from
  <note>               one line for the head of the file (why the copy was made)
Counts in the comments of the copied lines (askers inside an SBS footprint) are those of the day the source
file was written for; the checks print the counts of the new day.
"""
import os
import re
import sys
import tomllib


def main(src, dst, name, vehroute, note):
    lines = open(src).read().splitlines()
    out, seen = [], set()
    for line in lines:
        m = re.match(r"(scenario|baseline_vehroute|runs|output_tag) = ", line)
        if m:
            value = {"scenario": f"scenarios/{name}", "baseline_vehroute": vehroute, "runs": f"runs/{name}", "output_tag": ""}[m.group(1)]
            line = f'{m.group(1)} = "{value}"'
            seen.add(m.group(1))
        out.append(line)
    assert seen == {"scenario", "baseline_vehroute", "runs", "output_tag"}, seen
    head = [f"# {note}",
            f"# Copied by tools/carry_cell_scenario.py from {os.path.basename(src)}: cell, window, base stations and all other settings unchanged; only [paths] differ.",
            "# Counts in the comments below are those of the day the source file was written for."]
    with open(dst, "w") as f:
        f.write("\n".join(head + out) + "\n")
    a, b = tomllib.load(open(src, "rb")), tomllib.load(open(dst, "rb"))
    a.pop("paths"), b.pop("paths")
    assert a == b
    print("written:", dst, "| every table but [paths] equal to the source:", a == b)


if __name__ == "__main__":
    main(*sys.argv[1:6])
