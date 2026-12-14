#include "mock_hal.h"
#include "sb_api.h"
#include "sb_app.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_app_t app;
    sb_app_init(&app, &hal, true);
    sb_app_tick(&app);

    /* 1. String helper & JSON escaping safety */
    char sbuf[32];
    assert(sb_json_get_str("{\"name\": \"Bumper Bar\"}", "name", sbuf, sizeof(sbuf)));
    assert(strcmp(sbuf, "Bumper Bar") == 0);
    assert(sb_json_get_str("{\"name\": \"Bad\\\"Quote\\n\"}", "name", sbuf, sizeof(sbuf)));
    assert(strchr(sbuf, '"') == NULL && strchr(sbuf, '\\') == NULL);

    /* 2. Status & Rules JSON serialization */
    char buf[12288];
    size_t len = sb_api_status_json(&app, true, false, buf, sizeof(buf));
    assert(len > 300 && len < sizeof(buf));
    assert(strstr(buf, "\"sim_mode\":true") != NULL);
    assert(strstr(buf, "\"state\":\"ACTIVE\"") != NULL);
    assert(strstr(buf, "\"config_dirty\":false") != NULL);
    assert(strstr(buf, "\"wifi\":{\"ssid\":\"SwitchBot-RevC\"") != NULL);
    assert(strstr(buf, "\"outputs\":[") != NULL);
    assert(strstr(buf, "\"inputs\":[") != NULL);

    size_t rlen = sb_api_rules_json(&app, buf, sizeof(buf));
    assert(rlen > 100 && strstr(buf, "\"rules\":[") != NULL);
    assert(strstr(buf, "\"out_ch\":") != NULL);

    /* 3. Output manual Force ON + camp_allowed + rename + priority */
    assert(sb_api_handle_output_cmd(&app,
        "{\"ch\": 3, \"override\": true, \"on\": true, \"camp_allowed\": true, \"priority\": 3, \"name\": \"Rock Floods\"}"));
    sb_app_tick(&app);
    assert(app.outputs.manual_override[2]);
    assert(app.outputs.applied_on[2]);
    assert(app.outputs.cfg[2].camp_allowed);
    assert(app.outputs.cfg[2].priority == 3);
    assert(strcmp(app.outputs.cfg[2].name, "Rock Floods") == 0);
    assert(app.config_dirty);
    assert(!sb_api_handle_output_cmd(&app, "{\"ch\": 99, \"override\": true}"));

    /* 4. Input config command */
    assert(sb_api_handle_input_cmd(&app,
        "{\"ch\": 2, \"name\": \"Winch Arm\", \"polarity\": \"ANY_HIGH\", \"debounce_ms\": 50, \"hold_ms\": 1000}"));
    assert(strcmp(app.inputs.cfg[1].name, "Winch Arm") == 0);
    assert(app.inputs.cfg[1].polarity == SB_ACTIVE_ANY_HIGH);
    assert(app.inputs.cfg[1].debounce_ms == 50);
    assert(app.inputs.cfg[1].hold_ms == 1000);
    assert(!sb_api_handle_input_cmd(&app, "{\"ch\": 2, \"polarity\": \"BOGUS\"}"));

    /* 5. RGB config command (including led_count) */
    assert(sb_api_handle_rgb_cmd(&app, "{\"zone\": 1, \"mode\": 1, \"r\": 10, \"g\": 200, \"b\": 40, \"brightness\": 255, \"led_count\": 24}"));
    sb_app_tick(&app);
    assert(m.rgb_pixels[0][0].r == 10 && m.rgb_pixels[0][0].g == 200 && m.rgb_pixels[0][0].b == 40);
    assert(app.rgb.cfg[0].led_count == 24);
    assert(m.rgb_counts[0] == 24);

    /* 6. Power command (lvc_cutoff_mv capped at 12400 for >= 200 mV hysteresis) */
    assert(!sb_api_handle_power_cmd(&app, "{\"lvc_cutoff_mv\": 12600}"));
    assert(sb_api_handle_power_cmd(&app, "{\"camp_enabled\": false, \"camp_timeout_min\": 30, \"lvc_cutoff_mv\": 12000}"));
    assert(!app.power.cfg.camp_mode_enabled);
    assert(app.power.cfg.camp_timeout_ms == 30U * 60U * 1000U);
    assert(app.power.cfg.lvc_cutoff_mv == 12000U);

    /* 7. Rule CRUD: reject NONE primary, edit existing, append new, delete appended */
    size_t orig_rules = app.rules.count;
    assert(!sb_api_handle_rule_cmd(&app, "{\"idx\": -1, \"primary\": \"NONE\", \"out_ch\": 1}"));
    assert(sb_api_handle_rule_cmd(&app, "{\"idx\": 0, \"enabled\": false}"));
    assert(!app.rules.rules[0].enabled);

    assert(sb_api_handle_rule_cmd(&app,
        "{\"idx\": -1, \"primary\": \"IN_HOLD\", \"primary_ch\": 2, \"interlock\": \"CAN_IGN_RUN\", \"out_ch\": 4, \"require_ign\": true}"));
    assert(app.rules.count == orig_rules + 1);
    assert(app.rules.rules[orig_rules].primary == SB_TRIG_IN_HOLD);
    assert(app.rules.rules[orig_rules].primary_ch == 1);
    assert(app.rules.rules[orig_rules].interlock == SB_TRIG_CAN_IGN_RUN);
    assert(app.rules.rules[orig_rules].out_ch == 3);
    assert(app.rules.rules[orig_rules].require_ign);

    char del_cmd[64];
    snprintf(del_cmd, sizeof(del_cmd), "{\"idx\": %u, \"delete\": true}", (unsigned)orig_rules);
    assert(sb_api_handle_rule_cmd(&app, del_cmd));
    assert(app.rules.count == orig_rules);

    /* 8. CAN log + profile editor */
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x2FA, .dlc = 4, .data = { 0x01, 0x00, 100, 0x00 } });
    sb_app_tick(&app);
    size_t clen = sb_api_can_log_json(&app, buf, sizeof(buf));
    assert(clen > 100 && strstr(buf, "\"frames\":[") != NULL && strstr(buf, "\"0x2FA\"") != NULL);
    assert(sb_api_handle_can_profile_cmd(&app,
        "{\"sig\": \"reverse\", \"id\": \"0x314\", \"byte_idx\": 2, \"mask\": \"0x80\", \"shift\": 7, \"invert\": true, \"bus_timeout_ms\": 2000}"));
    assert(app.can.profile.sig_reverse.id == 0x314);
    assert(app.can.profile.sig_reverse.byte_idx == 2);
    assert(app.can.profile.sig_reverse.mask == 0x80);
    assert(app.can.profile.sig_reverse.shift == 7);
    assert(app.can.profile.sig_reverse.invert);
    assert(app.can.profile.bus_timeout_ms == 2000);
    assert(!sb_api_handle_can_profile_cmd(&app, "{\"sig\": \"bogus\", \"id\": \"0x200\"}"));

    /* 9. Wi-Fi & BLE passkey validation + compact BLE GATT JSON (< 480 B) */
    assert(!sb_api_handle_wifi_cmd(&app, "{\"ap_pass\": \"short\"}"));
    assert(!sb_api_handle_wifi_cmd(&app, "{\"ap_pass\": \"bad\\\\pass123\"}"));
    assert(sb_api_handle_wifi_cmd(&app, "{\"ap_ssid\": \"TrailJK\", \"ap_pass\": \"secretpass99\", \"idle_timeout_min\": 15, \"ap_on_boot\": false, \"ble_passkey\": 1234}"));
    assert(strcmp(app.wifi_cfg.ap_ssid, "TrailJK") == 0);
    assert(app.wifi_cfg.idle_timeout_min == 15 && !app.wifi_cfg.ap_on_boot && app.wifi_cfg.ble_passkey == 1234U);
    len = sb_api_status_json(&app, true, false, buf, sizeof(buf));
    assert(len > 100 && strstr(buf, "\"ble_passkey\":1234}") != NULL);

    char ble_buf[512];
    size_t blen = sb_api_ble_status_json(&app, ble_buf, sizeof(ble_buf));
    assert(blen > 50 && blen < 480 && strstr(ble_buf, "\"pwr\":") != NULL);
    size_t brlen = sb_api_ble_rules_summary_json(&app, ble_buf, sizeof(ble_buf));
    assert(brlen > 30 && brlen < 480 && strstr(ble_buf, "\"r\":[") != NULL);

    /* 10. BLE command dispatcher (output + wifi + can_profile + save + factory_reset) */
    assert(sb_api_handle_ble_cmd(&app, "{\"cmd\": \"output\", \"ch\": 1, \"name\": \"BLE Roof\"}"));
    assert(strcmp(app.outputs.cfg[0].name, "BLE Roof") == 0);
    assert(sb_api_handle_ble_cmd(&app, "{\"cmd\": \"wifi\", \"idle_timeout_min\": 5}"));
    assert(app.wifi_cfg.idle_timeout_min == 5);
    assert(sb_api_handle_ble_cmd(&app, "{\"cmd\": \"can_profile\", \"bus_timeout_ms\": 1800}"));
    assert(app.can.profile.bus_timeout_ms == 1800);
    assert(sb_api_handle_ble_cmd(&app, "{\"cmd\": \"save\"}"));
    assert(!app.config_dirty && app.save_count == 1);
    assert(sb_api_handle_ble_cmd(&app, "{\"cmd\": \"factory_reset\"}"));
    assert(strcmp(app.outputs.cfg[0].name, "Light Bar / Aux 1") == 0);
    assert(app.save_count == 0);
    assert(!sb_api_handle_ble_cmd(&app, "{\"cmd\": \"unknown_op\"}"));

    printf("test_api: PASS\n");
    return 0;
}
