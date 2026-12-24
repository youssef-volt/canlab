"""The numbers in the README, generated from the model so the two cannot disagree.

Every section below owns one block of README.md between a CANLAB:BEGIN and a CANLAB:END marker.
`sections()` is the single registry of them: the generator writes what it lists, and the check
refuses a README block that no section owns, so a section that silently writes nothing cannot pass.
"""
import itertools
import sys

from canlab import bus as B

#: the four-frame worked set: data length in bytes, period in ms
WORKED = [(1, 10.0), (2, 20.0), (4, 50.0), (8, 100.0)]


def _fmt_us(x):
    return "—" if x == float("inf") else f"{x * 1e6:.1f}"


def _table(headers, rows, align=None):
    align = align or ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(align) + " |"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def section_wire():
    """What a standard data frame costs on the wire, before and after worst-case stuffing."""
    rows = []
    for n in range(1, 9):
        plain, stuffed = B.frame_bits(n), B.frame_bits(n, True)
        rows.append([n, plain, stuffed, f"{100 * (stuffed / plain - 1):.1f}%",
                     _fmt_us(B.transmission_s(stuffed, 250_000)),
                     _fmt_us(B.transmission_s(stuffed, 500_000))])
    return _table(["data, bytes", "bits", "bits, worst-case stuffing", "growth",
                   "at 250 kbit/s, µs", "at 500 kbit/s, µs"], rows,
                  ["---:"] * 6)


def section_worked():
    """The worked set, frame by frame."""
    costs = [B.transmission_s(B.frame_bits(n, True)) for n, _ in WORKED]
    periods = [t / 1000.0 for _, t in WORKED]
    rows = []
    for i, r in enumerate(B.response_rows(costs, periods)):
        rows.append([i + 1, WORKED[i][0], f"{WORKED[i][1]:g}", _fmt_us(r["cost_s"]),
                     _fmt_us(r["blocking_s"]), _fmt_us(r["response_s"]),
                     f"{100 * r['response_s'] / r['deadline_s']:.1f}%"])
    total_u = sum(c / t for c, t in zip(costs, periods))
    bound = B.utilisation_bound(len(costs))
    #: the verdict is read off the numbers, not asserted: this set is light, and the bound passes it
    verdict = ("The bound passes this set too; it is far too lightly loaded to separate the two "
               "tests. The set where they disagree is the one in the tolerance section."
               if total_u <= bound else
               "The bound rejects this set while the exact test passes it, which is the reason the "
               "exact test exists.")
    return (_table(["frame", "data, bytes", "period, ms", "cost, µs", "blocking, µs",
                    "response, µs", "of deadline"], rows, ["---:"] * 7)
            + f"\n\nTotal utilisation {100 * total_u:.1f}% against the rate-monotonic bound of "
              f"{100 * bound:.1f}%. {verdict}")


def section_tolerance():
    """Oscillator tolerance, swept: the effect is a threshold, and past it the set is an overload."""
    n = 4
    costs = [B.transmission_s(B.frame_bits(8))] * n      # 222 µs each
    periods = [0.000900] * n
    rows = []
    for k in range(0, 8):
        eps = k * 0.001
        cs = [c * (1 + eps) for c in costs]
        ts = [t * (1 - eps) for t in periods]
        try:
            r = B.response_rows(cs, ts)[-1]
        except ValueError:
            u = B.utilisation(cs, ts)
            rows.append([f"{eps * 100:.1f}%", f"**refused** ({100 * u:.1f}% load)",
                         _fmt_us(ts[-1]), "**no answer**"])
            break
        rows.append([f"{eps * 100:.1f}%", _fmt_us(r["response_s"]), _fmt_us(r["deadline_s"]),
                     "meets" if r["schedulable"] else "**misses**"])
    u0 = B.utilisation(costs, periods)
    bound = B.utilisation_bound(n)
    head = (f"This set runs at {100 * u0:.1f}% utilisation, above the rate-monotonic bound of "
            f"{100 * bound:.1f}%, and at zero tolerance the exact test still passes it "
            f"({_fmt_us(B.response_rows(costs, periods)[-1]['response_s'])} µs against a "
            f"{_fmt_us(periods[-1])} µs deadline).")
    return (head + "\n\n"
            + _table(["clock tolerance", "response, µs", "deadline, µs", "verdict"], rows,
                     ["---:", "---:", "---:", ":---:"])
            + "\n\nThe tolerance here widens every transmission by (1+ε) and shortens every "
              "deadline by (1-ε): a bracket, not the standard's own tolerance formula, which is "
              "named in Limits.\n\n"
              "The table stops at 0.7% because the model refuses it: there the set asks for 100.1% "
              "of the bus, and a converged fixed point on an overload is not evidence of anything. "
              "With the guard lifted the same row returns "
              f"{_fmt_us(B.response_rows([c * 1.007 for c in costs], [t * 0.993 for t in periods], allow_overload=True)[-1]['response_s'])} µs "
              "- every higher-priority frame counted twice, because the iteration crosses a period "
              "boundary - and that number, 75% above the deadline, is an overload's answer rather "
              "than a schedule's. An earlier draft of this table printed it as a deadline miss. The "
              "refusal was the correct answer, and the check that reads the load is what caught it.\n\n"
              "What the valid rows show is a threshold rather than a slope: from 0.0% to 0.6% the "
              "response grows by 5 µs while the deadline shrinks by 5 µs, and the margin is spent "
              "linearly, until there is none. A design that lands in the last valid row has no margin "
              "left for the tolerance it was analysed with, and no way to tell from the row itself.")


def section_priority():
    """What priority assignment moves, and what it leaves exactly alone."""
    frames = [(8, 100.0), (4, 50.0), (2, 20.0), (1, 10.0)]
    costs = [B.transmission_s(B.frame_bits(n, True)) for n, _ in frames]
    periods = [t / 1000.0 for _, t in frames]
    lowest, highest, misses = set(), set(), 0
    for perm in itertools.permutations(range(len(frames))):
        rows = B.response_rows([costs[i] for i in perm], [periods[i] for i in perm])
        lowest.add(round(rows[-1]["response_s"] * 1e6, 3))
        highest.add(round(rows[0]["response_s"] * 1e6, 3))
        misses += 0 if all(r["schedulable"] for r in rows) else 1
    return (f"Over all {len(list(itertools.permutations(range(4))))} assignments of the four "
            f"identifiers, the lowest-priority frame's response takes "
            f"{'exactly one value: ' + ', '.join(f'{v:.1f} µs' for v in sorted(lowest)) if len(lowest) == 1 else str(sorted(lowest))}, "
            f"and the highest-priority frame's takes {len(highest)}: "
            f"{', '.join(f'{v:.1f}' for v in sorted(highest))} µs. "
            f"Assignments that miss a deadline: {misses} of 24.\n\n"
            f"The lowest frame's answer does not move because no period in this set is short enough "
            f"for any frame to be released twice inside its response window: the interference is the "
            f"plain sum of the other three costs whatever the order. The highest frame's answer moves "
            f"only by its blocking term, which is the longest frame now below it - 222, 192 or 158 µs. "
            f"Priority order therefore does not decide who is late here; the total load does.")


SECTIONS = [
    ("wire", "A frame's cost on the wire", section_wire),
    ("worked", "The worked set", section_worked),
    ("tolerance", "Clock tolerance is a threshold", section_tolerance),
    ("priority", "What priority assignment moves", section_priority),
]


def sections():
    return [s[0] for s in SECTIONS]


def render():
    """Every block's full text, heading included, so the heading cannot drift from its table."""
    return {name: f"### {title}\n\n{body()}" for name, title, body in SECTIONS}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] != "render":
        print(__doc__.strip().splitlines()[0])
        print("\nusage: python3 -m canlab.bench render")
        return 0
    for name, text in render().items():
        print(f"<!-- CANLAB:BEGIN {name} -->")
        print(text)
        print(f"<!-- CANLAB:END {name} -->\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
