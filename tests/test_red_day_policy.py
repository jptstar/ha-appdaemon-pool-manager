"""Red-day filtration policy (0.10.23).

Incident of 2026-11-30 (a red Tempo day): in Intelligent mode the pump ran from
08:14 to 11:44 on "Rattrapage de jour ... réseau autorisé" because the daily
quota was late, paying the HPJR price (about 0.73 EUR/kWh). From now on, while
the red-day peak tariff runs, nothing is paid at the grid price to catch up:
the missing time is repaid on solar surplus, between 22:00 and midnight on the
red day's off-peak tariff, or another day. PAC circulation, freeze protection,
forced stop and the solar paths are unchanged.
"""
import datetime as dt
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "apps" / "pool_manager"))

import red_day_campaign as rd  # noqa: E402

BASE = dict(
    i=0, day=10, minute=12 * 60, second=0, tariff="HPJR", entity=True, interdit=True, creuses=True,
    mode="Intelligent", water=26.0, done_ratio=0.2, pump_on=False, speed=60, since_on_s=5000,
    since_off_s=5000, pv=0.0, load=500.0, pac_need=False, forced_stop=False, measure=False,
    stabilisation=False, brassage=False, stable_s=None, manque_s=None,
)


def decide(**overrides):
    case = dict(BASE, **overrides)
    calls, objective, error = rd.run_case(case)
    assert error is None, error
    return calls


def labels(calls):
    return [c[1] for c in calls if c[0] == "msg"]


def starts(calls):
    return [(c[1], c[2]) for c in calls if c[0] == "start"]


def stops(calls):
    return [c for c in calls if c[0] == "off"]


# ----------------------------------------------------------------- the incident
def test_pump_stops_instead_of_catching_up_on_the_grid_in_the_red_peak():
    # The exact 2026-11-30 situation: running, quota late, no surplus left.
    calls = decide(pump_on=True, manque_s=2000)
    assert not any(c[0] == "set" for c in calls)
    assert stops(calls) and labels(calls) == ["Conso maison forte"]


def test_same_situation_on_a_blue_day_still_catches_up():
    calls = decide(pump_on=True, manque_s=2000, tariff="HPJB")
    assert ("set", 55) in [tuple(c) for c in calls]
    assert labels(calls) == ["Rattrapage de jour"]


def test_pump_is_not_started_for_a_catch_up_in_the_red_peak():
    calls = decide()
    assert starts(calls) == []
    assert labels(calls) == ["Jour rouge : rattrapage différé"]


def test_pump_is_started_for_a_catch_up_on_a_blue_day():
    calls = decide(tariff="HPJB")
    assert starts(calls) == [(55, "rattrapage")]
    assert labels(calls) == ["Rattrapage retard"]


def test_solar_surplus_still_starts_the_pump_in_the_red_peak():
    calls = decide(pv=5000.0, load=500.0, stable_s=2000)
    assert starts(calls) == [(100, "surplus_solaire")]
    assert labels(calls) == ["Surplus solaire"]


def test_evening_supplement_is_not_paid_at_the_red_peak_price():
    calls = decide(minute=19 * 60, pump_on=True)
    assert stops(calls) and labels(calls) == ["Jour rouge : pompe arrêtée"]
    assert not any(c[0] == "set" for c in calls)


def test_evening_supplement_unchanged_on_a_blue_day():
    calls = decide(minute=19 * 60, pump_on=True, tariff="HPJB")
    assert labels(calls) == ["Complément soir"]
    assert stops(calls) == []


def test_quota_guarantee_does_not_force_the_pump_in_the_red_peak():
    # 21:00, almost nothing filtered, deadline 23:50: the guarantee is critical.
    calls = decide(minute=21 * 60, done_ratio=0.0, tariff="HPJB")
    assert any("quota" in label.lower() or "Complément" in label for label in labels(calls))
    calls = decide(minute=21 * 60, done_ratio=0.0)
    assert not any("quota" in label.lower() for label in labels(calls))
    assert starts(calls) == []


def test_pac_circulation_is_never_cut_by_the_red_peak_rule():
    calls = decide(pump_on=True, pac_need=True, manque_s=2000)
    assert not any("rattrapage" in label.lower() for label in labels(calls))
    assert not [c for c in stops(calls) if "jour rouge" in c[1]]


def test_the_rule_is_inactive_without_a_tariff_sensor_or_when_disabled():
    for kw in (dict(entity=False), dict(interdit=False)):
        calls = decide(pump_on=True, manque_s=2000, **kw)
        assert labels(calls) == ["Rattrapage de jour"], kw


def test_an_unreadable_tariff_sensor_never_blocks_anything():
    for tariff in ("unavailable", "unknown", None):
        calls = decide(pump_on=True, manque_s=2000, tariff=tariff)
        assert labels(calls) == ["Rattrapage de jour"], tariff


def test_other_modes_and_forced_stop_are_untouched():
    assert labels(decide(mode="Marche Forcée")) == ["Marche forcée"]
    assert labels(decide(mode="Hors Gel")) == ["Hors gel"]
    assert stops(decide(forced_stop=True, pump_on=True))


# -------------------------------------------------------- off-peak catch-up (HC)
def test_after_22h_on_the_red_day_the_quota_is_repaid_off_peak():
    calls = decide(minute=22 * 60, tariff="HCJR")
    assert labels(calls) == ["Rattrapage heures creuses"]
    [(speed, context)] = starts(calls)
    assert context == "rattrapage_creuses" and 47 <= speed <= 100


def test_off_peak_catch_up_adjusts_a_running_pump_without_stopping_it():
    calls = decide(minute=22 * 60, tariff="HCJR", pump_on=True)
    assert labels(calls) == ["Rattrapage heures creuses"]
    assert [c[0] for c in calls if c[0] in ("set", "off")] == ["set"]


def test_off_peak_catch_up_stops_once_the_quota_is_reached():
    calls = decide(minute=22 * 60, tariff="HCJR", done_ratio=1.0)
    assert labels(calls) == ["Nuit attente"]
    assert starts(calls) == []


def test_no_off_peak_catch_up_outside_its_window():
    assert labels(decide(minute=30, tariff="HCJR")) == ["Nuit attente"]            # after midnight
    assert labels(decide(minute=22 * 60, tariff="HCJB")) == ["Nuit attente"]       # not a red day
    assert labels(decide(minute=22 * 60, tariff="HCJW")) == ["Nuit attente"]
    assert labels(decide(minute=22 * 60 + 5, tariff="HPJR")) != ["Rattrapage heures creuses"]
    assert labels(decide(minute=22 * 60, tariff="HCJR", creuses=False)) == ["Nuit attente"]
    assert labels(decide(minute=22 * 60, tariff="HCJR", entity=False)) == ["Nuit attente"]


def test_off_peak_speed_repays_the_remaining_time_before_midnight():
    app, clock, directory, previous = rd.build(dict(BASE, minute=23 * 60))
    try:
        vmin = app.vitesse_min_filtration_utile
        vmax = max(vmin, app.vitesse_max_complement_soir)
        vref = max(vmin, app.vitesse_reference_filtration)
        now = dt.datetime(2026, 11, 10, 23, 0)
        for reste, expected_raw in ((0.1, 0.1 / 1.0 * vref), (0.5, 0.5 / 1.0 * vref), (3.0, 3.0 / 1.0 * vref)):
            got = app.vitesse_rattrapage_creuses(5.0 - reste, 5.0, now)
            assert got == int(max(vmin, min(vmax, round(expected_raw)))), reste
        assert app.vitesse_rattrapage_creuses(5.0, 5.0, now) is None
        assert app.vitesse_rattrapage_creuses(6.0, 5.0, now) is None
        # the later it is, the faster the same remainder must be repaid
        early = app.vitesse_rattrapage_creuses(3.0, 5.0, dt.datetime(2026, 11, 10, 22, 0))
        late = app.vitesse_rattrapage_creuses(3.0, 5.0, dt.datetime(2026, 11, 10, 23, 30))
        assert vmin <= early <= late <= vmax
        assert app.vitesse_rattrapage_creuses(3.0, 5.0, dt.datetime(2026, 11, 10, 23, 59, 59)) == vmax
    finally:
        clock.restore()
        directory.cleanup()


# ------------------------------------------------------------------- options
def _app(**args):
    case = dict(BASE)
    app, clock, directory, previous = rd.build(case)
    try:
        for key in ("tarif_jour_rouge_etat", "tarif_jour_rouge_creuses_etat",
                    "rattrapage_reseau_jour_rouge_interdit", "rattrapage_creuses_jour_rouge"):
            app.args.pop(key, None)       # the example files set them: test the real defaults
        app.args.update(args)
        app._load_red_day_filtration_args()
        return app
    finally:
        clock.restore()
        directory.cleanup()


def test_options_defaults_and_overrides():
    app = _app()
    assert app.rj_pointe_etats == {"HPJR"} and app.rj_creuses_etats == {"HCJR"}
    assert app.rattrapage_reseau_jour_rouge_interdit is True
    assert app.rattrapage_creuses_jour_rouge is True
    app = _app(tarif_jour_rouge_etat="hpjr, HPJW", tarif_jour_rouge_creuses_etat="hcjr,hcjw",
               rattrapage_reseau_jour_rouge_interdit="false", rattrapage_creuses_jour_rouge="False")
    assert app.rj_pointe_etats == {"HPJR", "HPJW"} and app.rj_creuses_etats == {"HCJR", "HCJW"}
    assert app.rattrapage_reseau_jour_rouge_interdit is False
    assert app.rattrapage_creuses_jour_rouge is False


def test_no_sensor_means_no_policy():
    app = _app(tarif_jour_rouge_entity=None)
    assert app.rj_entity is None
    assert app.pointe_jour_rouge_active() is False
    assert app.creuses_jour_rouge_actives(dt.datetime(2026, 11, 10, 23, 0)) is False


def test_white_day_peak_can_be_added_by_configuration():
    calls = decide(pump_on=True, manque_s=2000, tariff="HPJW")
    assert labels(calls) == ["Rattrapage de jour"]   # default: only HPJR is a red-day peak


# ------------------------------------------------------- reproducible campaign
def test_seeded_mini_campaign_has_no_property_violation():
    bad = []
    for index in range(0, 1200):
        case = rd.make_case("pytest-red-day", index)
        calls, objective, error = rd.run_case(case)
        violations = rd.check(case, calls, objective, error)
        if violations:
            bad.append((index, violations))
    assert not bad, bad[:5]


@pytest.mark.parametrize("minute", [5 * 60 + 59, 6 * 60, 21 * 60 + 59, 22 * 60, 23 * 60 + 59])
def test_boundaries_of_the_red_day_windows_follow_the_tariff_sensor(minute):
    peak = minute < 22 * 60 and minute >= 6 * 60
    tariff = "HPJR" if peak else "HCJR"
    calls = decide(minute=minute, tariff=tariff, pump_on=True, manque_s=2000)
    text = " ".join(labels(calls))
    if peak:
        assert "Rattrapage" not in text and "quota" not in text.lower()
    elif minute >= 22 * 60:
        assert "Rattrapage heures creuses" in text


# ------------------------------------------------- details: texts, delays, state
def detail(**overrides):
    case = dict(BASE, **overrides)
    calls, objective, error = rd.run_case(case, detail=True)
    assert error is None, error
    return calls


def test_off_peak_catch_up_start_uses_the_normal_two_second_delay_and_clears_the_solar_gap_timer():
    calls = detail(minute=22 * 60, tariff="HCJR", manque_s=900, stable_s=300)
    [start] = [c for c in calls if c[0] == "start"]
    assert start[2] == "rattrapage_creuses" and start[3] == 2
    assert ["state", True, True] in calls            # solar-gap timer cleared (stability timer already None)
    [message] = [c for c in calls if c[0] == "msg"]
    assert message[2].split(" | ")[-1] == "jour rouge; quota différé des heures pleines"
    assert ["debug", ""] in calls


def test_state_timers_are_reset_by_the_deferral_messages():
    calls = detail(stable_s=300, manque_s=None)
    assert calls[-1] == ["state", True, True]        # surplus-stability timer reset when deferring
    calls = detail(minute=19 * 60, pump_on=True, stable_s=300, manque_s=900)
    assert calls[-1][0] == "state"


def test_the_stop_reason_and_texts_name_the_red_day_peak():
    calls = detail(minute=19 * 60, pump_on=True)
    assert ["off", "jour rouge heures pleines"] in calls
    [message] = [c for c in calls if c[0] == "msg"]
    assert message[1] == "Jour rouge : pompe arrêtée"
    assert message[2].split(" | ")[-2] == "heures pleines jour rouge; reprise au soleil ou après 22 h"
    assert ["debug", ""] in calls
    calls = detail()
    [message] = [c for c in calls if c[0] == "msg"]
    assert message[2].split(" | ")[-2] == "heures pleines jour rouge; reprise au soleil ou après 22 h"


def test_the_deferral_message_is_only_shown_when_a_catch_up_was_really_due():
    # Quota reached, or only slightly short: ordinary status, nothing deferred.
    for kw in (dict(minute=12 * 60, done_ratio=1.0), dict(minute=12 * 60, done_ratio=0.9)):
        assert "Jour rouge : rattrapage différé" not in labels(decide(**kw)), kw
    # Late at noon: deferred, whatever the evening supplement says.
    assert labels(decide(minute=12 * 60, done_ratio=0.2)) == ["Jour rouge : rattrapage différé"]
    # Evening supplement due while the solar window is over: deferred too.
    assert labels(decide(minute=19 * 60, done_ratio=0.5)) == ["Jour rouge : rattrapage différé"]
    # A critical quota guarantee that the peak blocks is reported as deferred.
    assert labels(decide(minute=21 * 60 + 30, done_ratio=0.95)) == ["Jour rouge : rattrapage différé"]


def test_twin_sweep_the_red_peak_never_pays_what_a_blue_day_would_pay():
    """Same situation, blue vs red peak: no grid command in red, and the blue
    catch-up label is replaced by a deferral label."""
    for minute in (8 * 60 + 30, 12 * 60, 15 * 60, 18 * 60 + 30, 19 * 60, 20 * 60 + 30, 21 * 60 + 59):
        for tenth in range(0, 22, 3):
            for pump in (False, True):
                kw = dict(minute=minute, done_ratio=tenth / 20, pump_on=pump, manque_s=2000 if pump else None)
                blue, red = decide(tariff="HPJB", **kw), decide(tariff="HPJR", **kw)
                assert not [c for c in red if c[0] in ("start", "set")], (kw, red)
                paid = any(("attrapage" in x or "Complément" in x or "quota" in x) for x in labels(blue))
                if paid:
                    assert labels(red) in (["Jour rouge : rattrapage différé"], ["Jour rouge : pompe arrêtée"],
                                           ["Conso maison forte"]), (kw, labels(blue), labels(red))


# ------------------------------------------------------- boundaries and defaults
def test_off_peak_window_opens_exactly_at_22h():
    for minute, expected in ((21 * 60 + 30, False), (21 * 60 + 59, False), (22 * 60, True), (23 * 60 + 59, True)):
        got = "Rattrapage heures creuses" in labels(decide(minute=minute, tariff="HCJR"))
        assert got is expected, minute


def test_policy_helpers_work_without_an_explicit_clock_argument():
    app, clock, directory, previous = rd.build(dict(BASE, minute=23 * 60 + 30, tariff="HCJR"))
    try:
        assert app.creuses_jour_rouge_actives() is True
        clock.now = clock.now.replace(hour=21)
        assert app.creuses_jour_rouge_actives() is False
        clock.now = clock.now.replace(hour=23, minute=30, second=0)
        vmin, vmax = app.vitesse_min_filtration_utile, max(app.vitesse_min_filtration_utile, app.vitesse_max_complement_soir)
        vref = max(vmin, app.vitesse_reference_filtration)
        reste = 0.5 * ((vmin + vmax) / 2) / vref        # interior speed, 30 minutes left
        assert app.vitesse_rattrapage_creuses(5.0 - reste, 5.0) == round((vmin + vmax) / 2)
    finally:
        clock.restore()
        directory.cleanup()


@pytest.mark.parametrize("raw_target,expected_offset", [(0.51, 1), (0.49, 0)])
def test_off_peak_speed_is_exact_to_the_second(raw_target, expected_offset):
    """Raw speed just above / below a rounding boundary at 23:30:00: any shift of
    the midnight reference or of the seconds-per-hour constant changes the result."""
    app, clock, directory, previous = rd.build(dict(BASE, minute=23 * 60 + 30, tariff="HCJR"))
    try:
        vmin, vmax = app.vitesse_min_filtration_utile, max(app.vitesse_min_filtration_utile, app.vitesse_max_complement_soir)
        vref = max(vmin, app.vitesse_reference_filtration)
        base = (vmin + vmax) // 2
        raw = base + raw_target                           # e.g. 60.51 -> 61 ; 60.49 -> 60
        reste = raw * 0.5 / vref
        got = app.vitesse_rattrapage_creuses(5.0 - reste, 5.0, dt.datetime(2026, 11, 10, 23, 30, 0))
        assert got == base + expected_offset
    finally:
        clock.restore()
        directory.cleanup()


def test_catch_up_is_only_due_when_the_quota_is_really_short():
    app, clock, directory, previous = rd.build(dict(BASE))
    try:
        now = dt.datetime(2026, 11, 10, 22, 30)
        assert app.vitesse_rattrapage_creuses(4.9999, 5.0, now) is not None
        assert app.vitesse_rattrapage_creuses(5.0, 5.0, now) is None
        assert app.vitesse_rattrapage_creuses(5.5, 5.0, now) is None
    finally:
        clock.restore()
        directory.cleanup()


def test_helpers_keep_working_on_a_bare_object_with_only_the_tariff_attributes():
    from pool_strategy import StrategyMixin

    class Bare(StrategyMixin):
        rj_entity = "sensor.t"
        rj_pointe_etats = frozenset({"HPJR"})
        rj_creuses_etats = frozenset({"HCJR"})

        def get_state(self, entity, **kwargs):
            return self.value

    bare = Bare()
    bare.value = "hpjr"
    assert bare.pointe_jour_rouge_active() is True             # options default to enabled
    bare.value = "hcjr"
    assert bare.creuses_jour_rouge_actives(dt.datetime(2026, 11, 10, 22, 0)) is True
    assert bare.creuses_jour_rouge_actives(dt.datetime(2026, 11, 10, 21, 59)) is False


# complement-only situations (catch-up speed never due, supplement due)
NO_SPEED_CATCH_UP = {"seuil_ratio_rattrapage_1": 5.0, "garantir_quota_journalier": "false"}


@pytest.mark.parametrize("minute,done,deferred", [
    (19 * 60, 0.5, True),        # evening supplement due: deferred
    (21 * 60 + 30, 0.5, True),
    (18 * 60, 0.3, True),        # first minute after the solar window
    (19 * 60, 0.95, False),      # supplement not due (quota nearly reached)
    (17 * 60 + 59, 0.3, False),  # still in the solar window: no supplement yet
    (12 * 60, 0.0, False),
    (8 * 60, 0.0, False),        # before the windows: nothing to defer
])
def test_deferral_label_for_the_evening_supplement(minute, done, deferred):
    calls = decide(minute=minute, done_ratio=done, args=NO_SPEED_CATCH_UP)
    assert ("Jour rouge : rattrapage différé" in labels(calls)) is deferred
    assert not [c for c in calls if c[0] in ("start", "set")]
    blue = decide(minute=minute, done_ratio=done, args=NO_SPEED_CATCH_UP, tariff="HPJB")
    assert bool(starts(blue)) is deferred          # exactly when a blue day would have started it


@pytest.mark.parametrize("raw_target,expected_offset", [(0.51, 1), (0.49, 0)])
def test_off_peak_speed_counts_the_seconds_of_the_current_minute(raw_target, expected_offset):
    app, clock, directory, previous = rd.build(dict(BASE, minute=23 * 60 + 30, tariff="HCJR"))
    try:
        vmin, vmax = app.vitesse_min_filtration_utile, max(app.vitesse_min_filtration_utile, app.vitesse_max_complement_soir)
        vref = max(vmin, app.vitesse_reference_filtration)
        base = (vmin + vmax) // 2
        restant_h = (30 * 60 - 30) / 3600.0               # 23:30:30 -> 29 min 30 s left
        reste = (base + raw_target) * restant_h / vref
        got = app.vitesse_rattrapage_creuses(5.0 - reste, 5.0, dt.datetime(2026, 11, 10, 23, 30, 30))
        assert got == base + expected_offset
    finally:
        clock.restore()
        directory.cleanup()
