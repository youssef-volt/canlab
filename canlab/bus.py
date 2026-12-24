"""A CAN bus as a fixed-priority scheduler, which is what its arbitration makes it.

CAN arbitrates bit by bit and non-destructively: every node that wants the bus sends its identifier
from the top, a dominant zero beats a recessive one, and a node that loses stops transmitting and
tries again next time the bus is idle. So the frame with the lowest identifier always wins, the
priority order is the identifier order, and the timing question - will this frame be sent before its
next copy is due - is the classical fixed-priority response-time problem, exact and closed form.
"""
import math

#: bit rates a small harness runs at, bit/s
BIT_RATES = (250_000, 500_000)

#: a standard (11-bit identifier) data frame's overhead, bits: SOF, identifier, control, CRC, ACK,
#: EOF and the interframe space, with no data and no stuffing. The data adds 8 bits a byte.
FRAME_OVERHEAD_BITS = 47

#: the worst-case bit stuffing: a stuff bit after five identical bits, so a frame can grow by a
#: quarter of its stuffable length. Supplied rather than measured, and swept in the section that
#: prices it.
STUFF_BITS_PER_RUN = 4.0


def frame_bits(data_bytes: int, stuffed: bool = False) -> int:
    """The bits a standard data frame occupies, before or after the worst-case stuffing.

    The stuffable region is everything from the start of frame to the end of the CRC, which is
    ``FRAME_OVERHEAD_BITS - 10`` bits plus the data: the last ten are the ACK slot, the end of frame
    and the interframe space, and those are not stuffed.
    """
    if data_bytes < 0 or data_bytes > 8:
        raise ValueError("a CAN data field is 0 to 8 bytes")
    bits = FRAME_OVERHEAD_BITS + 8 * data_bytes
    if not stuffed:
        return bits
    stuffable = bits - 10
    return bits + int(math.floor((stuffable - 1) / STUFF_BITS_PER_RUN))


def transmission_s(bits: int, bit_rate: int = BIT_RATES[1]) -> float:
    """How long those bits hold the bus, s."""
    if bit_rate <= 0:
        raise ValueError("a bit rate is positive")
    return bits / float(bit_rate)


def response_time_s(costs_s, periods_s, index: int, blocking_s: float = 0.0,
                    tolerance_s: float = 0.0, limit: int = 1000) -> float:
    """The worst-case time from ready to sent for one frame, by the Tindell/Joseph-Pandya fixed point.

        R = C + B + sum over higher priorities of ceil(R / T_j) * C_j

    iterated from ``R = C + B``. ``blocking_s`` is the longest frame of a lower priority that may
    already be on the bus when this one becomes ready - the one interference a fixed-priority bus
    cannot prevent, because it is non-preemptive. ``tolerance_s`` is the clock tolerance the standard
    allows, added once per interfering frame; it is zero here and priced in its own section.

    Returns ``inf`` when the iteration does not converge inside ``limit`` steps, which is the
    standard way to say "this set is not schedulable".
    """
    n = len(costs_s)
    if len(periods_s) != n:
        raise ValueError("a cost and a period for every frame")
    if not 0 <= index < n:
        raise IndexError("no such frame")
    c = costs_s[index]
    r = c + blocking_s
    for _ in range(limit):
        total = c + blocking_s
        for j in range(n):
            if j == index or costs_s[j] <= 0.0:
                continue
            #: higher priority is the lower index: the identifier order is the priority order
            if j < index:
                total += math.ceil(r / periods_s[j]) * (costs_s[j] + tolerance_s)
        if abs(total - r) <= 1e-15:
            return total
        if total > 1e6:
            return float("inf")
        r = total
    return float("inf")


def blocking_s(costs_s, index: int) -> float:
    """The longest lower-priority frame: the blocking a non-preemptive bus gives this one."""
    lower = [costs_s[k] for k in range(index + 1, len(costs_s))]
    return max(lower) if lower else 0.0


def utilisation(costs_s, periods_s) -> float:
    """The share of the bus the frame set asks for."""
    return sum(c / t for c, t in zip(costs_s, periods_s))


def response_rows(costs_s, periods_s, tolerance_s: float = 0.0, allow_overload: bool = False) -> list:
    """Every frame's response time, its deadline and whether it meets it.

    Refuses a set that asks for the whole bus or more: above 100% utilisation the fixed point can
    still converge for a single busy period while the queue never drains, so a converged answer
    would not mean the set is schedulable. That case is a refusal, not a number.
    """
    u = utilisation(costs_s, periods_s)
    if u >= 1.0 and not allow_overload:
        raise ValueError(f"the set asks for {100 * u:.1f}% of the bus; above 100% a converged "
                         f"fixed point is not evidence of schedulability")
    rows = []
    for i in range(len(costs_s)):
        b = blocking_s(costs_s, i)
        r = response_time_s(costs_s, periods_s, i, b, tolerance_s)
        rows.append({"index": i, "cost_s": costs_s[i], "period_s": periods_s[i],
                     "blocking_s": b, "response_s": r, "deadline_s": periods_s[i],
                     "schedulable": bool(r <= periods_s[i]),
                     "utilisation": costs_s[i] / periods_s[i]})
    return rows


def utilisation_bound(n: int) -> float:
    """``n (2^(1/n) - 1)``: the rate-monotonic bound, sufficient and not necessary."""
    if n <= 0:
        raise ValueError("a frame count is positive")
    return n * (2.0 ** (1.0 / n) - 1.0)
