#include "sb_api.h"
#include "sb_storage.h"
#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *find_json_val(const char *json, const char *key) {
    if (json == NULL || key == NULL) {
        return NULL;
    }
    size_t klen = strlen(key);
    const char *p = json;
    while (*p != '\0') {
        if (*p == '"') {
            p++;
            const char *start = p;
            while (*p != '\0' && *p != '"') {
                if (*p == '\\' && p[1] != '\0') {
                    p += 2;
                    continue;
                }
                p++;
            }
            if (*p == '"' && (size_t)(p - start) == klen && strncmp(start, key, klen) == 0) {
                p++;
                while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') {
                    p++;
                }
                if (*p == ':') {
                    p++;
                    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') {
                        p++;
                    }
                    return p;
                }
            }
        }
        if (*p != '\0') {
            p++;
        }
    }
    return NULL;
}

bool sb_json_get_int(const char *json, const char *key, int *out) {
    const char *v = find_json_val(json, key);
    if (v == NULL || out == NULL) {
        return false;
    }
    if (*v != '-' && !isdigit((unsigned char)*v)) {
        return false;
    }
    char *end = NULL;
    long val = strtol(v, &end, 10);
    if (end == v) {
        return false;
    }
    *out = (int)val;
    return true;
}

bool sb_json_get_bool(const char *json, const char *key, bool *out) {
    const char *v = find_json_val(json, key);
    if (v == NULL || out == NULL) {
        return false;
    }
    if (strncmp(v, "true", 4) == 0) {
        *out = true;
        return true;
    }
    if (strncmp(v, "false", 5) == 0) {
        *out = false;
        return true;
    }
    int iv = 0;
    if (sb_json_get_int(json, key, &iv)) {
        *out = (iv != 0);
        return true;
    }
    return false;
}

bool sb_json_get_str(const char *json, const char *key, char *out, size_t cap) {
    const char *v = find_json_val(json, key);
    if (v == NULL || out == NULL || cap == 0 || *v != '"') {
        return false;
    }
    v++;
    size_t n = 0;
    while (*v != '\0' && *v != '"') {
        unsigned char c;
        if (*v == '\\' && v[1] != '\0') {
            v++;
            /* Strip escaped quotes/backslashes/control escapes so stored names stay clean ASCII */
            c = (unsigned char)*v++;
            if (c == '"' || c == '\\' || c == 'n' || c == 'r' || c == 't') {
                continue;
            }
        } else {
            c = (unsigned char)*v++;
        }
        if (c < 0x20U || c == 0x7FU || c == '"' || c == '\\') {
            continue;
        }
        if (n + 1 < cap) {
            out[n++] = (char)c;
        }
    }
    if (*v != '"') {
        return false;
    }
    out[n] = '\0';
    return true;
}

typedef struct {
    char  *buf;
    size_t cap;
    size_t pos;
} jbuf_t;

static void jfmt(jbuf_t *j, const char *fmt, ...) {
    if (j->pos >= j->cap) {
        return;
    }
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(j->buf + j->pos, j->cap - j->pos, fmt, ap);
    va_end(ap);
    if (n > 0) {
        size_t un = (size_t)n;
        j->pos = (j->pos + un < j->cap) ? (j->pos + un) : (j->cap - 1);
    }
}

static void jstr(jbuf_t *j, const char *s) {
    jfmt(j, "\"");
    if (s != NULL) {
        for (const unsigned char *p = (const unsigned char *)s; *p != '\0'; p++) {
            unsigned char c = *p;
            if (c == '"' || c == '\\') {
                jfmt(j, "\\%c", (char)c);
            } else if (c >= 0x20U && c != 0x7FU) {
                jfmt(j, "%c", (char)c);
            }
        }
    }
    jfmt(j, "\"");
}

static const char *pwr_str(sb_power_state_t s) {
    switch (s) {
    case SB_PWR_BOOT:       return "BOOT";
    case SB_PWR_ACTIVE:     return "ACTIVE";
    case SB_PWR_CAMP_MODE:  return "CAMP_MODE";
    case SB_PWR_SLEEP_PREP: return "SLEEP_PREP";
    case SB_PWR_DEEP_SLEEP: return "DEEP_SLEEP";
    }
    return "UNKNOWN";
}

static const char *therm_str(sb_thermal_state_t t) {
    switch (t) {
    case SB_THERMAL_OK:       return "OK";
    case SB_THERMAL_WARN:     return "WARN";
    case SB_THERMAL_SHED:     return "SHED";
    case SB_THERMAL_SHUTDOWN: return "SHUTDOWN";
    }
    return "UNKNOWN";
}

static const char *lvl_str(sb_input_level_t l) {
    switch (l) {
    case SB_IN_OPEN:     return "OPEN";
    case SB_IN_GND:      return "GND";
    case SB_IN_HIGH_5V:  return "5V";
    case SB_IN_HIGH_12V: return "12V";
    }
    return "OPEN";
}

static const char *pol_str(sb_input_polarity_t p) {
    switch (p) {
    case SB_ACTIVE_GND:      return "GND";
    case SB_ACTIVE_12V:      return "12V";
    case SB_ACTIVE_5V:       return "5V";
    case SB_ACTIVE_ANY_HIGH: return "ANY_HIGH";
    }
    return "GND";
}

static bool parse_polarity(const char *json, sb_input_polarity_t *out) {
    char s[16];
    if (sb_json_get_str(json, "polarity", s, sizeof(s))) {
        if (strcmp(s, "GND") == 0)      { *out = SB_ACTIVE_GND; return true; }
        if (strcmp(s, "12V") == 0)      { *out = SB_ACTIVE_12V; return true; }
        if (strcmp(s, "5V") == 0)       { *out = SB_ACTIVE_5V; return true; }
        if (strcmp(s, "ANY_HIGH") == 0) { *out = SB_ACTIVE_ANY_HIGH; return true; }
        return false;
    }
    int iv = 0;
    if (sb_json_get_int(json, "polarity", &iv) && iv >= SB_ACTIVE_GND && iv <= SB_ACTIVE_ANY_HIGH) {
        *out = (sb_input_polarity_t)iv;
        return true;
    }
    return false;
}

static const char *rgb_mode_str(sb_rgb_mode_t m) {
    switch (m) {
    case SB_RGB_OFF:           return "OFF";
    case SB_RGB_SOLID:         return "SOLID";
    case SB_RGB_COURTESY_FADE: return "COURTESY_FADE";
    case SB_RGB_DIMMER_LINKED: return "DIMMER_LINKED";
    case SB_RGB_ROCK_LIGHT:    return "ROCK_LIGHT";
    }
    return "OFF";
}

static const char *trig_str(sb_trigger_kind_t k) {
    switch (k) {
    case SB_TRIG_NONE:           return "NONE";
    case SB_TRIG_IN_ACTIVE:      return "IN_ACTIVE";
    case SB_TRIG_IN_TOGGLE:      return "IN_TOGGLE";
    case SB_TRIG_IN_HOLD:        return "IN_HOLD";
    case SB_TRIG_CAN_REVERSE:    return "CAN_REVERSE";
    case SB_TRIG_CAN_HIGH_BEAM:  return "CAN_HIGH_BEAM";
    case SB_TRIG_CAN_ANY_DOOR:   return "CAN_ANY_DOOR";
    case SB_TRIG_CAN_IGN_RUN:    return "CAN_IGN_RUN";
    case SB_TRIG_CAN_PARK_BRAKE: return "CAN_PARK_BRAKE";
    case SB_TRIG_IGN_ON:         return "IGN_ON";
    }
    return "NONE";
}

static bool parse_trigger(const char *json, const char *key, sb_trigger_kind_t *out, bool *present) {
    char s[24];
    if (sb_json_get_str(json, key, s, sizeof(s))) {
        *present = true;
        if (strcmp(s, "NONE") == 0)           { *out = SB_TRIG_NONE; return true; }
        if (strcmp(s, "IN_ACTIVE") == 0)      { *out = SB_TRIG_IN_ACTIVE; return true; }
        if (strcmp(s, "IN_TOGGLE") == 0)      { *out = SB_TRIG_IN_TOGGLE; return true; }
        if (strcmp(s, "IN_HOLD") == 0)        { *out = SB_TRIG_IN_HOLD; return true; }
        if (strcmp(s, "CAN_REVERSE") == 0)    { *out = SB_TRIG_CAN_REVERSE; return true; }
        if (strcmp(s, "CAN_HIGH_BEAM") == 0)  { *out = SB_TRIG_CAN_HIGH_BEAM; return true; }
        if (strcmp(s, "CAN_ANY_DOOR") == 0)   { *out = SB_TRIG_CAN_ANY_DOOR; return true; }
        if (strcmp(s, "CAN_IGN_RUN") == 0)    { *out = SB_TRIG_CAN_IGN_RUN; return true; }
        if (strcmp(s, "CAN_PARK_BRAKE") == 0) { *out = SB_TRIG_CAN_PARK_BRAKE; return true; }
        if (strcmp(s, "IGN_ON") == 0)         { *out = SB_TRIG_IGN_ON; return true; }
        return false;
    }
    int iv = 0;
    if (sb_json_get_int(json, key, &iv)) {
        *present = true;
        if (iv >= SB_TRIG_NONE && iv <= SB_TRIG_IGN_ON) {
            *out = (sb_trigger_kind_t)iv;
            return true;
        }
        return false;
    }
    *present = false;
    return true;
}

size_t sb_api_status_json(const sb_app_t *app, bool sim_mode, bool sleep_entered,
                          char *buf, size_t cap) {
    if (app == NULL || buf == NULL || cap == 0) {
        return 0;
    }
    jbuf_t j = { .buf = buf, .cap = cap, .pos = 0 };
    uint32_t uptime = app->hal->now_ms(app->hal->ctx);
    const sb_power_ctx_t *p = &app->power;
    const sb_can_state_t *c = &app->can.state;

    jfmt(&j, "{\"sim_mode\":%s,\"sleep_entered\":%s,\"uptime_ms\":%u,"
             "\"config_dirty\":%s,\"save_count\":%u,",
         sim_mode ? "true" : "false",
         sleep_entered ? "true" : "false",
         (unsigned)uptime,
         app->config_dirty ? "true" : "false",
         (unsigned)app->save_count);

    jfmt(&j, "\"wifi\":{\"ssid\":");
    jstr(&j, app->wifi_cfg.ap_ssid);
    jfmt(&j, ",\"idle_timeout_min\":%u,\"ap_on_boot\":%s,\"has_pass\":%s,\"ble_passkey\":%u},",
         (unsigned)app->wifi_cfg.idle_timeout_min,
         app->wifi_cfg.ap_on_boot ? "true" : "false",
         app->wifi_cfg.ap_pass[0] != '\0' ? "true" : "false",
         (unsigned)app->wifi_cfg.ble_passkey);

    jfmt(&j, "\"power\":{\"state\":\"%s\",\"thermal\":\"%s\",\"vbatt_mv\":%u,"
             "\"ign_on\":%s,\"lvc_tripped\":%s,\"bias_enabled\":%s,\"can_enabled\":%s,"
             "\"pwon_cleared\":%s,\"die_temp_c10\":%d,\"camp_enabled\":%s,"
             "\"camp_timeout_ms\":%u,\"camp_remaining_ms\":%u,\"lvc_cutoff_mv\":%u},",
         pwr_str(p->state), therm_str(p->thermal), (unsigned)p->vbatt_mv,
         p->ign_on ? "true" : "false",
         p->lvc_tripped ? "true" : "false",
         p->bias_enabled ? "true" : "false",
         p->can_enabled ? "true" : "false",
         p->tja1055_pwon_cleared ? "true" : "false",
         (int)p->die_temp_c10,
         p->cfg.camp_mode_enabled ? "true" : "false",
         (unsigned)p->cfg.camp_timeout_ms,
         (unsigned)p->camp_remaining_ms,
         (unsigned)p->cfg.lvc_cutoff_mv);

    jfmt(&j, "\"leds\":{\"pwr\":%s,\"can\":%s,\"hb\":%s},",
         p->bias_enabled ? "true" : "false",
         (p->bias_enabled && c->bus_active) ? "true" : "false",
         (p->bias_enabled && app->hb_led_on) ? "true" : "false");

    jfmt(&j, "\"inputs\":[");
    for (int i = 0; i < SB_NUM_INPUTS; i++) {
        const sb_input_ch_state_t *in = &app->inputs.ch[i];
        const sb_input_cfg_t *ic = &app->inputs.cfg[i];
        jfmt(&j, "%s{\"ch\":%d,\"name\":", i > 0 ? "," : "", i + 1);
        jstr(&j, ic->name);
        jfmt(&j, ",\"level\":\"%s\",\"mv\":%d,\"active\":%s,\"toggle\":%s,"
                 "\"polarity\":\"%s\",\"debounce_ms\":%u,\"hold_ms\":%u}",
             lvl_str(in->debounced_level),
             in->last_mv,
             in->active ? "true" : "false",
             in->toggle_state ? "true" : "false",
             pol_str(ic->polarity),
             (unsigned)ic->debounce_ms,
             (unsigned)ic->hold_ms);
    }
    jfmt(&j, "],");

    jfmt(&j, "\"outputs\":[");
    for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
        const sb_output_cfg_t *oc = &app->outputs.cfg[i];
        jfmt(&j, "%s{\"ch\":%d,\"name\":", i > 0 ? "," : "", i + 1);
        jstr(&j, oc->name);
        jfmt(&j, ",\"enabled\":%s,\"on\":%s,\"manual\":%s,\"camp_allowed\":%s,\"priority\":%u}",
             oc->enabled ? "true" : "false",
             app->outputs.applied_on[i] ? "true" : "false",
             app->outputs.manual_override[i] ? "true" : "false",
             oc->camp_allowed ? "true" : "false",
             (unsigned)oc->priority);
    }
    jfmt(&j, "],");

    jfmt(&j, "\"can\":{\"bus_active\":%s,\"rx_count\":%u,\"ign_run\":%s,\"ign_acc\":%s,"
             "\"high_beam\":%s,\"reverse\":%s,\"park_brake\":%s,"
             "\"doors\":{\"driver\":%s,\"passenger\":%s,\"rear_left\":%s,\"rear_right\":%s,\"tailgate\":%s},"
             "\"any_door\":%s,\"dimmer_pct\":%u},",
         c->bus_active ? "true" : "false",
         (unsigned)c->rx_count,
         c->ign_run ? "true" : "false",
         c->ign_acc ? "true" : "false",
         c->high_beam ? "true" : "false",
         c->reverse ? "true" : "false",
         c->park_brake ? "true" : "false",
         c->door_driver ? "true" : "false",
         c->door_passenger ? "true" : "false",
         c->door_rear_left ? "true" : "false",
         c->door_rear_right ? "true" : "false",
         c->door_tailgate ? "true" : "false",
         c->any_door_open ? "true" : "false",
         (unsigned)c->dimmer_pct);

    jfmt(&j, "\"rgb\":[");
    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        const sb_rgb_zone_cfg_t *rc = &app->rgb.cfg[z];
        sb_rgb_color_t live = app->rgb.pixels[z][0];
        jfmt(&j, "%s{\"zone\":%d,\"mode\":\"%s\",\"color\":[%u,%u,%u],\"led_count\":%u,\"brightness\":%u,\"camp_allowed\":%s,\"live_px\":[%u,%u,%u]}",
             z > 0 ? "," : "",
             z + 1,
             rgb_mode_str(rc->mode),
             (unsigned)rc->color.r, (unsigned)rc->color.g, (unsigned)rc->color.b,
             (unsigned)rc->led_count,
             (unsigned)rc->brightness,
             rc->camp_allowed ? "true" : "false",
             (unsigned)live.r, (unsigned)live.g, (unsigned)live.b);
    }
    jfmt(&j, "]}");
    return j.pos;
}

size_t sb_api_rules_json(const sb_app_t *app, char *buf, size_t cap) {
    if (app == NULL || buf == NULL || cap == 0) {
        return 0;
    }
    jbuf_t j = { .buf = buf, .cap = cap, .pos = 0 };
    jfmt(&j, "{\"rules\":[");
    for (size_t i = 0; i < app->rules.count; i++) {
        const sb_rule_t *r = &app->rules.rules[i];
        jfmt(&j, "%s{\"idx\":%u,\"enabled\":%s,\"primary\":\"%s\",\"primary_ch\":%u,"
                 "\"interlock\":\"%s\",\"interlock_ch\":%u,\"require_ign\":%s,"
                 "\"out_ch\":%u}",
             i > 0 ? "," : "",
             (unsigned)i,
             r->enabled ? "true" : "false",
             trig_str(r->primary), (unsigned)(r->primary_ch + 1),
             trig_str(r->interlock), (unsigned)(r->interlock_ch + 1),
             r->require_ign ? "true" : "false",
             (unsigned)(r->out_ch + 1));
    }
    jfmt(&j, "]}");
    return j.pos;
}

bool sb_api_handle_output_cmd(sb_app_t *app, const char *json) {
    int ch = 0;
    if (app == NULL || !sb_json_get_int(json, "ch", &ch) || ch < 1 || ch > SB_NUM_OUTPUTS) {
        return false;
    }
    uint8_t idx = (uint8_t)(ch - 1);

    bool ov = app->outputs.manual_override[idx];
    bool on = app->outputs.manual_on[idx];
    bool has_ov = sb_json_get_bool(json, "override", &ov);
    bool has_on = sb_json_get_bool(json, "on", &on);
    if (has_ov || has_on) {
        sb_app_set_manual_output(app, idx, ov, on);
    }

    bool camp_allowed = app->outputs.cfg[idx].camp_allowed;
    if (sb_json_get_bool(json, "camp_allowed", &camp_allowed)) {
        app->outputs.cfg[idx].camp_allowed = camp_allowed;
        app->config_dirty = true;
    }

    bool enabled = app->outputs.cfg[idx].enabled;
    if (sb_json_get_bool(json, "enabled", &enabled)) {
        app->outputs.cfg[idx].enabled = enabled;
        app->config_dirty = true;
    }

    int prio = 0;
    if (sb_json_get_int(json, "priority", &prio)) {
        if (prio < 0) prio = 0;
        if (prio > 3) prio = 3;
        app->outputs.cfg[idx].priority = (uint8_t)prio;
        app->config_dirty = true;
    }

    char name_buf[SB_NAME_LEN];
    if (sb_json_get_str(json, "name", name_buf, sizeof(name_buf)) && name_buf[0] != '\0') {
        snprintf(app->outputs.cfg[idx].name, SB_NAME_LEN, "%s", name_buf);
        app->config_dirty = true;
    }
    return true;
}

bool sb_api_handle_input_cmd(sb_app_t *app, const char *json) {
    int ch = 0;
    if (app == NULL || !sb_json_get_int(json, "ch", &ch) || ch < 1 || ch > SB_NUM_INPUTS) {
        return false;
    }
    uint8_t idx = (uint8_t)(ch - 1);
    sb_input_cfg_t cfg = app->inputs.cfg[idx];
    bool changed = false;

    sb_input_polarity_t pol = cfg.polarity;
    if (find_json_val(json, "polarity") != NULL) {
        if (!parse_polarity(json, &pol)) {
            return false;
        }
        cfg.polarity = pol;
        changed = true;
    }

    int deb = 0;
    if (sb_json_get_int(json, "debounce_ms", &deb)) {
        if (deb < 0) deb = 0;
        if (deb > 1000) deb = 1000;
        cfg.debounce_ms = (uint32_t)deb;
        changed = true;
    }

    int hold = 0;
    if (sb_json_get_int(json, "hold_ms", &hold)) {
        if (hold < 100) hold = 100;
        if (hold > 10000) hold = 10000;
        cfg.hold_ms = (uint32_t)hold;
        changed = true;
    }

    char name_buf[SB_NAME_LEN];
    if (sb_json_get_str(json, "name", name_buf, sizeof(name_buf)) && name_buf[0] != '\0') {
        snprintf(cfg.name, SB_NAME_LEN, "%s", name_buf);
        changed = true;
    }

    if (!changed) {
        return false;
    }
    sb_inputs_set_cfg(&app->inputs, idx, &cfg);
    app->config_dirty = true;
    return true;
}

bool sb_api_handle_rgb_cmd(sb_app_t *app, const char *json) {
    int zone = 0;
    if (app == NULL || !sb_json_get_int(json, "zone", &zone) || zone < 1 || zone > SB_NUM_RGB_ZONES) {
        return false;
    }
    int idx = zone - 1;
    sb_rgb_zone_cfg_t cfg = app->rgb.cfg[idx];

    int mode = 0;
    if (sb_json_get_int(json, "mode", &mode) && mode >= SB_RGB_OFF && mode <= SB_RGB_ROCK_LIGHT) {
        cfg.mode = (sb_rgb_mode_t)mode;
    }
    int r = 0, g = 0, b = 0, br = 0;
    if (sb_json_get_int(json, "r", &r)) cfg.color.r = (uint8_t)(r < 0 ? 0 : (r > 255 ? 255 : r));
    if (sb_json_get_int(json, "g", &g)) cfg.color.g = (uint8_t)(g < 0 ? 0 : (g > 255 ? 255 : g));
    if (sb_json_get_int(json, "b", &b)) cfg.color.b = (uint8_t)(b < 0 ? 0 : (b > 255 ? 255 : b));
    if (sb_json_get_int(json, "brightness", &br)) {
        cfg.brightness = (uint8_t)(br < 0 ? 0 : (br > 255 ? 255 : br));
    }
    bool camp = cfg.camp_allowed;
    if (sb_json_get_bool(json, "camp_allowed", &camp)) {
        cfg.camp_allowed = camp;
    }
    int lcnt = 0;
    if (sb_json_get_int(json, "led_count", &lcnt)) {
        if (lcnt < 1) lcnt = 1;
        if (lcnt > SB_MAX_RGB_LEDS) lcnt = SB_MAX_RGB_LEDS;
        cfg.led_count = (uint8_t)lcnt;
    }
    sb_rgb_set_zone_cfg(&app->rgb, idx, &cfg);
    app->config_dirty = true;
    return true;
}

bool sb_api_handle_power_cmd(sb_app_t *app, const char *json) {
    if (app == NULL || json == NULL) {
        return false;
    }
    bool changed = false;
    bool camp_en = app->power.cfg.camp_mode_enabled;
    if (sb_json_get_bool(json, "camp_enabled", &camp_en)) {
        app->power.cfg.camp_mode_enabled = camp_en;
        changed = true;
    }
    int mins = 0;
    if (sb_json_get_int(json, "camp_timeout_min", &mins) && mins >= 1 && mins <= 480) {
        app->power.cfg.camp_timeout_ms = (uint32_t)mins * 60U * 1000U;
        if (app->power.state == SB_PWR_CAMP_MODE) {
            uint32_t now = app->hal->now_ms(app->hal->ctx);
            app->power.camp_deadline_ms = now + app->power.cfg.camp_timeout_ms;
        }
        changed = true;
    }
    int lvc = 0;
    if (sb_json_get_int(json, "lvc_cutoff_mv", &lvc) && lvc >= 10500 && lvc <= 12400) {
        app->power.cfg.lvc_cutoff_mv = (uint16_t)lvc;
        changed = true;
    }
    if (changed) {
        app->config_dirty = true;
    }
    return changed;
}

bool sb_api_handle_rule_cmd(sb_app_t *app, const char *json) {
    if (app == NULL || json == NULL) {
        return false;
    }
    int idx = -1;
    bool has_idx = sb_json_get_int(json, "idx", &idx);
    if (has_idx && idx != -1 && (idx < 0 || (size_t)idx >= app->rules.count)) {
        return false;
    }

    if (idx >= 0) {
        bool del = false;
        if (sb_json_get_bool(json, "delete", &del) && del) {
            if (sb_rules_delete(&app->rules, (size_t)idx)) {
                app->config_dirty = true;
                return true;
            }
            return false;
        }
    }

    sb_rule_t r;
    if (idx >= 0) {
        r = app->rules.rules[idx];
    } else {
        memset(&r, 0, sizeof(r));
        r.enabled = true;
        r.primary = SB_TRIG_IN_TOGGLE;
    }

    bool en = r.enabled;
    if (sb_json_get_bool(json, "enabled", &en)) {
        r.enabled = en;
    }

    bool present = false;
    sb_trigger_kind_t trig = r.primary;
    if (!parse_trigger(json, "primary", &trig, &present)) {
        return false;
    }
    if (present) {
        if (trig == SB_TRIG_NONE) return false;
        r.primary = trig;
    }

    int pch = 0;
    if (sb_json_get_int(json, "primary_ch", &pch)) {
        if (pch < 1 || pch > SB_NUM_INPUTS) return false;
        r.primary_ch = (uint8_t)(pch - 1);
    }

    trig = r.interlock;
    if (!parse_trigger(json, "interlock", &trig, &present)) {
        return false;
    }
    if (present) r.interlock = trig;

    int ich = 0;
    if (sb_json_get_int(json, "interlock_ch", &ich)) {
        if (ich < 1 || ich > SB_NUM_INPUTS) return false;
        r.interlock_ch = (uint8_t)(ich - 1);
    }

    bool req_ign = r.require_ign;
    if (sb_json_get_bool(json, "require_ign", &req_ign)) {
        r.require_ign = req_ign;
    }

    int och = 0;
    if (sb_json_get_int(json, "out_ch", &och)) {
        if (och < 1 || och > SB_NUM_OUTPUTS) return false;
        r.out_ch = (uint8_t)(och - 1);
    }

    bool ok = (idx >= 0) ? sb_rules_set(&app->rules, (size_t)idx, &r)
                         : sb_rules_append(&app->rules, &r, NULL);
    if (ok) {
        app->config_dirty = true;
    }
    return ok;
}

static void write_bit_sig_json(jbuf_t *j, const char *name, const sb_can_bit_sig_t *s, bool comma) {
    jfmt(j, "%s\"%s\":{\"id\":\"0x%X\",\"byte_idx\":%u,\"mask\":\"0x%02X\",\"shift\":%u,\"invert\":%s}",
         comma ? "," : "",
         name,
         (unsigned)s->id,
         (unsigned)s->byte_idx,
         (unsigned)s->mask,
         (unsigned)s->shift,
         s->invert ? "true" : "false");
}

size_t sb_api_can_log_json(const sb_app_t *app, char *buf, size_t cap) {
    if (app == NULL || buf == NULL || cap == 0) {
        return 0;
    }
    jbuf_t j = { .buf = buf, .cap = cap, .pos = 0 };
    const sb_can_jk_ctx_t *c = &app->can;

    jfmt(&j, "{\"frames\":[");
    for (size_t i = 0; i < c->log_count; i++) {
        size_t pos = (c->log_head + SB_CAN_LOG_CAP - 1U - i) % SB_CAN_LOG_CAP;
        const sb_can_log_entry_t *e = &c->log[pos];
        char hex[SB_CAN_DATA_LEN * 3 + 1];
        size_t hp = 0;
        uint8_t dlc = (e->frame.dlc > SB_CAN_DATA_LEN) ? SB_CAN_DATA_LEN : e->frame.dlc;
        hex[0] = '\0';
        for (uint8_t k = 0; k < dlc; k++) {
            int wn = snprintf(hex + hp, sizeof(hex) - hp, "%s%02X", k > 0 ? " " : "", e->frame.data[k]);
            if (wn > 0) hp += (size_t)wn;
        }
        jfmt(&j, "%s{\"ts_ms\":%u,\"id\":\"0x%03X\",\"dlc\":%u,\"data\":\"%s\"}",
             i > 0 ? "," : "",
             (unsigned)e->ts_ms,
             (unsigned)e->frame.id,
             (unsigned)dlc,
             hex);
    }
    jfmt(&j, "],\"profile\":{\"bus_timeout_ms\":%u,", (unsigned)c->profile.bus_timeout_ms);
    write_bit_sig_json(&j, "ign_run",       &c->profile.sig_ign_run,       false);
    write_bit_sig_json(&j, "ign_acc",       &c->profile.sig_ign_acc,       true);
    write_bit_sig_json(&j, "high_beam",     &c->profile.sig_high_beam,     true);
    write_bit_sig_json(&j, "reverse",       &c->profile.sig_reverse,       true);
    write_bit_sig_json(&j, "park_brake",    &c->profile.sig_park_brake,    true);
    write_bit_sig_json(&j, "door_driver",   &c->profile.sig_door_driver,   true);
    write_bit_sig_json(&j, "door_pass",     &c->profile.sig_door_pass,     true);
    write_bit_sig_json(&j, "door_rl",       &c->profile.sig_door_rl,       true);
    write_bit_sig_json(&j, "door_rr",       &c->profile.sig_door_rr,       true);
    write_bit_sig_json(&j, "door_tailgate", &c->profile.sig_door_tailgate, true);
    jfmt(&j, ",\"dimmer\":{\"id\":\"0x%X\",\"byte_idx\":%u,\"max_raw\":%u}}}",
         (unsigned)c->profile.dimmer_id,
         (unsigned)c->profile.dimmer_byte_idx,
         (unsigned)c->profile.dimmer_max_raw);
    return j.pos;
}

static bool parse_u32_or_hex(const char *json, const char *key, uint32_t *out, bool *present) {
    char s[24];
    if (sb_json_get_str(json, key, s, sizeof(s))) {
        *present = true;
        if (s[0] == '\0') return false;
        char *end = NULL;
        unsigned long v = strtoul(s, &end, 0);
        if (end == s || *end != '\0') return false;
        *out = (uint32_t)v;
        return true;
    }
    int iv = 0;
    if (sb_json_get_int(json, key, &iv)) {
        *present = true;
        if (iv < 0) return false;
        *out = (uint32_t)iv;
        return true;
    }
    *present = false;
    return true;
}

static sb_can_bit_sig_t *find_profile_sig(sb_can_jk_profile_t *p, const char *name) {
    if (strcmp(name, "ign_run") == 0)       return &p->sig_ign_run;
    if (strcmp(name, "ign_acc") == 0)       return &p->sig_ign_acc;
    if (strcmp(name, "high_beam") == 0)     return &p->sig_high_beam;
    if (strcmp(name, "reverse") == 0)       return &p->sig_reverse;
    if (strcmp(name, "park_brake") == 0)    return &p->sig_park_brake;
    if (strcmp(name, "door_driver") == 0)   return &p->sig_door_driver;
    if (strcmp(name, "door_pass") == 0)     return &p->sig_door_pass;
    if (strcmp(name, "door_rl") == 0)       return &p->sig_door_rl;
    if (strcmp(name, "door_rr") == 0)       return &p->sig_door_rr;
    if (strcmp(name, "door_tailgate") == 0) return &p->sig_door_tailgate;
    return NULL;
}

bool sb_api_handle_can_profile_cmd(sb_app_t *app, const char *json) {
    if (app == NULL || json == NULL) {
        return false;
    }
    sb_can_jk_profile_t next = app->can.profile;
    bool changed = false;

    int tmo = 0;
    if (sb_json_get_int(json, "bus_timeout_ms", &tmo)) {
        if (tmo < 200 || tmo > 30000) return false;
        next.bus_timeout_ms = (uint32_t)tmo;
        changed = true;
    }

    char sig_name[24] = {0};
    if (sb_json_get_str(json, "sig", sig_name, sizeof(sig_name))) {
        uint32_t id = 0;
        bool has_id = false;
        if (!parse_u32_or_hex(json, "id", &id, &has_id)) return false;

        if (strcmp(sig_name, "dimmer") == 0) {
            if (has_id) next.dimmer_id = id & 0x1FFFFFFFU;
            int bi = 0;
            if (sb_json_get_int(json, "byte_idx", &bi)) {
                if (bi < 0 || bi > 7) return false;
                next.dimmer_byte_idx = (uint8_t)bi;
            }
            int mr = 0;
            if (sb_json_get_int(json, "max_raw", &mr)) {
                if (mr < 1 || mr > 255) return false;
                next.dimmer_max_raw = (uint8_t)mr;
            }
            changed = true;
        } else {
            sb_can_bit_sig_t *s = find_profile_sig(&next, sig_name);
            if (s == NULL) return false;
            if (has_id) s->id = id & 0x1FFFFFFFU;
            int bi = 0;
            if (sb_json_get_int(json, "byte_idx", &bi)) {
                if (bi < 0 || bi > 7) return false;
                s->byte_idx = (uint8_t)bi;
            }
            uint32_t msk = 0;
            bool has_msk = false;
            if (!parse_u32_or_hex(json, "mask", &msk, &has_msk)) return false;
            if (has_msk) s->mask = (uint8_t)(msk & 0xFFU);
            int sh = 0;
            if (sb_json_get_int(json, "shift", &sh)) {
                if (sh < 0 || sh > 7) return false;
                s->shift = (uint8_t)sh;
            }
            bool inv = s->invert;
            if (sb_json_get_bool(json, "invert", &inv)) {
                s->invert = inv;
            }
            changed = true;
        }
    }

    if (changed) {
        app->can.profile = next;
        app->config_dirty = true;
    }
    return changed;
}

static bool raw_json_str_has_forbidden(const char *json, const char *key) {
    const char *v = find_json_val(json, key);
    if (v == NULL || *v != '"') return false;
    v++;
    while (*v != '\0' && *v != '"') {
        unsigned char c = (unsigned char)*v;
        if (c == '\\' || c < 0x20U || c == 0x7FU) {
            return true;
        }
        v++;
    }
    return *v != '"';
}

bool sb_api_handle_wifi_cmd(sb_app_t *app, const char *json) {
    if (app == NULL || json == NULL) {
        return false;
    }
    sb_wifi_cfg_t next = app->wifi_cfg;
    bool changed = false;

    char buf[32];
    if (sb_json_get_str(json, "ap_ssid", buf, sizeof(buf))) {
        if (buf[0] == '\0') return false;
        snprintf(next.ap_ssid, sizeof(next.ap_ssid), "%s", buf);
        changed = true;
    }
    if (find_json_val(json, "ap_pass") != NULL) {
        if (raw_json_str_has_forbidden(json, "ap_pass")) return false;
        if (!sb_json_get_str(json, "ap_pass", buf, sizeof(buf))) return false;
        size_t plen = strlen(buf);
        if (plen > 0 && plen < 8) return false;
        snprintf(next.ap_pass, sizeof(next.ap_pass), "%s", buf);
        changed = true;
    }
    int idle = 0;
    if (sb_json_get_int(json, "idle_timeout_min", &idle)) {
        if (idle < 0 || idle > 120) return false;
        next.idle_timeout_min = (uint16_t)idle;
        changed = true;
    }
    bool on_boot = next.ap_on_boot;
    if (sb_json_get_bool(json, "ap_on_boot", &on_boot)) {
        next.ap_on_boot = on_boot;
        changed = true;
    }
    int pk = 0;
    if (sb_json_get_int(json, "ble_passkey", &pk)) {
        if (pk < 0 || pk > 999999) return false;
        next.ble_passkey = (uint32_t)pk;
        changed = true;
    }

    if (!changed) {
        return false;
    }
    app->wifi_cfg = next;
    app->config_dirty = true;
    return true;
}

size_t sb_api_ble_status_json(const sb_app_t *app, char *buf, size_t cap) {
    if (app == NULL || buf == NULL || cap == 0) {
        return 0;
    }
    uint16_t out_mask = 0;
    uint8_t  in_mask  = 0;
    uint8_t  tog_mask = 0;
    for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
        if (app->outputs.applied_on[i]) out_mask |= (uint16_t)(1U << i);
    }
    for (int i = 0; i < SB_NUM_INPUTS; i++) {
        if (app->inputs.ch[i].active)       in_mask  |= (uint8_t)(1U << i);
        if (app->inputs.ch[i].toggle_state) tog_mask |= (uint8_t)(1U << i);
    }
    uint8_t doors = (uint8_t)((app->can.state.door_driver ? 1 : 0) |
                              (app->can.state.door_passenger ? 2 : 0) |
                              (app->can.state.door_rear_left ? 4 : 0) |
                              (app->can.state.door_rear_right ? 8 : 0) |
                              (app->can.state.door_tailgate ? 16 : 0));
    jbuf_t j = { .buf = buf, .cap = cap, .pos = 0 };
    jfmt(&j, "{\"pwr\":\"%s\",\"therm\":\"%s\",\"vbatt_mv\":%u,\"ign\":%s,\"lvc\":%s,"
             "\"temp_c10\":%d,\"out_mask\":%u,\"in_mask\":%u,\"tog_mask\":%u,"
             "\"bus\":%s,\"doors\":%u,\"dirty\":%s,\"saves\":%u}",
         pwr_str(app->power.state),
         therm_str(app->power.thermal),
         (unsigned)app->power.vbatt_mv,
         app->power.ign_on ? "true" : "false",
         app->power.lvc_tripped ? "true" : "false",
         (int)app->power.die_temp_c10,
         (unsigned)out_mask,
         (unsigned)in_mask,
         (unsigned)tog_mask,
         app->can.state.bus_active ? "true" : "false",
         (unsigned)doors,
         app->config_dirty ? "true" : "false",
         (unsigned)app->save_count);
    return j.pos;
}

size_t sb_api_ble_rules_summary_json(const sb_app_t *app, char *buf, size_t cap) {
    if (app == NULL || buf == NULL || cap < 32) {
        return 0;
    }
    jbuf_t j = { .buf = buf, .cap = cap, .pos = 0 };
    jfmt(&j, "{\"cnt\":%u,\"r\":[", (unsigned)app->rules.count);
    bool trunc = false;
    for (size_t i = 0; i < app->rules.count; i++) {
        const sb_rule_t *r = &app->rules.rules[i];
        char item[36];
        int ilen = snprintf(item, sizeof(item), "%s[%u,%d,%u,%u,%u,%u,%d,%u]",
                            i > 0 ? "," : "",
                            (unsigned)i,
                            r->enabled ? 1 : 0,
                            (unsigned)r->primary,
                            (unsigned)(r->primary_ch + 1),
                            (unsigned)r->interlock,
                            (unsigned)(r->interlock_ch + 1),
                            r->require_ign ? 1 : 0,
                            (unsigned)(r->out_ch + 1));
        if (ilen <= 0 || j.pos + (size_t)ilen + 16U >= cap) {
            trunc = true;
            break;
        }
        jfmt(&j, "%s", item);
    }
    jfmt(&j, "],\"trunc\":%s}", trunc ? "true" : "false");
    return j.pos;
}

bool sb_api_handle_ble_cmd(sb_app_t *app, const char *json) {
    char cmd[24];
    if (app == NULL || !sb_json_get_str(json, "cmd", cmd, sizeof(cmd))) {
        return false;
    }
    if (strcmp(cmd, "output") == 0)        return sb_api_handle_output_cmd(app, json);
    if (strcmp(cmd, "input") == 0)         return sb_api_handle_input_cmd(app, json);
    if (strcmp(cmd, "rgb") == 0)           return sb_api_handle_rgb_cmd(app, json);
    if (strcmp(cmd, "power") == 0)         return sb_api_handle_power_cmd(app, json);
    if (strcmp(cmd, "rule") == 0)          return sb_api_handle_rule_cmd(app, json);
    if (strcmp(cmd, "can_profile") == 0)   return sb_api_handle_can_profile_cmd(app, json);
    if (strcmp(cmd, "wifi") == 0)          return sb_api_handle_wifi_cmd(app, json);
    if (strcmp(cmd, "save") == 0)          return sb_storage_save(app);
    if (strcmp(cmd, "factory_reset") == 0) return sb_storage_factory_reset(app, true);
    return false;
}
