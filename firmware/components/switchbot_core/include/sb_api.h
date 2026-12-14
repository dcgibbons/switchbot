#pragma once

#include <stdbool.h>
#include <stddef.h>
#include "sb_app.h"

size_t sb_api_status_json(const sb_app_t *app, bool sim_mode, bool sleep_entered,
                          char *buf, size_t cap);
size_t sb_api_rules_json(const sb_app_t *app, char *buf, size_t cap);
size_t sb_api_can_log_json(const sb_app_t *app, char *buf, size_t cap);
size_t sb_api_ble_status_json(const sb_app_t *app, char *buf, size_t cap);
size_t sb_api_ble_rules_summary_json(const sb_app_t *app, char *buf, size_t cap);

bool sb_api_handle_output_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_input_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_rgb_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_power_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_rule_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_can_profile_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_wifi_cmd(sb_app_t *app, const char *json);
bool sb_api_handle_ble_cmd(sb_app_t *app, const char *json);

/* Tiny zero-alloc JSON helpers also reusable by sim_web */
bool sb_json_get_int(const char *json, const char *key, int *out);
bool sb_json_get_bool(const char *json, const char *key, bool *out);
bool sb_json_get_str(const char *json, const char *key, char *out, size_t cap);
