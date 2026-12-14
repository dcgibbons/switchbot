#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "sb_app.h"

#define SB_STORAGE_MAGIC   0x53424333U /* "SBC3" */
#define SB_STORAGE_VERSION 3U

typedef struct {
    uint32_t            magic;
    uint32_t            version;
    uint32_t            size;
    uint32_t            crc32;
    uint32_t            save_count;
    sb_power_cfg_t      power_cfg;
    sb_input_cfg_t      input_cfg[SB_NUM_INPUTS];
    sb_output_cfg_t     output_cfg[SB_NUM_OUTPUTS];
    uint32_t            rule_count;
    sb_rule_t           rules[SB_MAX_RULES];
    sb_rgb_zone_cfg_t   rgb_cfg[SB_NUM_RGB_ZONES];
    sb_can_jk_profile_t can_profile;
    sb_wifi_cfg_t       wifi_cfg;
} sb_persisted_cfg_t;

uint32_t sb_storage_crc32(const void *data, size_t len);
bool sb_storage_save(sb_app_t *app);
bool sb_storage_load(sb_app_t *app);
bool sb_storage_factory_reset(sb_app_t *app, bool load_jk_defaults);
