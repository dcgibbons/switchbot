#include "sb_storage.h"
#include <stdio.h>
#include <string.h>

/* Keep 1.5 KB persistence staging buffer off small FreeRTOS task stacks */
static sb_persisted_cfg_t s_blob;

uint32_t sb_storage_crc32(const void *data, size_t len) {
    const uint8_t *p = (const uint8_t *)data;
    uint32_t crc = 0xFFFFFFFFU;
    for (size_t i = 0; i < len; i++) {
        crc ^= p[i];
        for (int b = 0; b < 8; b++) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1U));
            crc = (crc >> 1) ^ (0xEDB88320U & mask);
        }
    }
    return ~crc;
}

static void wifi_default_cfg(sb_wifi_cfg_t *cfg) {
    memset(cfg, 0, sizeof(*cfg));
    snprintf(cfg->ap_ssid, sizeof(cfg->ap_ssid), "SwitchBot-RevC");
    snprintf(cfg->ap_pass, sizeof(cfg->ap_pass), "switchbot123");
    cfg->idle_timeout_min = 10;
    cfg->ap_on_boot       = true;
    cfg->ble_passkey      = 123456U;
}

static void sanitize_bit_sig(sb_can_bit_sig_t *s) {
    s->id &= 0x1FFFFFFFU;
    if (s->byte_idx >= SB_CAN_DATA_LEN) s->byte_idx = 0;
    if (s->shift > 7)                   s->shift = 0;
}

bool sb_storage_save(sb_app_t *app) {
    if (app == NULL || app->hal == NULL || app->hal->storage_write == NULL) {
        return false;
    }

    memset(&s_blob, 0, sizeof(s_blob));
    s_blob.magic      = SB_STORAGE_MAGIC;
    s_blob.version    = SB_STORAGE_VERSION;
    s_blob.size       = (uint32_t)sizeof(s_blob);
    s_blob.save_count = app->save_count + 1U;
    s_blob.power_cfg  = app->power.cfg;
    for (uint8_t i = 0; i < SB_NUM_INPUTS; i++) {
        s_blob.input_cfg[i] = app->inputs.cfg[i];
        s_blob.input_cfg[i].name[SB_NAME_LEN - 1] = '\0';
    }
    for (uint8_t i = 0; i < SB_NUM_OUTPUTS; i++) {
        s_blob.output_cfg[i] = app->outputs.cfg[i];
        s_blob.output_cfg[i].name[SB_NAME_LEN - 1] = '\0';
    }
    s_blob.rule_count = (uint32_t)((app->rules.count > SB_MAX_RULES) ? SB_MAX_RULES : app->rules.count);
    for (size_t i = 0; i < s_blob.rule_count; i++) {
        s_blob.rules[i] = app->rules.rules[i];
    }
    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        s_blob.rgb_cfg[z] = app->rgb.cfg[z];
    }
    s_blob.can_profile = app->can.profile;
    s_blob.wifi_cfg    = app->wifi_cfg;
    s_blob.wifi_cfg.ap_ssid[sizeof(s_blob.wifi_cfg.ap_ssid) - 1] = '\0';
    s_blob.wifi_cfg.ap_pass[sizeof(s_blob.wifi_cfg.ap_pass) - 1] = '\0';

    s_blob.crc32 = 0;
    s_blob.crc32 = sb_storage_crc32(&s_blob, sizeof(s_blob));

    if (!app->hal->storage_write(app->hal->ctx, &s_blob, sizeof(s_blob))) {
        return false;
    }

    app->save_count   = s_blob.save_count;
    app->config_dirty = false;
    return true;
}

bool sb_storage_load(sb_app_t *app) {
    if (app == NULL || app->hal == NULL || app->hal->storage_read == NULL) {
        return false;
    }

    memset(&s_blob, 0, sizeof(s_blob));
    size_t got = 0;
    if (!app->hal->storage_read(app->hal->ctx, &s_blob, sizeof(s_blob), &got) ||
        got != sizeof(s_blob)) {
        return false;
    }
    if (s_blob.magic != SB_STORAGE_MAGIC || s_blob.version != SB_STORAGE_VERSION ||
        s_blob.size != sizeof(s_blob)) {
        return false;
    }

    uint32_t expected_crc = s_blob.crc32;
    s_blob.crc32 = 0;
    if (sb_storage_crc32(&s_blob, sizeof(s_blob)) != expected_crc) {
        return false;
    }
    if (s_blob.rule_count > SB_MAX_RULES) {
        return false;
    }

    sb_power_set_cfg(&app->power, &s_blob.power_cfg);

    for (uint8_t i = 0; i < SB_NUM_INPUTS; i++) {
        sb_input_cfg_t ic = s_blob.input_cfg[i];
        if (ic.polarity > SB_ACTIVE_ANY_HIGH) {
            ic.polarity = SB_ACTIVE_GND;
        }
        ic.name[SB_NAME_LEN - 1] = '\0';
        sb_inputs_set_cfg(&app->inputs, i, &ic);
    }

    for (uint8_t i = 0; i < SB_NUM_OUTPUTS; i++) {
        sb_output_cfg_t oc = s_blob.output_cfg[i];
        if (oc.priority > 3) {
            oc.priority = 3;
        }
        oc.name[SB_NAME_LEN - 1] = '\0';
        sb_outputs_set_cfg(&app->outputs, i, &oc);
    }

    sb_rules_init(&app->rules);
    for (uint32_t i = 0; i < s_blob.rule_count; i++) {
        sb_rule_t r = s_blob.rules[i];
        if (r.primary == SB_TRIG_NONE || r.primary > SB_TRIG_IGN_ON) {
            r.primary = SB_TRIG_NONE;
            r.enabled = false;
        }
        if (r.interlock > SB_TRIG_IGN_ON)    r.interlock = SB_TRIG_NONE;
        if (r.primary_ch >= SB_NUM_INPUTS)   r.primary_ch = 0;
        if (r.interlock_ch >= SB_NUM_INPUTS) r.interlock_ch = 0;
        if (r.out_ch >= SB_NUM_OUTPUTS)      r.out_ch = 0;
        sb_rules_set(&app->rules, i, &r);
    }

    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        sb_rgb_zone_cfg_t rc = s_blob.rgb_cfg[z];
        if (rc.mode > SB_RGB_ROCK_LIGHT) {
            rc.mode = SB_RGB_OFF;
        }
        sb_rgb_set_zone_cfg(&app->rgb, z, &rc);
    }

    sb_can_jk_profile_t cp = s_blob.can_profile;
    if (cp.bus_timeout_ms < 200U || cp.bus_timeout_ms > 30000U) {
        cp.bus_timeout_ms = 1500U;
    }
    sanitize_bit_sig(&cp.sig_ign_run);
    sanitize_bit_sig(&cp.sig_ign_acc);
    sanitize_bit_sig(&cp.sig_high_beam);
    sanitize_bit_sig(&cp.sig_reverse);
    sanitize_bit_sig(&cp.sig_park_brake);
    sanitize_bit_sig(&cp.sig_door_driver);
    sanitize_bit_sig(&cp.sig_door_pass);
    sanitize_bit_sig(&cp.sig_door_rl);
    sanitize_bit_sig(&cp.sig_door_rr);
    sanitize_bit_sig(&cp.sig_door_tailgate);
    cp.dimmer_id &= 0x1FFFFFFFU;
    if (cp.dimmer_byte_idx >= SB_CAN_DATA_LEN) cp.dimmer_byte_idx = 2;
    if (cp.dimmer_max_raw == 0)                cp.dimmer_max_raw = 200;
    app->can.profile = cp;

    app->wifi_cfg = s_blob.wifi_cfg;
    app->wifi_cfg.ap_ssid[sizeof(app->wifi_cfg.ap_ssid) - 1] = '\0';
    app->wifi_cfg.ap_pass[sizeof(app->wifi_cfg.ap_pass) - 1] = '\0';
    if (app->wifi_cfg.ble_passkey > 999999U) {
        app->wifi_cfg.ble_passkey = 123456U;
    }
    if (app->wifi_cfg.ap_ssid[0] == '\0') {
        wifi_default_cfg(&app->wifi_cfg);
    }

    app->save_count   = s_blob.save_count;
    app->config_dirty = false;
    return true;
}

bool sb_storage_factory_reset(sb_app_t *app, bool load_jk_defaults) {
    if (app == NULL) {
        return false;
    }
    if (app->hal != NULL && app->hal->storage_erase != NULL) {
        app->hal->storage_erase(app->hal->ctx);
    }

    sb_power_cfg_t pwr_cfg;
    sb_power_default_cfg(&pwr_cfg);
    sb_power_set_cfg(&app->power, &pwr_cfg);

    sb_inputs_init(&app->inputs);
    sb_outputs_init(&app->outputs);
    sb_rules_init(&app->rules);
    sb_rgb_init(&app->rgb);
    sb_can_jk_default_profile(&app->can.profile);
    wifi_default_cfg(&app->wifi_cfg);

    if (load_jk_defaults) {
        sb_rules_load_jk_defaults(&app->rules, &app->inputs, &app->outputs);
    }

    app->save_count   = 0;
    app->config_dirty = false;
    return true;
}
