# Changelog

## 0.10.24 - Red-day policy without dead code

- No behavior change. The off-peak catch-up speed (`vitesse_rattrapage_creuses`) no longer contains unreachable guards and computes the time left before midnight in seconds. Mutation testing of every line added since 0.10.22 now kills 133 of 133 mutants (0.10.23 left 3 equivalent ones). 407 tests. Details: docs/v0.10.24-RELEASE.md.

## 0.10.23 - Red-day peak: no more grid-paid catch-up

- Fix (incident of 2026-11-30, a red Tempo day): in Intelligent mode the pump ran from 08:14 to 11:44 on "Rattrapage de jour (quota en retard; réseau autorisé)" and paid the HPJR price (about 0.73 EUR/kWh) because the daily quota was late. While `tarif_jour_rouge_entity` reports `tarif_jour_rouge_etat` (`HPJR` by default), Intelligent mode no longer starts or keeps a catch-up on the grid: no daytime catch-up, no evening supplement, no quota guarantee, and a pump that would only keep running at minimum speed is stopped. Solar surplus starts and PID tracking, PAC circulation, Hors Gel and the forced stop are unchanged. The status reads "Jour rouge : rattrapage différé" or "Jour rouge : pompe arrêtée".
- New: from 22:00 to midnight on the red day's off-peak tariff (`tarif_jour_rouge_creuses_etat`, `HCJR` by default) the unmet quota is repaid at the speed that finishes before midnight (bounded by the existing evening-supplement speed limit). Status: "Rattrapage heures creuses". After midnight the daily counter restarts, so nothing more is repaid.
- Options (all optional; without `tarif_jour_rouge_entity` nothing changes): `rattrapage_reseau_jour_rouge_interdit` (default `true`), `rattrapage_creuses_jour_rouge` (default `true`), `tarif_jour_rouge_creuses_etat`. `tarif_jour_rouge_etat` now accepts several comma-separated states. An unreadable tariff sensor never blocks anything.
- Validation tooling: `tests/test_red_day_policy.py` (26 tests), `tools/red_day_campaign.py` (decision-level property and differential campaign against the previous release) and `tools/mutate_red_day.py` (mutation testing of the added lines). Results: docs/v0.10.23-RELEASE.md.

## 0.10.22 - Calibration guards: testable options and mutation-tested

- No behavior change. The guard options (`chauffage_predictif_mesure_duree_max_s`, `chauffage_predictif_mesure_retry_apres_plafond_s`, `tarif_jour_rouge_entity`, `tarif_jour_rouge_etat`) are read by a dedicated method, `_load_measurement_guard_args`, so that defaults and minimum values are covered by tests.
- 15 more tests in `tests/test_measurement_guards.py` (25 in total). Mutation testing of every line added in 0.10.21 left no killable mutant alive; the remaining ones are docstrings, log texts, and equivalent `pass`/falsy-value variants.

## 0.10.20 - Heat pump running while shown off, and wintering mode

- Fix: when the heat pump drew power while Home Assistant showed it `off` (its own winter antifreeze protection started after the ambient probe drifted to -9 C while the real air was about 4 C, 2 November 2026), Pool Manager never sent a stop: `_pac_off` returned early on state `off`, and kept renewing the post-circulation window instead. It now detects the situation after `pac_ghost_confirm_s` (180 s) and recovers progressively: a plain `off`, then, if ignored, a short `heat` pulse (circulation confirmed) followed by `off`, at most `pac_ghost_max_cycles_6h` (4) pulses per 6 hours, then a journal message asking for manual intervention. Disable with `pac_ghost_recovery: false`.
- New heating selector option `Hivernage • PAC hors tension`: Pool Manager never commands or supervises the heat pump, raises no PAC fault or flow alarm, ignores the PAC power sensor, and does not let the seasonal cutoff overwrite the choice. Add the option to your `input_select` before using it.
- Validation tooling: `tools/check_pac_ghost.py` (recovery, wintering, no false positive), an optional `ghost` fault in the simulator (existing results unchanged), and 13 tests.

## 0.10.19 - Safety-loop isolation and code hygiene (unreleased, depends on 0.10.18)

- Isolate the safety loop stages (PAC flow protection, PAC auto policy, filtration pass). Each stage has its own fault key, logs a full traceback on its first failure and is recovered on success, so a recurring failure is no longer silenced after the first one and a recovery is reported. A PAC-side error no longer skips the safety tick's own filtration pass; filtration is also driven by an independent periodic timer, so this mainly improves visibility and recovery rather than preventing a pump freeze.
- Split the 1000-line `_traitement_filtration` into one method per mode, with no intended behavior change; the daytime catch-up rule of 0.10.18 is carried over to the running-pump deficit path.
- Freeze protection now has priority over the forced stop. In Hors Gel mode the forced-stop switch no longer stops the antifreeze circulation (single definition in `arret_force_actif`), and the continuous freeze protection (`hors_gel_adaptatif`) runs under the Arrêt Forcé selector and switch too. Filtration stays stopped by the forced stop; only the antifreeze circulation is allowed. Set `hors_gel_adaptatif: true` for the continuous protection to be active (it is off by default).
- Replace wildcard imports with explicit ones, remove two unused computations, add a `ruff` gate (E9/F/B) to the validate and release workflows and pin `hacs/action` to a reviewed commit.
- Validation tooling: campaign heartbeat/pid and `tools/campaign_status.py` liveness check, risk-first scheduling and `--fail-fast` for the matrix runner, and a seeded boundary-biased fuzz campaign (`tools/run_fuzz_campaign.py`) with determinism and fault-isolation oracles.
- Preserve all entity IDs and the six YAML examples. Validation and limitations: docs/v0.10.19-RELEASE.md.

## 0.10.18 - Thermal stability and October 10 seasonal cutoff

- Integrate the published v0.10.17 hybrid policy without duplicating its persistent closure gate. Change the default cutoff to October 10; explicit installation dates remain authoritative.
- Stop automatic heating on October 10 for selector-based non-hybrid installations, with manual spring reopening and bounded new Turbo exceptions. A hybrid permanent lock cannot be bypassed by Turbo.
- Block physical and delayed PAC starts during certified temperature measurements; recover the deadline-1316 regression without cancelling the protected stop.
- Reuse recent dated samples after known short filtration pauses, retaining temperature age and requiring full calibration after a long or unknown stop.
- Calculate preservation recharge targets with the expected night loss and hold an authorized recharge through small estimate fluctuations, while respecting manual/night permissions.

- Do not restore an unaged memory-helper temperature when a certified sample expires; continue the operational thermal estimate instead of falsely declaring the pool ready.
- Keep certification freshness checks and real-measurement learning separate from the operational estimate; preserve actual PAC session timing and net heating gains.
- Add expiry regression tests and a reproducible replay guard for the six comfort regressions found in the completed v0.10.16 campaign.
- Preserve all entity IDs and circulation protections. Six complete YAML examples remain available. Validation and limitations: docs/v0.10.18-RELEASE.md.

## 0.10.17 - Hybrid Smart end-of-season heating

- Optional reversible weather pause, persistent closure, cold-weather recommendation and 24-hour MPC override. See the published docs/v0.10.17-RELEASE.md.

## 0.10.16 - Committed comfort recovery and safe PAC circulation

- Preserve an agreed bathing date across marginal weather revisions; report threatened/late or explicitly weather-cancelled targets instead of silently postponing them.
- Continue bounded Smart daylight recovery for a threatened committed deadline today/tomorrow, respecting suspension and night permissions.
- Project passive cooling during idle low-speed circulation instead of freezing an estimated ready temperature.
- Keep PAC hydraulic minimum when filtration quota is complete, during deferred stops and outside Temperature-mode filtration windows.
- Treat moving/unknown covers conservatively and missing forecast days as elapsed thermal days; reject non-finite numeric inputs.
- Add offline reproducible simulation, verified pair/triple coverage and durable progress checkpoints; preserve entity IDs and attribute budgets.
- Validation results for this release are recorded in docs/v0.10.16-RELEASE.md.

## 0.10.15 - Distinguish PAC anti-cycle wait from hydraulic flow wait

- Report a dedicated `waiting_pac_stop` certification phase while the compressor is still physically active and its protected stop is deferred by the minimum-on anti-cycle timer.
- Show `attente arrêt PAC` in the Home Assistant filtration detail instead of the misleading `mise en circulation` / flow-wait state when pump circulation is already confirmed.
- Preserve the original certified-measurement request timestamp while waiting for the PAC to stop instead of resetting it at every control tick.
- Keep the full circulation and probe-stability clocks starting only after PAC power has actually fallen below the active threshold.
- Validation: 196 tests passed.

## 0.10.14 - Turbo uninterrupted and anti-cycle journal deduplicated

- Never arm or continue a certified-temperature calibration during an explicit Turbo heating request.
- Expire bounded manual heating choices even while Turbo is active, so the Home Assistant selector returns to Smart at its deadline.
- Log a protected anti-cycle stop once per physical compressor cycle instead of at every control tick.
- Validation: 194 tests passed.

## 0.10.13 - Journal MPC lisible et carte PAC cohérente

- Do not add a journal event when only the MPC trajectory target changes by a small amount; action, preset, night policy, bathing target and recovery date remain journalled.
- Keep the Mushroom heating card aligned with the PAC's physical heating/cooling state and use its supported `icon_color` field.
- Validation: 191 tests passed.

## 0.10.12 - Keep committed bathing recovery and night permission effective

- Continue a missed same-day bathing target as a bounded daylight recovery instead of immediately moving the dashboard to a later date.
- Make `Autoriser cette nuit` an effective instruction through midnight: heat continues until dawn or until the target is reached, even when the MPC horizon rolls to a new day.
- Keep minimum pump circulation whenever the compressor is physically active, including short plan or mode transitions.
- Enforce the dedicated calibration mixing minimum even when the general Home Assistant circulation helper is zero.
- Record each pool operating-mode transition in the Home Assistant journal: Intelligent, Hors gel, Marche forcée, Arrêt forcé or Température.
- Preserve all existing Home Assistant entity IDs and safety gates.
- Validation: 189 tests passed.

## 0.10.11 - Certify pool temperature only with the compressor stopped

- Reject calibration samples while measured PAC power still indicates an active compressor.
- Request a protected PAC stop without bypassing minimum compressor runtime.
- Restart the complete hydraulic mixing and probe-stability clocks only after PAC power has physically fallen below the active threshold.
- Prevent a warmed hydraulic loop from overstating the basin temperature and destabilizing MPC decisions or thermal learning.
- Preserve all Home Assistant entity IDs, heating modes and v0.10.10 manual-decision behavior.
- Validation: 183 tests passed.

## 0.10.10 - Clear MPC Turbo and exception language

- Rename the persistent decision helper to `Dérogation exceptionnelle de chauffe` and its neutral option to `Suivre le plan Smart`.
- Preserve `Plan intelligent` as a compatible input value during migration.
- Make the heating card distinguish a manual Turbo from a Turbo selected by the Smart/MPC plan.
- Keep day-only, night authorization and suspension as bounded exceptions; they are not PAC operating modes.
- Validation: 182 tests passed.

## 0.10.9 - Persistent manual heating policy

- Add the optional `input_select.piscine_decision_manuelle` integration so a decision can be changed at any time, including after a notification expires.
- Apply `Journée seulement`, `Autoriser cette nuit` and `Suspendre aujourd'hui` immediately; `Plan intelligent` clears the temporary policy and returns control to MPC.
- Keep the choices bounded: day-only and suspension end at midnight; night authorization ends at the next dawn.
- Preserve mobile notification actions, entity IDs and all PAC safety gates.
- Validation: 182 tests passed.

## 0.10.8 - Bound night authorization to dawn

- Expire night authorization at the next sunrise, including the configured morning margin, instead of an arbitrary 18 hours after confirmation.
- Fall back to the configured solar-day start (08:00 if unavailable).
- Do not restore expired authorizations after an AppDaemon restart.
- Preserve v0.10.7 entity IDs, scripts, daylight preheat and PAC safety priority.
- Validation: 181 tests passed.

## 0.10.7 - Preserve daytime preheat when night heat is declined

- Fix the v0.10.5 confirmation regression that replaced the complete MPC plan and cancelled useful daytime preheating when exceptional night heat was declined.
- Keep the PAC heat request and its minimum-flow priority active during the remaining daylight window, independently of solar surplus.
- Add an explicit `Autoriser cette nuit` action whose authorization crosses midnight.
- Rename the existing economy presentation to `Journée seulement` while preserving the `eco` action attribute and `piscine_decision_economie` script compatibility.
- Keep `Turbo 1 h maintenant` and `Suspendre aujourd'hui` as separate, explicit choices.
- Publish clearer confirmation text and a compact Mushroom chip-card example.
- Add regression coverage for pending, declined and accepted night-heating decisions.
- See `docs/v0.10.7-RELEASE.md` for behavior and migration.

## 0.10.6 - Weekday/weekend ready-by policy

- Add optional `chauffage_predictif_heure_baignade_semaine` and `chauffage_predictif_heure_baignade_weekend` deadlines.
- Preserve `chauffage_predictif_heure_baignade` as the compatible fallback when either new setting is absent.
- Apply the correct deadline independently to every day in the receding MPC horizon.
- Expose today's effective `swim_hour`, both weekly policy hours and each MPC row's `ready_by_hour`.
- Compact duplicated forecast/MPC diagnostics and enforce a configurable 14,000-byte attribute budget so Home Assistant records the predictive sensor reliably.
- Keep presence/geolocation outside this release; it can later supply a dynamic exception without changing the deterministic weekly fallback.
- See `docs/v0.10.6-RELEASE.md` for configuration and migration.

## 0.10.5 - Ready-by heating, forecast filtration and user decisions

- Bound today's MPC swimming window by a configurable local deadline and expose discarded unreachable targets.
- Apply a configurable conservative heating-rate margin, without changing learned samples.
- Reserve filtration against today's fresh, applied heating trajectory.
- Ask for exceptional heating decisions through Companion actions or a persistent notification/dashboard; default to a recomputed daytime Smart plan.
- Expire and deduplicate responses; preserve existing Turbo timer, safety and entity contracts.
- Space learning interruptions by 24 elapsed hours and avoid nighttime interruption.
- See `docs/v0.10.5-RELEASE.md` for configuration, defaults and model limitations.

## 0.10.4 - Observable thermal learning and physical PAC shutdown

- Keep filtration circulating after a PAC stop until compressor power has stayed below its active threshold, including when Home Assistant already reports the climate entity as `off`.
- Require a successful morning certified water measurement before predictive heating starts; failed calibration now delays heating until the bounded retry instead of contaminating overnight-loss learning.
- Learn real PAC gain from a fresh pre-heating certification and a pump-only mixed-water certification after at least one complete heating interval, limited to one learning interruption per day.
- Journal accepted and rejected PAC-gain/night-loss samples and expose their counters plus the latest learning event on the existing predictive status entity.
- Expose the configured pool probe and optional PAC inlet, outlet and ambient temperatures, including the live PAC water delta, without creating or renaming Home Assistant entities.
- Preserve the existing physical power debug, solar pump arbitration, entity IDs and selector values.

## 0.10.3 - PAC anti-short-cycle protection

- Prevent predictive MPC oscillations from short-cycling the PAC compressor.
- Start the configurable `pac_min_on_s` hold when physical PAC power confirms that the compressor is running, rather than when `Heat` is merely requested.
- Enforce `pac_min_off_s` before managed restarts while keeping forced stops, flow failures, Hors Gel and explicit heating disable immediately effective.
- Keep the pump circulation demand active while a predictive stop is deferred.
- Clamp small negative PAC/PV meter noise to `0 W` in the physical-power debug.

## 0.10.2 - Physical power-flow debug

- Add optional `entity_grid_import_power` support for installations exposing positive grid import and positive restitution as separate Home Assistant entities.
- Calculate signed net-grid power as import minus restitution while preserving the v0.10.1 single-sensor fallback.
- Replace the ambiguous debug surplus with five physical readings: pump, PAC, grid import, reinjection and solar production.
- Keep real/estimated qualification for pump power and expose unavailable PAC, grid, reinjection or solar readings explicitly.
- Stop subtracting PAC power twice from grid export: the point-of-connection measurement already includes every site load.

## 0.10.1 - Reliable solar-surplus input

- Accept both historical positive-export `restitution_inst` sensors and signed net-grid sensors without renaming an existing Home Assistant entity.
- Auto-detect entity ids containing `restitution`, `export` or `injection` as positive export; allow an explicit `restitution_inst_mode` override for ambiguous names.
- Stop converting a missing, `unknown`, `unavailable` or non-numeric grid reading into a believable `0 W` measurement.
- Suspend solar arbitration while the grid measurement is unavailable and journal one fail-safe event plus its recovery.
- Add the optional `entity_pv_power` example so photovoltaic production can appear in the existing power-debug helper.

## 0.10.0 - Explicit core coherence

- Replace implicit cooperative-MRO control priority with an explicit domain initialization and decision composition pipeline.
- Give filtration, PAC policy, MPC, certified calibration, energy/quota arbitration, safety, devices, lifecycle, status and journal one documented owner each.
- Preserve every existing AppDaemon configuration key, Home Assistant entity ID, selector option, virtual sensor and persisted learning-file contract.
- Extract Home Assistant journal categorization, translation, deduplication and publication from the control entry point.
- Normalize `opening`/`closing` cover transitions without corrupting `opening` through the shorter `open` replacement.
- Add architecture regression tests that reject duplicate component method ownership and unintended `super()` dispatch.
- Freeze the canonical v0.9.1 Home Assistant entity mapping in an automated compatibility test.
- Prepare release notes and a mandatory validation checklist without creating a tag or publishing a release.

## 0.9.1 - Protected pool-temperature calibration and readable journal

- Protect an active certified pool-temperature measurement from normal solar/grid/quota arbitration: once calibration starts, ordinary high house consumption or weak surplus no longer stops the pump. Forced stop, safety and Hors Gel keep higher priority.
- Treat every real pump interruption during a calibration as invalidating the sample; the next attempt restarts the complete hydraulic circulation delay from zero.
- Require the physical pipe sensor to remain stable after hydraulic mixing before certification. Defaults are 120 s of stability within 0.15 °C after `tempo_eau`.
- Extend `measurement_remaining_seconds` across both circulation and sensor-stability phases and publish `measurement_stability_seconds` plus `measurement_max_variation_c`.
- Keep the PAC off during decision calibration and continue MPC operation from the best estimated pool temperature until a new certified value is available.
- Turn `sensor.pool_manager_log` into an event journal: consecutive identical events are ignored, internal English tokens are translated to French, and history defaults to 50 meaningful events.
- Journal pump start/stop events, measurement starts/interruption/certification, PAC state changes and meaningful MPC plan changes while suppressing repeated “PAC already heating” messages.
- Keep the three legacy status helpers (`message_filtration_piscine`, detail and debug W) unchanged for current-state/debug compatibility; the virtual journal remains the chronological source of important events.
- No new Home Assistant helper is required.

## 0.9.0 - Full-horizon comfort and energy planning

- Extend predictive heating from a single next-bathing target to a joint MPC plan across the complete available weather horizon (up to 15 days).
- Keep every credible bathing window in the optimization so the controller can prepare for later good days even after an earlier bathing day has passed.
- Let the optimizer deliberately coast through poor-weather gaps when reheating later is cheaper, while preserving a dynamic recoverability floor high enough to keep future comfort targets reachable.
- Allow limited thermal storage (up to 1 °C above the normal target in the search) when an efficient warm-day heating window can economically carry heat across a short bad-weather interval.
- Prefer daytime heating; exceptional night heating is considered only when the same multi-window comfort plan is otherwise infeasible and remains explicitly penalized.
- Apply the configurable weekend preference before the bathing-score threshold with `chauffage_predictif_bonus_weekend` (default 10): weekends are preferred, never forced, and the minimum outdoor bathing temperature remains mandatory.
- Enrich each `mpc_plan` / dashboard forecast row with `swim`, `action`, `purpose`, `target_date`, `recoverability_floor`, day/night heat hours and predicted water temperatures.
- Expose `swim_dates`, `swim_opportunities`, `mpc_horizon_energy_kwh` and `mpc_next_swim_energy_kwh` on the predictive Home Assistant sensor.
- Expose a live forced-heating countdown through `forced_heating_ends_at` and `forced_heating_remaining_seconds`; this avoids relying on Home Assistant timer `remaining`, which is not a live countdown.
- Keep the certified-temperature stabilization countdown through `measurement_remaining_seconds`.
- No new Home Assistant helper is required.

## 0.8.3 - Bounded temperature calibration and Turbo handover

- Fix certified temperature calibration that could remain active indefinitely when pump-speed telemetry dipped below the 70% reference: once the reference speed has been confirmed, the calibration clock is monotonic and is never restarted by later transient speed reports.
- Bound the calibration startup and completion paths with a 5-minute grace period by default; a failed calibration releases control instead of leaving `measurement_active` stuck forever.
- After a calibration timeout, continue predictive control from the best available temperature estimate and wait 15 minutes by default before retrying certification.
- Keep decision-time calibration pump-only: an already-running PAC is stopped before the certified sample and restarts afterward only if the recalculated MPC still requests heat.
- Fix `Turbo • ...` -> `Automatique` / predictive mode handover: cancel the Turbo timer and immediately release the physical PAC preset back to Smart. MPC may explicitly select Turbo again if its new plan genuinely requires it.
- Expose `measurement_requested_at`, `measurement_elapsed_seconds`, `measurement_remaining_seconds` and `measurement_phase` on the predictive status sensor for dashboard diagnostics/countdowns.
- Add the virtual `sensor.piscine_score_baignade` sensor: its state is the selected bathing opportunity `usage_score`, with the configured minimum score and related forecast scores in attributes.
- No mandatory Home Assistant helper migration is required.


## 0.8.2 - Temperature calibration, cover-aware MPC and HA log sensor

- Use 70% as a temporary minimum during certified temperature calibration while preserving any already-higher automatic pump speed.
- Tie certification to the normal `tempo_eau` circulation delay and immediately return pump-speed authority to the normal strategy after certification.
- Recalculate MPC immediately after pool-cover changes and keep current vs expected-night cover states distinct.
- Publish the virtual `sensor.pool_manager_log` entity with categorized recent Pool Manager events.
- No mandatory Home Assistant helper migration is required.


## 0.8.1 - Aquagem remote-authority stability

- Prevent Aquagem/iSaver local-control handover from fighting Pool Manager in `Intelligent` and `Hors Gel` modes.
- Keep remote pump ownership alive before the iSaver ~60 s watchdog can return control to the physical panel; default keepalive is 30 s.
- Auto-enable this protection for known Aquagem/iSaver fan entity ids even when the optional `entity_pompe_local_panel_assist` switch was not added to `apps.yaml`.
- Keep the local-control handover deliberately available in `Température` and `Marche Forcée`, so manual panel control still works where intended.
- When `entity_pompe_local_panel_assist` is configured, self-heal it back to OFF if it is restored or toggled ON while an automatic/safety-owned mode is active.
- Add regression coverage for missing-switch Aquagem setups, automatic-mode keepalive, manual-mode non-interference and local-control self-healing.
- Document the recommended Aquagem local-control entities and keepalive settings.


## 0.8.0 - Adaptive Thermal Model + MPC

- Add a receding-horizon Model Predictive Controller (MPC) for predictive pool heating, enabled by default with `chauffage_predictif_mpc: true`.
- Reuse the persistent certified thermal-learning model as an adaptive plant model: learned Smart/Turbo gain, learned PAC power, passive loss, water/air delta and cover state are blended with cold-start fallbacks.
- Simulate future OFF / Smart / Turbo strategies and minimize predicted PAC energy while respecting the absolute water floor and selected bathing target.
- Prefer efficient future warm-weather heating windows when delaying heat remains physically recoverable.
- Search daytime-only plans first; admit exceptional night heating only when the same bathing opportunity is otherwise unreachable, with an explicit optimization penalty.
- Add a dynamic `adaptive_floor_temperature`: the minimum current water temperature that still keeps the selected optimized recovery path feasible. The configured `chauffage_predictif_temperature_min_eau_c` remains a hard absolute floor.
- Keep the controller receding-horizon: only the current action is executed; the multi-day plan is recalculated after new weather, certified water measurements and learned-model updates.
- Publish `planner`, `model_confidence`, `adaptive_floor_temperature`, `mpc_energy_kwh`, `mpc_night_energy_required` and `mpc_plan` on the predictive status sensor.
- Extend each 15-day dashboard forecast row with planned MPC heat hours, preset, energy and predicted water start/end temperatures.
- Keep all hydraulic, forced-stop, freeze, PAC-flow and chlorination safety rules outside MPC with higher priority.
- Reuse the existing `pool_manager_thermal_learning.json`; no Home Assistant helper migration is required.
- Keep the v0.7 trajectory planner available with `chauffage_predictif_mpc: false` for rollback/comparison.


## 0.7.3 - Exact certified-measurement pump speed

- Lock the filtration pump to the configured certified-measurement reference speed exactly (70% by default) while predictive temperature stabilization is active.
- Prevent solar, quota, catch-up, or other normal strategy requests from raising the pump above the measurement reference speed during the short certification cycle.
- Bypass normal speed ramp/delay rules for this explicit reference cycle so a pump already at 100% drops directly to 70% instead of stepping down slowly.
- Avoid redundant fan commands when the pump is already at the configured measurement speed.
- Keep the 47% hydraulic minimum unchanged outside certified measurement cycles.
- Rename the user-facing measurement state to `🌀 Stabilisation mesure température`.


## 0.7.2 - Predictive WAIT safety and diagnostic cleanup

- Stop the PAC immediately when the adaptive planner returns `WAIT` or another no-heat decision; thermal learning and certification may keep pump circulation only, never unnecessary heat production.
- Convert an in-progress `heating_learning` / `target_check` measurement into pump-only temperature stabilization after the PAC is stopped.
- Keep the configured 70% / 15-minute certified-measurement cycle available without using PAC heat as a prerequisite.
- Replace the predictive virtual sensor attribute set atomically so obsolete v0.6.x diagnostics such as `schedule`, `heating_slots`, `ready_by` and `swim_datetime` disappear after update.
- Rename the measurement status to `🌀 Stabil. mesure température` for a clearer dashboard message.


## 0.7.1 - Certified adaptive thermal decisions

- Replace the remaining day-capacity scheduler semantics with a decisive daily action model: `WAIT`, `PRESERVE`, `PREHEAT` or `MAINTAIN`.
- Add a daily thermal trajectory target so future good weather does not force an immediate return to the full water setpoint; the controller heats only as much as is needed today to keep the selected bathing day recoverable.
- Add certified pool-water measurements: 47% remains the hydraulic low limit, but the thermal model only certifies water after 15 minutes at 70% by default plus a short stability check.
- Prevent `mem_temp` and low-flow/stale pipe readings from entering thermal learning.
- Learn passive overnight loss only between two certified pool measurements; reject samples contaminated by PAC activity or a cover-state change.
- Learn PAC Smart/Turbo gain from certified measurements and retain average electrical power / derived kWh per °C when available.
- Re-certify periodically during long PAC runs so the learned gain model can continue improving automatically.
- Use the last certified temperature plus the learned model as an estimate while the pump is stopped, then correct it on the next certified mixing cycle.
- Add optional near-term hourly-weather refinement. Weekdays prioritize approximately 16:00-20:00; weekends receive additional bathing priority and a broader usage window.
- Prefer a better nearby bathing opportunity over the first marginal weather day, while still avoiding excessive delay.
- Reject weather-friendly days that are physically unreachable even with exceptional Turbo/day + Turbo/night recovery.
- Prefer Smart when it can preserve the trajectory; select Turbo only when Smart has insufficient remaining capacity.
- Allow night recovery only when daytime capacity cannot restore the trajectory, and stop again once the trajectory target is reached rather than running through the whole night.
- Keep long bad-weather periods PAC-off above the recoverability floor in both Automatique and Fin de saison • Smart.
- Separate the real current cover state used for learning from the expected future night-cover state used for planning; future nights default to `closed` when a cover entity is configured.
- Expose certified temperature, measurement state, daily action, trajectory target, thermal margin, usage-window score and night-recovery need through the predictive status sensor.


## 0.7.0 - Self-learning thermal recovery planner

- Replace the fixed bathing-hour / heating-slot scheduler with a day-level thermal recovery planner.
- Keep the 15-day weather outlook, but only act when the learned pool/PAC behavior says recovery must really begin.
- Learn real PAC water-heating gain in °C/h separately by outdoor-temperature range and PAC preset (Smart, Turbo, etc.).
- Learn passive night cooling in °C/h from water/air temperature difference and pool-cover state.
- Persist both learned models outside the HACS-managed package so AppDaemon restarts and HACS upgrades keep the thermal history.
- Skip a weather-friendly day when the pool is no longer thermally recoverable in time instead of marking it as a bathing day anyway.
- Calculate the actual recovery start day instead of using fixed J-2/J-5 rules.
- Prefer Smart daytime heating, then Turbo daytime, then allow night heating only when daytime capacity is insufficient.
- Apply the same bad-weather stop/restart strategy in Automatique and Fin de saison Smart.
- Add an optional absolute minimum-water-temperature floor to keep the pool recoverable through long cold spells.
- Keep `brassage_nuit_intelligent: false` independent from genuine heating demand: periodic night mixing remains disabled while exceptional pump+PAC night recovery can still be authorized.
- Remove the synthetic 16:00 bathing deadline, ready-by time, previous-day/morning/emergency slots, operational-horizon gate, last-chance margin logic and predictive slot anti-chatter layer.
- Remove the obsolete duplicate `pool_end_season.py` planner and its dedicated tests.
- Replace old slot diagnostics with recovery start date, recommended PAC preset, night-heating requirement, predicted night loss, projected no-heat water temperature and learned-model diagnostics.


## 0.6.1 - 15-day strategic weather outlook

- Extend predictive weather ingestion from 10 to 15 days when the configured Home Assistant provider supplies that range.
- Add distance-confidence weighting: J0-J3 strong, J4-J7 medium, J8-J10 trend, J11-J15 indicative.
- Keep the raw bathing score while exposing a new `strategic_score`, `horizon_weight` and `confidence` tier in forecast diagnostics.
- Add a 3-day operational planning horizon by default so distant forecasts can inform strategy without triggering large immediate heating expenditure.
- Continue reserve-floor maintenance while a distant opportunity is only being observed; full comfort recovery is planned once it enters the operational horizon.
- Expose forecast/operational horizon values and next-swim confidence in the predictive Home Assistant sensor.

## 0.6.0 - Season-wide predictive heating

- Promote predictive heating from a Fin-de-saison-only feature to one common weather-aware engine used by `Automatique` and `Fin de saison`.
- Rename the recommended `Première chauffe • Smart` selector option to `Début de saison • Smart`; keep the old wording accepted as a migration alias and automatically switch to `Automatique` after the setpoint is reached.
- Score bathing opportunities across up to 10 forecast days from temperature, sun/cloud conditions, precipitation and wind, with last-opportunity detection after a good day followed by a poor spell.
- Plan heating primarily on the **previous day** and target water ready by 11:00 by default; use the swimming-day morning only as a top-up and enter immediate guarantee mode if preferred windows become insufficient.
- Add weather-aware limited preload when an earlier day is substantially warmer/sunnier than a poor day-before window, while keeping most preparation close to the bathing day.
- Let `Automatique` drift to a configurable recovery reserve during long bad-weather periods instead of maintaining full setpoint; allow a larger reserve delta in `Fin de saison`.
- Learn actual PAC heating speed from real heating cycles in broad outdoor-temperature bins and blend learned performance into future scheduling.
- Prefer the persisted thermal-reference temperature while the pump is stopped instead of blindly trusting an available but potentially stale pipe sensor.
- Publish an optional virtual predictive-heating sensor with forecast rows, `🏊` bathing marker, `🔥` heating slots, ready-by time, next start/end, dynamic floor and learned PAC-rate diagnostics for Mushroom dashboards.
- Deduplicate diagnostic sensor updates to avoid second-by-second recorder churn.
- Keep pump-first PAC sequencing, post-circulation, forced stop, Hors Gel and PAC-flow fail-safe safety above every predictive decision.
- Accept v0.5 `fin_saison_*` keys as migration aliases; an existing `fin_saison_predictif: true` upgrades to the common v0.6 engine.

## 0.5.0 - Predictive end-of-season heating

- Add an opt-in predictive strategy for `Fin de saison • Smart` so the pump/PAC no longer need to remain available 24/7 merely to preserve the setpoint.
- Read Home Assistant daily weather forecasts with `weather.get_forecasts` and use up to a 10-day strategic horizon, limited by the number of days the configured provider actually supplies.
- Score likely bathing opportunities from forecast high temperature, sun/cloud condition, precipitation probability/amount and wind.
- Detect a good day followed by several poor days as a likely last bathing opportunity and give it additional scheduling margin.
- Work backwards from a configurable bathing time and measured/estimated PAC heating rate, placing required heating hours as late as possible in a preferred daytime window.
- Avoid needless overnight heating when a warm/sunny next day still provides enough time to recover the requested water temperature; start earlier, including overnight, only when required to meet the bathing deadline.
- When no credible bathing window is visible, maintain only a configurable recovery floor instead of the full PAC setpoint.
- Cache forecasts, tolerate a temporary refresh failure with a bounded stale cache, and fall back to recovery-floor behavior when forecast response data is unavailable.
- Keep legacy 24/7 `Fin de saison` behavior unchanged unless `fin_saison_predictif: true` is explicitly configured.
- Keep forced stop, Hors Gel and PAC minimum-flow fail-safes above the predictive planner.

## 0.4.6 - Mode-aware local pump control

- Revert the v0.4.5 last-command pump-speed ownership experiment after production feedback showed unexpected speed behavior, including an observed 100% / 2900 rpm condition.
- Restore normal automatic speed regulation against the physical `fan.percentage` reported by Home Assistant.
- Add optional pump-integration local-panel entities. `Température` and `Marche Forcée` enable local-control assist, while `Intelligent`, `Hors Gel` and `Arrêt Forcé` disable it so automatic and safety control remain authoritative.
- In `Température`, send the configured speed once at mode/start initialization instead of rewriting it on every periodic evaluation; after the pump integration quiet timer expires, a user may change speed locally without Pool Manager immediately overwriting it.
- Keep `Marche Forcée` non-intrusive after startup: it keeps the running speed and allows the local panel to take over when available.
- Keep startup, PAC minimum-flow, freeze protection and explicit safety commands authoritative.
- The local-panel integration entities are optional; installations without them keep previous generic fan behavior.

## 0.4.5 - Manual pump speed handoff

- Send normal pump-speed commands only when Pool Manager's requested target changes by at least the configured delta, instead of repeatedly rewriting the currently expected speed.
- Compare normal targets with the last speed command emitted by Pool Manager, so an unchanged automatic target does not immediately overwrite a manual speed adjustment made through Home Assistant or the pump integration.
- When the automatic target really changes, resume control from the physical `fan.percentage` reported by Home Assistant and keep the existing ramp and minimum-delay limits.
- Stop forcing repeated speed writes from the normal `Température` filtration path during periodic re-evaluation.
- Keep forced speed commands for delayed pump startup and safety paths such as PAC minimum flow and freeze protection.
- No YAML migration is required.
- Add regression tests for manual handoff, automatic takeover on target change and forced safety commands.

## 0.4.4 - Unified heating modes

- Add optional `entity_chauffage` support for one Home Assistant selector that centralizes all user-facing pool-heating policy.
- Add `Désactivé`, `Automatique`, `Première chauffe • Smart`, `Fin de saison • Smart` and timed Turbo strategies.
- Keep `Automatique` on the existing seasonal weather/window policy and continue respecting the optional `entity_mode_auto` gate.
- Make `Première chauffe • Smart` establish pump flow first, run the PAC in `Heat/Smart`, then return the selector to `Automatique` when the measured water reaches the climate setpoint within the configured margin.
- Make `Fin de saison • Smart` deliberately bypass the normal seasonal weather and 08:00-20:00 gate, keep `Heat/Smart` available 24/7 and maintain the minimum PAC circulation so the heat pump can preserve the requested water temperature during cold nights.
- Add timed `Turbo` modes from 1 hour to 3 days. An optional Home Assistant timer provides persistence and an optional input-text helper stores the previous heating mode; without the HA timer AppDaemon falls back to an in-memory timer.
- Restore the previous non-Turbo heating mode automatically when a Turbo timer finishes.
- Keep forced stop, `Hors Gel` and PAC-flow fail-safe safety above every heating strategy.
- Keep the legacy `entity_derogation_chauffage` path backward-compatible when the new selector is not configured.
- Add regression tests and update the canonical AppDaemon example.

## 0.4.3 - PAC automatic mode gate

- Add optional `entity_mode_auto` support for Home Assistant's master pool automatic-mode boolean.
- When configured, suspend normal automatic PAC start/stop policy unless the entity is `on`.
- Abort a pending automatic PAC start immediately if automatic mode is disabled during the pump-first startup sequence.
- Preserve the current PAC state when automatic mode is disabled, matching the previous Home Assistant automation behavior instead of forcing an automatic shutdown.
- Keep temporary heating override handling and PAC flow fail-safe protection independent of the automatic-mode gate.
- Preserve backward compatibility when `entity_mode_auto` is omitted.
- Add regression tests and canonical YAML examples for the new gate.

## 0.4.2 - Compact status history

- Stabilize `Message Filtration Piscine détail` so second-by-second timer countdowns no longer create Home Assistant state-history spam.
- Replace changing countdown values with semantic states such as `temporisation arrêt`, `temporisation démarrage`, `attente surplus stable` and `anti-coupure`.
- Remove instantaneous surplus, grid, PV and pump watt values from the detailed status because those values already belong in the dedicated debug field.
- Preserve useful operational context such as daily quota, speed, PAC state, quota decisions, deadlines and freeze-protection information.
- Deduplicate repeated semantic timer fragments.
- Keep filtration, PAC, solar, quota and fail-safe control logic unchanged.
- Add regression tests proving that changing timer seconds and electrical values no longer churn the detailed status.

## 0.4.1 - Cloudy-day catch-up fix

- Allow Intelligent-mode daytime sanitary catch-up to start even when PV surplus is below the normal 500 W solar-start threshold.
- Keep the PV threshold and stability delay mandatory for opportunistic solar-only starts.
- Preserve the daylight gate: cloudy-day catch-up still cannot start before sunrise.
- Add regression tests for zero-surplus daytime catch-up and the pre-sunrise block.

## 0.4.0 - Daylight-aware Intelligent mode

- Use AppDaemon's real sunrise/sunset information for the main Intelligent filtration window when available; retain the configured fixed solar hours as an automatic fallback.
- Pace expected daily filtration progress across the real daylight period instead of a permanently fixed 09:00-18:00 window.
- Prevent a large electrical export from starting Intelligent filtration before sunrise when real-sun tracking is enabled.
- Start evening catch-up after the real sunset while keeping the existing configured catch-up deadline.
- Turn the existing `mem_temp` helper into a smoothed thermal reference: while the pump is stopped, the next filtration target starts from the representative stored water temperature.
- Once circulation has run long enough for the water probe to be representative, the live filtration target immediately uses the real measured temperature and the persisted thermal reference is updated progressively.
- Never update the persisted thermal reference from a fail-safe substituted water temperature; only a valid physical water probe may refresh it.
- Disable periodic night mixing by default in `Intelligent` mode because it is no longer required merely to refresh temperature.
- Keep `Hors Gel` periodic and continuous circulation completely independent and unchanged by the Intelligent night-mixing setting.
- Add regression tests for thermal-reference smoothing, daylight quota pacing and the separation between Intelligent night mixing and freeze protection.

## 0.3.1 - Cold-water chlorination protection

- Inhibit chlorinator production when the real pool-water temperature is at or below 15 °C by default.
- Add 1 °C hysteresis by default: chlorination is only released again at or above 16 °C, avoiding rapid on/off switching around the threshold.
- Treat an `unknown` or `unavailable` physical water-temperature entity as unsafe for electrolysis and immediately command zero production.
- Keep the existing filtration temperature fail-safe separate: filtration may use memory/last-valid/conservative fallback, while chlorination deliberately requires a valid physical water-temperature reading.
- Re-evaluate chlorination immediately on every water-temperature state change, including transitions to `unavailable`.
- Keep the protection enabled by default with optional `protection_electrolyse_froid`, `electrolyse_temperature_arret_c` and `electrolyse_temperature_reprise_c` settings.
- No Home Assistant automation change is required for this protection; it uses the existing `temperature_eau` and chlorinator entities.

## 0.3.0 - PAC automation and fail-safe safety layer

- Add an opt-in automatic PAC policy using the existing warm/cold thresholds and the 08:00-20:00 operating window.
- Sequence every automatic PAC start as pump ON -> confirmed minimum circulation speed -> PAC `Heat`; abort the PAC start if circulation cannot be confirmed within the configured timeout.
- Sequence normal PAC shutdown as PAC `Off` -> configurable post-circulation -> return to the normal filtration strategy.
- Keep the existing Home Assistant temporary heating override as a separate policy boundary; automatic PAC management does not fight an active override.
- Add PAC flow fail-safe: when PAC power indicates activity but pump circulation at the minimum speed is not confirmed, attempt to restore circulation and stop the PAC after a bounded safety timeout when possible.
- Add adaptive freeze protection with hysteresis: continuous minimum circulation at/below the low threshold, release only above the high threshold, while retaining the existing periodic `Hors Gel` circulation outside the critical range.
- Make low outdoor temperature protection independent of the mode-selection automation, so a missed `Hors Gel` mode switch cannot leave the hydraulic circuit static during a real freeze.
- Treat loss of the outdoor-temperature entity while already in `Hors Gel` as a freeze risk and fall back to continuous circulation.
- Keep explicit `Arrêt Forcé` as the highest-priority user command.
- Prevent an unavailable water-temperature sensor from silently becoming 10 °C: use the HA memory helper, then the last valid reading, then a configurable conservative fallback.
- When PAC climate state is unavailable but power proves that the PAC is active, keep a PAC circulation demand instead of assuming the PAC is off.
- Add fail-safe logging, regression tests and canonical configuration examples for the new safety settings.
- Keep PAC automatic takeover and adaptive freeze circulation disabled by default for backwards compatibility; the general fail-safe layer remains enabled by default.

## 0.2.2 - Adaptive filtration target

- Replace the former hot-water polynomial with a continuous adaptive curve: temperature/2 up to 25 °C, then a mild exponential branch above 25 °C.
- Keep the adaptive curve anchored at 12.5 equivalent hours at 25 °C with a 0.05 exponential growth coefficient and the existing 24 h safety cap.
- Keep the former polynomial in the code as a reference helper, but no longer use it for the active `mode_calcul` abaque path.
- Count equivalent filtration from the ratio of estimated hydraulic flow to estimated reference flow instead of the raw pump speed percentage.
- Keep the daily filtered-volume helper explicitly approximate; Pool Manager does not claim to have a physical flow-meter.
- Preserve 70% as the reference filtration speed in the current example configuration.
- Add regression tests for the cool-water T/2 branch, continuity at 25 °C, hot-water exponential values and relative-flow equivalent-hour accounting.

## 0.2.1 - Energy-aware PAC/quota arbitration

- Prevent an impossible daily quota from forcing the pump to 100% indefinitely.
- Distinguish a recoverable critical quota from a quota that is already mathematically impossible before the configured deadline.
- Keep PAC circulation at its configured minimum when grid import exceeds the daytime PAC import allowance and quota is not recoverably critical.
- Hand control back to the existing solar/PID logic while the installation is exporting or remains inside the permitted PAC import margin.
- Preserve the PAC minimum-flow requirement during a heating override.
- Surface `PAC éco réseau`, `quota différé`, `quota critique` and `quota impossible` decisions in the existing status fields.
- Add regression tests based on the production case that previously drove the pump to 100% while importing about 2.7 kW.

## 0.2.0 - Heating override boundary

- Add optional `entity_derogation_chauffage` Home Assistant input.
- Treat an active heating override as a PAC circulation demand in Intelligent mode.
- Re-evaluate Pool Manager immediately when the override state changes.
- Keep Home Assistant responsible for the override timer and PAC mode/preset.
- Reuse the existing PAC priority, quota and solar arbitration instead of adding a second pump-control path.
- Preserve previous behavior when no override entity is configured.
- Add regression tests for override detection and PAC-demand fallback.

## 0.1.3 - Simpler status fields

- Reuse the existing short and detailed Home Assistant status helpers for quota information.
- Remove the need for the extra `message_filtration_quota` helper introduced in 0.1.2.
- Keep the short status focused on the current Pool Manager decision.
- Prefix the existing detailed status with the daily equivalent-filtration state and then keep the useful operating details.
- Remove duplicate legacy `x.y/z.yh` progress fragments from the detailed line.

## 0.1.2 - Structured quota status

- Add an optional structured Home Assistant quota summary with need, completed equivalent filtration, remaining equivalent filtration and the current Pool Manager decision.
- Format quota durations as hours and minutes for easier dashboard reading.
- Keep the existing short status and detailed status outputs unchanged.
- Keep the new quota output fully optional through `message_filtration_quota`.

## 0.1.1 - Chlorinator safety timeout

- Avoid sending a chlorinator production command when the Home Assistant number entity already has the requested value.
- Keep forced-stop safety order: request chlorinator shutdown before stopping the pump.
- Bound the forced-stop chlorinator service wait to 3 seconds by default so an unresponsive chlorinator cannot delay pump shutdown indefinitely.
- Add regression tests for duplicate chlorinator writes, forced-stop timeout handling and pump shutdown after a chlorinator timeout.
- Document `timeout_electrolyseur_force_s` in the example configuration.

## 0.1.0 - Initial public baseline

- Import the existing production AppDaemon pool controller.
- Split the controller into maintainable modules without intentionally changing the production strategy.
- Cap the daily equivalent filtration target to 24 hours everywhere (display, quota and schedule).
- Keep the requested filtration window inside the current day while preserving its duration when possible.
- Make AppDaemon reload/startup non-destructive: no unconditional pump shutdown on `initialize()`.
- Resume the current pump percentage when available.
- Keep Aquagem and AstralPool device handling outside Pool Manager through Home Assistant entities.
- Add HACS AppDaemon repository metadata, example configuration, GPL-3.0 licensing, CI and validation tests.
