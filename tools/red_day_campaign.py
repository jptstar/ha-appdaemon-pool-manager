"""Decision-level campaign for the red-day filtration policy (offline).

Runs the real FiltrationPiscine controller (virtual clock, simulated Home
Assistant) through ONE intelligent-mode decision per scenario, for hundreds of
thousands of random but reproducible scenarios (a pure function of seed and
index). Two kinds of oracles:

  * properties on the version under test (``record``):
      P1  during the red-day peak tariff, nothing is paid at the grid price to
          catch up (no rattrapage / complement / quota-guarantee label, no
          start context of those kinds, no "keep running at minimum speed");
      P2  between 22:00 and midnight on a red day's off-peak tariff, an unmet
          quota is repaid at a bounded speed (or by the quota guarantee);
      P3  speeds are always within [0, 100] and no scenario raises;
  * differential against the previous release (``diff``): every scenario that
    is neither in the red-day peak nor in the red-day off-peak window must
    produce exactly the same commands and messages as the old code.

Usage (from the repository root, for the new tree):
    python tools/red_day_campaign.py record --out new.jsonl --n 200000
and, from an extracted copy of the previous release (git archive):
    python tools/red_day_campaign.py record --out old.jsonl --n 200000
    python tools/red_day_campaign.py diff old.jsonl new.jsonl
Not a proof of correctness: a seeded, boundary-biased sample.
"""
import argparse
import datetime as dt
import json
import multiprocessing as mp
import random
import sys
import tempfile
import types
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import simulate_pool as sp  # noqa: E402  (puts ROOT/apps/pool_manager first on sys.path)
from pool_common import calcule_objectif_filtration  # noqa: E402

TARIFF_ENTITY = 'sensor.teleinfo_ptec'
HOUR_BOUNDARIES = [0, 5, 6, 7, 8, 9, 12, 16, 17, 18, 21, 22, 23]
TARIFFS = ['HPJR', 'HCJR', 'HPJB', 'HCJB', 'HPJW', 'HCJW', 'unknown', 'unavailable', None]
MODES = ['Intelligent'] * 17 + ['Température', 'Hors Gel', 'Marche Forcée']
GRID_LABELS = ('Rattrapage', 'Complément soir', 'Garantie quota', 'quota critique', 'Maintien + rattrapage')
GRID_CONTEXTS = ('rattrapage', 'complement_soir', 'garantie_quota_critique', 'pac_quota_critique')


def make_case(seed, index):
    rng = random.Random(f'{seed}:{index}')
    if rng.random() < .55:
        minute = rng.choice(HOUR_BOUNDARIES) * 60 + rng.randint(-3, 3)
    else:
        minute = rng.randrange(0, 24 * 60)
    minute %= 24 * 60
    hour = minute // 60
    peak_hours = 6 <= hour < 22
    if rng.random() < .75:   # tariff consistent with the clock
        colour = rng.choice('RBW')
        tariff = ('HP' if peak_hours else 'HC') + 'J' + colour
    else:
        tariff = rng.choice(TARIFFS)
    objective_hint = rng.uniform(0, 1.15)
    return {
        'i': index,
        'day': rng.randint(1, 28),
        'minute': minute,
        'second': rng.choice([0, 0, 17, 45]),
        'tariff': tariff,
        'entity': rng.random() < .93,
        'interdit': rng.random() < .85,
        'creuses': rng.random() < .85,
        'mode': rng.choice(MODES),
        'water': rng.choice([4., 8., 12., 15., 18., 22., 26., 29.]) if rng.random() < .6 else round(rng.uniform(2., 32.), 1),
        'done_ratio': rng.choice([0., 0.05, .4, .5, .8, .95, 1., 1.1]) if rng.random() < .6 else objective_hint,
        'pump_on': rng.random() < .45,
        'speed': rng.choice([30, 35, 47, 60, 70, 85, 100]),
        'since_on_s': rng.choice([5, 60, 400, 1200, 5000]),
        'since_off_s': rng.choice([5, 60, 400, 1200, 5000]),
        'pv': rng.choice([0., 100., 500., 1500., 3000., 5000.]) if rng.random() < .7 else round(rng.uniform(0., 5500.), 0),
        'load': rng.choice([0., 300., 800., 2000., 4000., 8000.]) if rng.random() < .7 else round(rng.uniform(0., 9000.), 0),
        'pac_need': rng.random() < .08,
        'forced_stop': rng.random() < .03,
        'measure': rng.random() < .03,
        'stabilisation': rng.random() < .03,
        'brassage': rng.random() < .03,
        'stable_s': rng.choice([None, 10, 400, 2000]),
        'manque_s': rng.choice([None, 10, 400, 2000]),
    }


def build(case):
    previous = sys.modules.get('hassapi')
    sys.modules['hassapi'] = types.SimpleNamespace(Hass=sp.FakeHass)
    from filtration_piscine import FiltrationPiscine
    now = dt.datetime(2026, 11, case['day'], case['minute'] // 60, case['minute'] % 60, case['second'])
    clock = sp.Clock(now)
    backend = sp.Backend(clock)
    clock.install()
    directory = tempfile.TemporaryDirectory(prefix='red-day-')
    args = yaml.safe_load((ROOT / 'examples/filtration_piscine.yaml').read_text())['pool_manager']
    args.update(chauffage_predictif=False, restitution_inst_mode='export_positive',
                chauffage_predictif_learning_file=str(Path(directory.name) / 'learning.json'),
                entity_volet_piscine='cover.pool', pool_notify_service='notify.simulated')
    if case['entity']:
        args['tarif_jour_rouge_entity'] = TARIFF_ENTITY
    else:
        args.pop('tarif_jour_rouge_entity', None)
    args.update(case.get('args', {}))   # optional per-case configuration overrides (unit tests)
    args['rattrapage_reseau_jour_rouge_interdit'] = 'true' if case['interdit'] else 'false'
    args['rattrapage_creuses_jour_rouge'] = 'true' if case['creuses'] else 'false'
    for value in args.values():
        if isinstance(value, str) and value.startswith(('sensor.', 'input_number.', 'input_text.', 'input_boolean.', 'input_select.', 'input_datetime.', 'timer.', 'switch.', 'binary_sensor.')):
            backend.set(value, '0')
    initial = {
        args['temperature_eau']: str(case['water']), args['mem_temp']: str(case['water']),
        args['mode_de_fonctionnement']: case['mode'], args['entity_mode_auto']: 'on',
        args['entity_chauffage']: 'Désactivé', args['arret_force']: 'on' if case['forced_stop'] else 'off',
        args['coef']: '100', args['mode_calcul']: 'on', args['tempo_eau']: '300',
        args['duree_filtration_ete']: '10', args['h_pivot']: '14:00:00',
        args['duree_bras_hors_gel']: '5', args['intervalle_bras_hors_gel']: '60',
        args['entity_chauffage_timer']: 'idle', 'cover.pool': 'closed',
    }
    for entity, value in initial.items():
        backend.set(entity, value)
    if case['tariff'] is not None:
        backend.set(TARIFF_ENTITY, case['tariff'])
    pump_w = 330. if case['pump_on'] else 2.
    net = case['load'] + pump_w - case['pv']
    for entity, value in {args['entity_pv_power']: case['pv'], args['entity_pompe_conso']: pump_w,
                          args['restitution_inst']: max(0., -net), args['entity_grid_import_power']: max(0., net)}.items():
        backend.set(entity, round(value, 2))
    backend.set(args['cde_pompe'], 'on' if case['pump_on'] else 'off',
                {'percentage': case['speed'] if case['pump_on'] else 0})
    backend.set(args['entity_pac_climate'], 'off', {'temperature': 31., 'current_temperature': case['water'], 'preset_mode': 'Smart'})
    app = FiltrationPiscine()
    app.args, app.backend, app.name = args, backend, 'campaign'
    app.initialize()
    return app, clock, directory, previous


def run_case(case, detail=False):
    """Return (calls, objective, error) for one decision.

    With ``detail`` the calls also carry start delays, message details, debug
    texts and the state flags reset by the decision (used by the unit tests).
    """
    app, clock, directory, previous = build(case)
    calls = []
    try:
        app.maj_cumul_filtration = lambda: None
        objective = calcule_objectif_filtration(case['water'], 1.0, True)
        app.temps_filtration_equivalent_jour = round(objective * case['done_ratio'], 3)
        app.last_pompe_on = clock.now - dt.timedelta(seconds=case['since_on_s'])
        app.last_pompe_off = clock.now - dt.timedelta(seconds=case['since_off_s'])
        app.debut_stabilite_surplus = (clock.now - dt.timedelta(seconds=case['stable_s'])) if case['stable_s'] is not None else None
        app.debut_manque_soleil = (clock.now - dt.timedelta(seconds=case['manque_s'])) if case['manque_s'] is not None else None
        app.stabilisation_active = case['stabilisation']
        app.brassage_en_cours = case['brassage']
        app.chauffage_predictif_measurement_active = case['measure']
        if case['pac_need']:
            app.pac_besoin_chauffe = lambda: True
        app.start_pump_with_delayed_speed = lambda percentage, delay_s=2, context='': calls.append(
            ['start', int(percentage), context] + ([delay_s] if detail else []))
        app.set_pump_percentage = lambda percentage, force=False: (calls.append(['set', int(percentage)]), int(percentage))[1]
        app.turn_off_pompe_mem = lambda force=False, reason=None: (calls.append(['off', reason or '']), True)[1]
        app.turn_off_pompe_direct = lambda *a, **k: calls.append(['off_direct'])
        app.start_night_brassage = lambda *a, **k: (calls.append(['brassage']), True)[1]
        app._ensure_pac_flow = lambda *a, **k: calls.append(['pac_flow'])
        app.set_messages = lambda short, text='': calls.append(
            ['msg', str(short).split('|', 1)[0].strip()] + ([str(text)] if detail else []))
        if detail:
            app.set_debug_w = lambda text='': calls.append(['debug', text])
        error = None
        try:
            app._traitement_filtration({})
        except Exception as exc:  # recorded, never raised: it is a finding
            error = repr(exc)[:160]
        if detail:
            calls.append(['state', app.debut_stabilite_surplus is None, app.debut_manque_soleil is None])
        return calls, round(objective, 3), error
    finally:
        clock.restore()
        directory.cleanup()
        if previous is None:
            sys.modules.pop('hassapi', None)
        else:
            sys.modules['hassapi'] = previous


def window(case):
    """Which red-day window the scenario is in: 'pointe', 'creuses' or None."""
    if not case['entity'] or case['tariff'] is None:
        return None
    tariff = case['tariff'].upper()
    if tariff == 'HPJR' and case['interdit']:
        return 'pointe'
    if tariff == 'HCJR' and case['creuses'] and case['minute'] >= 22 * 60:
        return 'creuses'
    return None


def plain_intelligent(case):
    return (case['mode'] == 'Intelligent' and not case['forced_stop'] and not case['measure']
            and not case['stabilisation'] and not case['brassage'])


def check(case, calls, objective, error):
    """Properties on the version under test. Returns a list of violation names."""
    bad = []
    if error:
        bad.append('exception')
    for call in calls:
        if call[0] in ('start', 'set') and not 0 <= call[1] <= 100:
            bad.append('speed_out_of_range')
    labels = [c[1] for c in calls if c[0] == 'msg']
    contexts = [c[2] for c in calls if c[0] == 'start']
    area = window(case)
    if area == 'pointe' and plain_intelligent(case):
        if any(any(g in label for g in GRID_LABELS) for label in labels):
            bad.append('P1_grid_label_in_peak')
        if any(ctx in GRID_CONTEXTS for ctx in contexts):
            bad.append('P1_grid_context_in_peak')
        if not case['pac_need'] and 'Maintien vitesse mini' in labels:
            bad.append('P1_minimum_speed_kept_in_peak')
    if area == 'creuses' and plain_intelligent(case) and not case['pac_need']:
        reste = objective - round(objective * case['done_ratio'], 3)
        if objective > 0 and reste > 0:
            repaid = 'Rattrapage heures creuses' in labels or any('Garantie quota' in x for x in labels)
            if not repaid:
                bad.append('P2_offpeak_catchup_missing')
            for call in calls:
                if call[0] == 'off':
                    bad.append('P2_pump_stopped_while_repaying')
    if area is None or area == 'pointe':
        if 'Rattrapage heures creuses' in labels:
            bad.append('P2_offpeak_label_outside_window')
    return sorted(set(bad))


def job(args):
    seed, start, stop = args
    rows = []
    for i in range(start, stop):
        case = make_case(seed, i)
        try:
            calls, objective, error = run_case(case)
        except Exception as exc:
            calls, objective, error = [], 0., 'harness:' + repr(exc)[:160]
        row = {'i': i, 'win': window(case), 'calls': calls, 'viol': check(case, calls, objective, error), 'err': error}
        if row['viol'] or error:
            row['case'] = case   # kept only for failures, to keep million-scenario files small
        rows.append(row)
    return rows


def cmd_record(a):
    chunk = 200
    jobs = [(a.seed, s, min(s + chunk, a.n)) for s in range(0, a.n, chunk)]
    total_bad = 0
    with mp.get_context('spawn').Pool(a.workers) as pool, open(a.out, 'w') as out:
        for rows in pool.imap(job, jobs):
            for row in rows:
                total_bad += bool(row['viol'])
                out.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(f'{a.n} scenarios, {total_bad} with violations -> {a.out}')
    return 1 if total_bad else 0


def cmd_diff(a):
    old = [json.loads(line) for line in open(a.old)]
    new = [json.loads(line) for line in open(a.new)]
    assert len(old) == len(new), 'different number of scenarios'
    compared = changed = in_window = 0
    first = []
    for o, n in zip(old, new):
        assert o['i'] == n['i'] and o['win'] == n['win']
        if n['win'] is not None:
            in_window += 1
            continue
        compared += 1
        if o['calls'] != n['calls']:
            changed += 1
            if len(first) < 5:
                first.append((n['i'], make_case(a.seed, n['i']), o['calls'], n['calls']))
    print(f'{compared} outside the red-day windows compared, {changed} differ; {in_window} inside a window skipped')
    for item in first:
        print('  DIFF', json.dumps(item, ensure_ascii=False)[:600])
    return 1 if changed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    rec = sub.add_parser('record')
    rec.add_argument('--out', required=True)
    rec.add_argument('--n', type=int, default=20000)
    rec.add_argument('--seed', default='red-day-1')
    rec.add_argument('--workers', type=int, default=max(1, mp.cpu_count() - 1))
    rec.set_defaults(fn=cmd_record)
    dif = sub.add_parser('diff')
    dif.add_argument('old')
    dif.add_argument('new')
    dif.add_argument('--seed', default='red-day-1')
    dif.set_defaults(fn=cmd_diff)
    a = parser.parse_args()
    return a.fn(a)


if __name__ == '__main__':
    raise SystemExit(main())
