# canlab

<p align="center">
  <img alt="ci" src="https://github.com/youssef-volt/canlab/actions/workflows/ci.yml/badge.svg">
</p>

A CAN bus is a shared wire with a priority rule built into the wiring, and this repository answers
the one timing question that follows from it: will a frame be sent before its next copy is due. The
rule is arbitration. Every node that wants the bus sends its identifier from the most significant
bit; a dominant zero beats a recessive one, and a node that loses stops transmitting and tries again
when the bus next falls idle. So the lowest identifier always wins, the identifier order is the
priority order, and a CAN bus is a fixed-priority scheduler that cannot preempt a frame already
started. That is exactly the system Tindell, Burns and Wellings analysed in 1995 (Real-Time Systems 9:147-171),
and this repository
applies their fixed point rather than inventing one:

    R_i = C_i + B_i + sum over higher priorities j of ceil(R_i / T_j) * C_j

where `C` is the time a frame holds the bus, `T` its period, `B` the longest frame of a lower
priority that may already be on the wire when this one becomes ready, and `R` the worst case from
ready to sent, found by iterating from `R = C + B` until it stops growing. `B` is the one interference
a non-preemptive bus cannot prevent, and it is the only place a frame's own priority assignment
enters its answer.

Everything below is generated from `canlab/bench.py` and checked against it by
`python3 -m canlab.check`, so a number in this file that the code cannot produce fails the build.

## A frame's cost on the wire

A standard (11-bit identifier) data frame is 47 bits of overhead plus 8 bits a byte, and bit stuffing
can add a quarter of the stuffable part in the worst case - a stuff bit after every five identical
bits. The stuffable region ends with the CRC; the last ten bits, the ACK slot, end of frame and
interframe space, are not stuffed.

<!-- CANLAB:BEGIN wire -->
### A frame's cost on the wire

| data, bytes | bits | bits, worst-case stuffing | growth | at 250 kbit/s, µs | at 500 kbit/s, µs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 55 | 66 | 20.0% | 264.0 | 132.0 |
| 2 | 63 | 76 | 20.6% | 304.0 | 152.0 |
| 3 | 71 | 86 | 21.1% | 344.0 | 172.0 |
| 4 | 79 | 96 | 21.5% | 384.0 | 192.0 |
| 5 | 87 | 106 | 21.8% | 424.0 | 212.0 |
| 6 | 95 | 116 | 22.1% | 464.0 | 232.0 |
| 7 | 103 | 126 | 22.3% | 504.0 | 252.0 |
| 8 | 111 | 136 | 22.5% | 544.0 | 272.0 |
<!-- CANLAB:END wire -->

## The worked set

Four frames at 500 kbit/s with periods of 10, 20, 50 and 100 ms, identifiers assigned in that order.

<!-- CANLAB:BEGIN worked -->
### The worked set

| frame | data, bytes | period, ms | cost, µs | blocking, µs | response, µs | of deadline |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 10 | 132.0 | 272.0 | 404.0 | 4.0% |
| 2 | 2 | 20 | 152.0 | 272.0 | 556.0 | 2.8% |
| 3 | 4 | 50 | 192.0 | 272.0 | 748.0 | 1.5% |
| 4 | 8 | 100 | 272.0 | 0.0 | 748.0 | 0.7% |

Total utilisation 2.7% against the rate-monotonic bound of 75.7%. The bound passes this set too; it is far too lightly loaded to separate the two tests. The set where they disagree is the one in the tolerance section.
<!-- CANLAB:END worked -->

## Clock tolerance is a threshold

Real oscillators are not exact, so the standard allows a relative tolerance. The model here brackets
it the blunt way: every transmission is widened by (1+ε) and every deadline is shortened by (1-ε). It
is not the standard's own tolerance formula, which is named in Limits, but it is conservative and it
shows the shape of the effect.

<!-- CANLAB:BEGIN tolerance -->
### Clock tolerance is a threshold

This set runs at 98.7% utilisation, above the rate-monotonic bound of 75.7%, and at zero tolerance the exact test still passes it (888.0 µs against a 900.0 µs deadline).

| clock tolerance | response, µs | deadline, µs | verdict |
| ---: | ---: | ---: | :---: |
| 0.0% | 888.0 | 900.0 | meets |
| 0.1% | 888.9 | 899.1 | meets |
| 0.2% | 889.8 | 898.2 | meets |
| 0.3% | 890.7 | 897.3 | meets |
| 0.4% | 891.6 | 896.4 | meets |
| 0.5% | 892.4 | 895.5 | meets |
| 0.6% | 893.3 | 894.6 | meets |
| 0.7% | **refused** (100.1% load) | 893.7 | **no answer** |

The tolerance here widens every transmission by (1+ε) and shortens every deadline by (1-ε): a bracket, not the standard's own tolerance formula, which is named in Limits.

The table stops at 0.7% because the model refuses it: there the set asks for 100.1% of the bus, and a converged fixed point on an overload is not evidence of anything. With the guard lifted the same row returns 1564.9 µs - every higher-priority frame counted twice, because the iteration crosses a period boundary - and that number, 75% above the deadline, is an overload's answer rather than a schedule's. An earlier draft of this table printed it as a deadline miss. The refusal was the correct answer, and the check that reads the load is what caught it.

What the valid rows show is a threshold rather than a slope: from 0.0% to 0.6% the response grows by 5 µs while the deadline shrinks by 5 µs, and the margin is spent linearly, until there is none. A design that lands in the last valid row has no margin left for the tolerance it was analysed with, and no way to tell from the row itself.
<!-- CANLAB:END tolerance -->

## What priority assignment moves

The same four frames, identifiers reassigned: 24 permutations, the fixed point run on each.

<!-- CANLAB:BEGIN priority -->
### What priority assignment moves

Over all 24 assignments of the four identifiers, the lowest-priority frame's response takes exactly one value: 748.0 µs, and the highest-priority frame's takes 3: 404.0, 424.0, 464.0 µs. Assignments that miss a deadline: 0 of 24.

The lowest frame's answer does not move because no period in this set is short enough for any frame to be released twice inside its response window: the interference is the plain sum of the other three costs whatever the order. The highest frame's answer moves only by its blocking term, which is the longest frame now below it - 222, 192 or 158 µs. Priority order therefore does not decide who is late here; the total load does.
<!-- CANLAB:END priority -->

## Limits

- **The tolerance model is a bracket, not the standard.** CAN's own worst-case transmission time with oscillator tolerance is a longer expression, and the schedulability analysis that goes with it (Davis, Burns, Bril and Lukkien, Real-Time Systems 35:239-272, 2007, which corrects the 1995
  analysis) accounts for the tolerance per frame and per bit differently. The (1+ε)/(1-ε) widening here is conservative in the direction that matters for a go/no-go answer and wrong in detail; a design that needs the exact figure needs the published formula, not this one.
- **Error frames are not modelled.** A node that detects an error transmits an error frame and the frame is retried, which adds time this analysis does not charge. A bus with a failing node is not described by these numbers.
- **The analysis assumes the bus empties between busy periods** - total utilisation below 100%. Above that the fixed point can still converge for one busy period while the queue never drains, so a converged answer is not by itself a proof of schedulability there. `canlab.check` refuses a set at or above 100%.
- **Only standard 11-bit frames.** Extended 29-bit frames cost more overhead and the stuffing region is longer; nothing here computes them.
- **The data field is 0 to 8 bytes** and the model refuses more. CAN FD, with its longer payloads and its separate arbitration and data bit rates, is a different frame entirely and is not this model.
- **One bus, one bit rate.** No gateways, no bridges, no mixed-rate segments.
- **Worst case, not typical.** Every number here is the case where every interfering frame arrives at the worst possible instant. Real traffic is usually better and never worse, which is what makes the bound useful, and it says nothing about jitter or about how often the worst case happens.

## How to check

The tables in this file are output, not source. To confirm the repository is consistent:

    python3 -m canlab.check

which runs the suite, regenerates every block from the model, and fails if the README disagrees with
the generator, if a section writes no block, if a block no section owns is present, or if
`docs/index.html` is not what the page builder produces from the same blocks. That command is also the whole of `.github/workflows/ci.yml`, so the badge above is
this check running on every push rather than a claim about it. To regenerate both
after a change to the model:

    python3 -m canlab.bench render   # what the blocks should say
    python3 -m canlab.check --write  # put that in the README, then check it

`--write` rewrites the blocks and nothing else: the prose outside the markers is the author's and the
generator never touches it.
