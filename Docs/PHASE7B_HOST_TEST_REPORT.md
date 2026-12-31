# D04 — Phase 7B host verification report

Scope: static CSV/ST check and actual exported local ST executed using the host subset interpreter. External FBs are explicit test doubles. PLC compilation and physical I/O are **not tested**.

**Host result: 96/96 PASS**

## Static interface audit

Check | Result
---|---:|
CSV files | 14
Local CSV/ST pairs | 12
Unique global words | 73
POU declarations | 177
End-of-scan debug slots | 81
Local call sites | 17
Local pin bindings | 107

Local binding directions and types checked. No external declaration verification implied.

## Individual host test groups

| Test | Result |
|---|---|
| `test_control_mv.TestControlMV.test_ctest_and_at_use_direct_output_limits` | PASS |
| `test_control_mv.TestControlMV.test_ctest_full_dint_range_saturates_without_conversion_overflow` | PASS |
| `test_control_mv.TestControlMV.test_pid_and_ff_use_direct_output_limits` | PASS |
| `test_control_mv.TestControlMV.test_pid_ff_widened_sum_and_saturation` | PASS |
| `test_control_mv.TestControlMV.test_saturation_never_overrides_sensor_fault_or_overtemp` | PASS |
| `test_control_mv.TestControlMV.test_stop_clears_wide_request_and_saturation_status` | PASS |
| `test_control_mv.TestMVLimitConfiguration.test_invalid_limits_do_not_release_overtemp` | PASS |
| `test_control_mv.TestMVLimitConfiguration.test_invalid_limits_stop_before_external_control` | PASS |
| `test_control_mv.TestMVLimitConfiguration.test_limit_validator_edges_and_priority` | PASS |
| `test_control_mv.TestMVNormalize.test_full_dint_domain_boundaries` | PASS |
| `test_debug_var.TestDebugSnapshot.test_apply_snapshot_matches_new_configuration` | PASS |
| `test_debug_var.TestDebugSnapshot.test_full_width_and_final_output_not_pre_control_request` | PASS |
| `test_debug_var.TestDebugSnapshot.test_j_type_stop_and_recovery_after_sensor_fault` | PASS |
| `test_do_chain.TestDOChain.test_default_logic_and_select_direct_alarm` | PASS |
| `test_do_chain.TestDOChain.test_do0_indicator_default_policy` | PASS |
| `test_do_chain.TestDOChain.test_full_logic_mask_range_without_signed_conversion` | PASS |
| `test_do_chain.TestDOChain.test_invalid_alarm_stops_heat_and_skips_logic` | PASS |
| `test_do_chain.TestDOChain.test_invalid_logic_never_wraps_or_masks` | PASS |
| `test_do_chain.TestDOChain.test_invalid_protection_mask_does_not_bypass_service` | PASS |
| `test_do_chain.TestDOChain.test_invalid_selector_and_unknown_system_mode` | PASS |
| `test_do_chain.TestDOChain.test_protection_default_and_current_result_when_no_override` | PASS |
| `test_do_chain.TestDOChain.test_protection_override_priority_and_release` | PASS |
| `test_do_chain.TestDOChain.test_sensor_fault_mask_checked_by_service` | PASS |
| `test_do_chain.TestDOChain.test_sensor_fault_overrides_stale_logic_and_recovers` | PASS |
| `test_do_chain.TestDOService.test_every_4_bit_mask_and_disabled` | PASS |
| `test_do_chain.TestDOService.test_invalid_mask_and_disabled_priority` | PASS |
| `test_l05_diagrams.TestL05Diagrams.test_drawio_pages_and_graph_integrity` | PASS |
| `test_l05_diagrams.TestL05Diagrams.test_generated_pin_map_and_diagram_match_st` | PASS |
| `test_phase7.TestControllerStageOwner.test_ff_zero_on_stop_ctest_fault_and_overtemp` | PASS |
| `test_phase7.TestControllerStageOwner.test_owner_reinitializes_only_on_path_entry` | PASS |
| `test_phase7.TestControllerStageOwner.test_re_at_from_ctest_and_transition_to_pid` | PASS |
| `test_phase7.TestPVPlausibility.test_analog_step_disabled_but_error_recovery_still_required` | PASS |
| `test_phase7.TestPVPlausibility.test_bad_filter_rolls_back_the_raw_reference` | PASS |
| `test_phase7.TestPVPlausibility.test_both_step_directions_and_boundary` | PASS |
| `test_phase7.TestPVPlausibility.test_dint_delta_no_overflow_and_bad_configuration` | PASS |
| `test_phase7.TestPVPlausibility.test_initial_fault_without_reference_requires_window` | PASS |
| `test_phase7.TestPVPlausibility.test_latched_overtemperature_survives_spike_and_recovery` | PASS |
| `test_phase7.TestPVPlausibility.test_local_recovery_window_cannot_be_shortened_below_60ms` | PASS |
| `test_phase7.TestPVPlausibility.test_manual_confirmation_is_cancelled_by_invalid_control_configuration` | PASS |
| `test_phase7.TestPVPlausibility.test_manual_rebase_aborts_on_invalid_or_anchor_excursion` | PASS |
| `test_phase7.TestPVPlausibility.test_manual_rebase_requires_stopped_fault_and_full_window` | PASS |
| `test_phase7.TestPVPlausibility.test_plc_observed_spike_then_disconnection` | PASS |
| `test_phase7.TestPVPlausibility.test_recovery_count_restarts_on_second_jump_or_bad_word` | PASS |
| `test_phase7.TestPVPlausibility.test_recovery_window_rejects_creeping_outside_fixed_reference` | PASS |
| `test_phase7.TestPVPlausibility.test_stable_high_never_implicitly_rebases` | PASS |
| `test_phase7.TestPVPlausibility.test_type_change_during_fault_cannot_bypass_reference` | PASS |
| `test_project_interfaces.TestProjectInterfaces.test_all_csv_st_interfaces` | PASS |
| `test_project_interfaces.TestProjectInterfaces.test_static_audit_rejects_implicit_narrowing_and_wrong_types` | PASS |
| `test_pwm_chain.TestL05Wiring.test_cooling_request_and_ch1_mirror` | PASS |
| `test_pwm_chain.TestL05Wiring.test_cooling_reserved_always_disabled` | PASS |
| `test_pwm_chain.TestL05Wiring.test_invalid_range_and_recovery` | PASS |
| `test_pwm_chain.TestL05Wiring.test_recovery_uses_mapped_history` | PASS |
| `test_pwm_chain.TestL05Wiring.test_zero_or_negative_with_nonzero_minimum` | PASS |
| `test_pwm_chain.TestOutputService.test_gate_and_bounds` | PASS |
| `test_pwm_chain.TestPwmCalculation.test_full_int_input_span` | PASS |
| `test_pwm_chain.TestPwmCalculation.test_hard_bounds_override_step` | PASS |
| `test_pwm_chain.TestPwmCalculation.test_invalid_configuration` | PASS |
| `test_pwm_chain.TestPwmCalculation.test_mapping_vectors` | PASS |
| `test_pwm_chain.TestPwmCalculation.test_monotonicity_and_exact_endpoints` | PASS |
| `test_pwm_chain.TestPwmCalculation.test_step` | PASS |
| `test_sensor_chain.TestInputToOutput.test_alarm_latch_and_invalid_pv_priority` | PASS |
| `test_sensor_chain.TestInputToOutput.test_all_sensor_ranges_inclusive_boundaries` | PASS |
| `test_sensor_chain.TestInputToOutput.test_at_completion_still_transitions_to_pid` | PASS |
| `test_sensor_chain.TestInputToOutput.test_bad_filtered_sample_is_not_published` | PASS |
| `test_sensor_chain.TestInputToOutput.test_ctest_and_stop` | PASS |
| `test_sensor_chain.TestInputToOutput.test_latched_overtemp_does_not_release_on_active_alarm_or_raw_high` | PASS |
| `test_sensor_chain.TestInputToOutput.test_normal_pid_calls_filter_and_mirrors` | PASS |
| `test_sensor_chain.TestInputToOutput.test_plc_screenshot_j_type_recovers_without_run` | PASS |
| `test_sensor_chain.TestInputToOutput.test_range_and_type_errors_do_not_clip_pv` | PASS |
| `test_sensor_chain.TestInputToOutput.test_raw_errors_skip_every_control_path` | PASS |
| `test_sensor_chain.TestInputToOutput.test_recovery_requires_explicit_run_and_reseeds_filter` | PASS |
| `test_sensor_chain.TestInputToOutput.test_type_change_stops_and_invalidates_tuning` | PASS |
| `test_sensor_chain.TestSensorService.test_raw_word_preservation_and_boundary` | PASS |
| `test_sensor_chain.TestSensorService.test_type_change_is_not_a_latched_reset` | PASS |
| `test_sensor_chain.TestSensorService.test_type_lookup_all_dtdm04_codes` | PASS |
| `test_sensor_config.TestAnalogInputConfigService.test_only_supported_authorized_types_are_mapped` | PASS |
| `test_sensor_config.TestAnalogInputConfigService.test_query_does_not_map_requested_type` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_direct_invalid_config_stops_all_paths_and_requires_restart` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_external_type_change_invalidates_config_without_clipping` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_invalid_apply_changes_nothing_even_when_running` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_overtemp_latch_not_released_by_invalid_config_or_apply` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_startup_and_staging_without_apply` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_successful_apply_same_type_is_atomic_and_consumed` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_valid_apply_all_supported_codes_uses_manual_bounds` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_valid_apply_on_sensor_fault_does_not_override_sensor_state` | PASS |
| `test_sensor_config.TestSensorConfigurationChain.test_valid_type_apply_requires_manual_run_and_retune` | PASS |
| `test_sensor_config.TestSensorConfigurationValidator.test_invalid_values_and_priority` | PASS |
| `test_sensor_config.TestSensorConfigurationValidator.test_valid_ranges_and_exact_boundaries` | PASS |
| `test_task_sequence.TestTaskSequence.test_apply_precedes_snapshot_and_blocks_changed_type` | PASS |
| `test_task_sequence.TestTaskSequence.test_at_then_pid_feedforward_scan_order` | PASS |
| `test_task_sequence.TestTaskSequence.test_authorized_mapping_occurs_between_validation_and_snapshot` | PASS |
| `test_task_sequence.TestTaskSequence.test_ctest_and_stop_still_evaluate_alarm` | PASS |
| `test_task_sequence.TestTaskSequence.test_fault_paths_still_map_all_outputs_each_scan` | PASS |
| `test_task_sequence.TestTaskSequence.test_phase_sections_in_order_and_single_output_writers` | PASS |
| `test_task_sequence.TestTaskSequence.test_post_control_alarm_protection_before_mapping` | PASS |
| `test_task_sequence.TestTaskSequence.test_queries_read_only_and_rejected_request_never_maps` | PASS |

## PLC verification pending

| Call | Library/type | Status |
|---|---|---|
| `FN_sensorLPF` | `FN_sensorLPF (external)` | NOT TESTED on PLC |
| `myDELTA_DT_AT` | `DL_SSM_CTRL_LIB.FB_AT` | NOT TESTED on PLC |
| `myDELTA_DT_PID_FB` | `DL_SSM_CTRL_LIB.FB_PID_FB_CONTROL` | NOT TESTED on PLC |
| `FN_FFcontrol_Linear` | `FN_FFcontrol_Linear (external)` | NOT TESTED on PLC |
| `myCtest` | `DL_SSM_FB_LIB.DFB_myCtest` | NOT TESTED on PLC |
| `myAlarm` | `DL_SSM_FB_LIB.DFB_APP_USER_ALARM` | NOT TESTED on PLC |
| `myLogic` | `DL_SSM_FB_LIB.DFB_APP_USER_LOGIC` | NOT TESTED on PLC |

Legacy local blocks not called by this task: FB_sensorErrorCheck, FN_MAX_min.

Run again with `python Tools/run_phase6_checks.py --report`.
