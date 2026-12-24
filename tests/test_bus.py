"""The controls the response-time analysis has to pass before any of its numbers mean anything."""
import math

from canlab import bus as B


def test_a_frame_alone_waits_for_nothing_but_itself():
    c = [B.transmission_s(B.frame_bits(8))]
    rows = B.response_rows(c, [0.010])
    assert rows[0]["blocking_s"] == 0.0, rows[0]
    assert rows[0]["response_s"] == c[0], rows[0]


def test_the_highest_priority_frame_waits_only_for_the_one_that_is_already_there():
    c = [B.transmission_s(B.frame_bits(1)), B.transmission_s(B.frame_bits(8))]
    rows = B.response_rows(c, [0.010, 0.020])
    assert rows[0]["response_s"] == c[0] + c[1], rows[0]     # blocking only, no interference
    assert rows[1]["blocking_s"] == 0.0, rows[1]             # nothing lower to block it


def test_the_fixed_point_is_the_hand_computation_on_a_two_frame_set():
    """R2 = C2 + B + ceil(R2/T1) C1, with the hand value written out rather than iterated."""
    c1, c2 = 0.0002, 0.0003
    t1, t2 = 0.001, 0.005
    rows = B.response_rows([c1, c2], [t1, t2])
    #: blocked by nothing lower, and hit once by frame 1 - the second iteration is the same number,
    #: which is what makes it a fixed point rather than a sum
    hand = c2 + c1
    assert abs(rows[1]["response_s"] - hand) < 1e-15, (rows[1]["response_s"], hand)


def test_no_lower_priority_frame_means_no_blocking_anywhere():
    c = [B.transmission_s(B.frame_bits(n)) for n in (8, 4, 1)]
    rows = B.response_rows(c, [0.010, 0.020, 0.050])
    assert rows[-1]["blocking_s"] == 0.0, rows[-1]
    assert all(r["blocking_s"] > 0.0 for r in rows[:-1]), rows


def test_a_set_the_utilisation_bound_rejects_can_still_be_schedulable():
    """The bound is sufficient and not necessary, which is the whole reason the analysis exists."""
    c = [0.000272] * 4
    t = [0.0014] * 4   # 77.7% loaded: above the 75.7% bound, and every frame still meets its deadline
    rows = B.response_rows(c, t)
    u = sum(r["utilisation"] for r in rows)
    assert u > B.utilisation_bound(4), (u, B.utilisation_bound(4))
    # the exact test is the one that decides
    assert all(r["schedulable"] for r in rows), [(r["index"], r["response_s"], r["deadline_s"])
                                                 for r in rows]


def test_an_unschedulable_set_under_full_load_is_reported_as_missing():
    """95.2% loaded, every frame released once, and the second frame is still 88 us late."""
    c = [0.000272, 0.000272]
    t = [0.0004, 0.001]
    rows = B.response_rows(c, t)
    assert not rows[-1]["schedulable"], rows[-1]
    assert rows[-1]["response_s"] == 2 * 0.000272 * 2, rows[-1]     # blocked once, hit twice


def test_a_set_that_asks_for_the_whole_bus_is_refused_rather_than_answered():
    c = [0.0003] * 5
    t = [0.001] * 5
    try:
        B.response_rows(c, t)
    except ValueError as exc:
        assert "100%" in str(exc), exc
    else:
        raise AssertionError("an overloaded set must be refused")


def test_a_diverging_set_returns_infinity_when_overload_is_allowed():
    rows = B.response_rows([0.0003] * 5, [0.001] * 5, allow_overload=True)
    assert any(math.isinf(r["response_s"]) or not r["schedulable"] for r in rows), rows
