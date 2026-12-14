#include "mock_hal.h"
#include "sb_api.h"
#include "sb_app.h"
#include "sb_storage.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_app_t app;
    sb_app_init(&app, &hal, true);
    assert(app.save_count == 0);
    assert(!app.config_dirty);
    assert(strcmp(app.outputs.cfg[0].name, "Light Bar / Aux 1") == 0);

    /* 1. Mutate output names, input config, RGB zone, power config, and append rule */
    assert(sb_api_handle_output_cmd(&app, "{\"ch\": 2, \"name\": \"Ditch Lights\", \"priority\": 3, \"camp_allowed\": true}"));
    assert(sb_api_handle_input_cmd(&app, "{\"ch\": 3, \"name\": \"Compressor Sw\", \"polarity\": \"12V\", \"debounce_ms\": 45, \"hold_ms\": 900}"));
    assert(sb_api_handle_rgb_cmd(&app, "{\"zone\": 2, \"mode\": 1, \"r\": 12, \"g\": 34, \"b\": 56, \"brightness\": 180}"));
    assert(sb_api_handle_power_cmd(&app, "{\"camp_enabled\": false, \"camp_timeout_min\": 42, \"lvc_cutoff_mv\": 12100}"));
    assert(sb_api_handle_rule_cmd(&app, "{\"idx\": -1, \"primary\": \"CAN_PARK_BRAKE\", \"out_ch\": 6, \"require_ign\": false}"));
    assert(sb_api_handle_can_profile_cmd(&app, "{\"sig\": \"reverse\", \"id\": \"0x215\", \"byte_idx\": 1, \"mask\": \"0x08\", \"shift\": 3}"));
    assert(sb_api_handle_wifi_cmd(&app, "{\"ap_ssid\": \"JeepSwitchBot\", \"idle_timeout_min\": 25, \"ap_on_boot\": false, \"ble_passkey\": 246810}"));
    assert(app.config_dirty);
    assert(app.rules.count == 11);

    /* 2. Save to simulated NVS */
    assert(sb_storage_save(&app));
    assert(!app.config_dirty);
    assert(app.save_count == 1);
    assert(m.storage_len == sizeof(sb_persisted_cfg_t));

    /* 3. Simulate cold reboot preserving m.storage_buf */
    sb_app_t rebooted;
    sb_app_init(&rebooted, &hal, true);
    assert(!rebooted.config_dirty);
    assert(rebooted.save_count == 1);
    assert(strcmp(rebooted.outputs.cfg[1].name, "Ditch Lights") == 0);
    assert(rebooted.outputs.cfg[1].priority == 3);
    assert(rebooted.outputs.cfg[1].camp_allowed);
    assert(strcmp(rebooted.inputs.cfg[2].name, "Compressor Sw") == 0);
    assert(rebooted.inputs.cfg[2].polarity == SB_ACTIVE_12V);
    assert(rebooted.inputs.cfg[2].debounce_ms == 45);
    assert(rebooted.inputs.cfg[2].hold_ms == 900);
    assert(rebooted.rgb.cfg[1].mode == SB_RGB_SOLID);
    assert(rebooted.rgb.cfg[1].color.r == 12 && rebooted.rgb.cfg[1].color.g == 34 && rebooted.rgb.cfg[1].color.b == 56);
    assert(!rebooted.power.cfg.camp_mode_enabled);
    assert(rebooted.power.cfg.camp_timeout_ms == 42U * 60U * 1000U);
    assert(rebooted.power.cfg.lvc_cutoff_mv == 12100U);
    assert(rebooted.rules.count == 11);
    assert(rebooted.rules.rules[10].primary == SB_TRIG_CAN_PARK_BRAKE);
    assert(rebooted.rules.rules[10].out_ch == 5);
    assert(!rebooted.rules.rules[10].require_ign);
    assert(rebooted.can.profile.sig_reverse.id == 0x215 && rebooted.can.profile.sig_reverse.byte_idx == 1);
    assert(strcmp(rebooted.wifi_cfg.ap_ssid, "JeepSwitchBot") == 0 && rebooted.wifi_cfg.idle_timeout_min == 25);
    assert(rebooted.wifi_cfg.ble_passkey == 246810U);

    /* 4. Corrupt a payload byte -> CRC mismatch must reject load safely */
    m.storage_buf[sizeof(sb_persisted_cfg_t) - 8] ^= 0x5AU;
    sb_app_t corrupt_boot;
    sb_app_init(&corrupt_boot, &hal, true);
    assert(corrupt_boot.save_count == 0);
    assert(corrupt_boot.rules.count == 10);
    assert(strcmp(corrupt_boot.outputs.cfg[1].name, "Spot Lights / Aux 2") == 0);

    /* 5. Re-save then test factory reset */
    assert(sb_storage_save(&rebooted));
    assert(m.storage_len > 0);
    assert(sb_storage_factory_reset(&rebooted, true));
    assert(m.storage_len == 0);
    assert(rebooted.save_count == 0);
    assert(!rebooted.config_dirty);
    assert(rebooted.rules.count == 10);
    assert(strcmp(rebooted.outputs.cfg[1].name, "Spot Lights / Aux 2") == 0);

    printf("test_storage: PASS\n");
    return 0;
}
