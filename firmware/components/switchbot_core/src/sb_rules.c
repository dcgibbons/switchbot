#include "sb_rules.h"
#include <stdio.h>
#include <string.h>

void sb_rules_init(sb_rules_ctx_t *ctx) {
    memset(ctx, 0, sizeof(*ctx));
}

bool sb_rules_set(sb_rules_ctx_t *ctx, size_t idx, const sb_rule_t *rule) {
    if (ctx == NULL || idx >= SB_MAX_RULES || rule == NULL) {
        return false;
    }
    ctx->rules[idx] = *rule;
    if (idx + 1 > ctx->count) {
        ctx->count = idx + 1;
    }
    return true;
}

bool sb_rules_append(sb_rules_ctx_t *ctx, const sb_rule_t *rule, size_t *out_idx) {
    if (ctx == NULL || rule == NULL || ctx->count >= SB_MAX_RULES) {
        return false;
    }
    size_t idx = ctx->count;
    ctx->rules[idx] = *rule;
    ctx->count++;
    if (out_idx != NULL) {
        *out_idx = idx;
    }
    return true;
}

bool sb_rules_delete(sb_rules_ctx_t *ctx, size_t idx) {
    if (ctx == NULL || idx >= ctx->count) {
        return false;
    }
    for (size_t i = idx; i + 1 < ctx->count; i++) {
        ctx->rules[i] = ctx->rules[i + 1];
    }
    ctx->count--;
    memset(&ctx->rules[ctx->count], 0, sizeof(ctx->rules[ctx->count]));
    return true;
}

void sb_rules_load_jk_defaults(sb_rules_ctx_t *ctx, sb_inputs_ctx_t *inputs, sb_outputs_ctx_t *outputs) {
    static const char *const k_jk_out_names[SB_NUM_OUTPUTS] = {
        "Light Bar / Aux 1",
        "Spot Lights / Aux 2",
        "Rock Lights / Aux 3",
        "Air Comp / Aux 4",
        "Fridge (Camp)",
        "Aux 6",
        "Backup Lights",
        "High-Beam Bar",
        "Scene Floods",
        "Door Courtesy",
    };
    sb_rules_init(ctx);

    /* IN1..IN6: Alpine KAC-001 / dash toggles (GND-active) -> OUT1..OUT6 */
    for (uint8_t i = 0; i < 6; i++) {
        sb_input_cfg_t icfg = { .polarity = SB_ACTIVE_GND, .debounce_ms = 30, .hold_ms = 700 };
        snprintf(icfg.name, SB_NAME_LEN, "Switch %u", (unsigned)(i + 1));
        sb_inputs_set_cfg(inputs, i, &icfg);

        sb_output_cfg_t ocfg = {
            .enabled      = true,
            .camp_allowed = (i == 4), /* OUT5 (index 4): Camp/Fridge circuit stays alive in Camp Mode */
            .priority     = (uint8_t)((i == 4) ? 3 : 1),
        };
        snprintf(ocfg.name, SB_NAME_LEN, "%s", k_jk_out_names[i]);
        sb_outputs_set_cfg(outputs, i, &ocfg);

        sb_rule_t r = {
            .enabled     = true,
            .primary     = SB_TRIG_IN_TOGGLE,
            .primary_ch  = i,
            .interlock   = SB_TRIG_NONE,
            .require_ign = (i != 4),
            .out_ch      = i,
        };
        sb_rules_set(ctx, i, &r);
    }

    /* OUT7 (index 6): CAN-IHS Reverse gear -> Rear work/backup lights */
    sb_output_cfg_t out6 = { .enabled = true, .camp_allowed = false, .priority = 2 };
    snprintf(out6.name, SB_NAME_LEN, "%s", k_jk_out_names[6]);
    sb_outputs_set_cfg(outputs, 6, &out6);
    sb_rules_set(ctx, 6, &(sb_rule_t){
        .enabled     = true,
        .primary     = SB_TRIG_CAN_REVERSE,
        .interlock   = SB_TRIG_IGN_ON,
        .require_ign = true,
        .out_ch      = 6,
    });

    /* OUT8 (index 7): CAN-IHS High Beam + IN7 switch interlock -> Roof/Bumper Light Bar */
    sb_input_cfg_t in6 = { .polarity = SB_ACTIVE_GND, .debounce_ms = 30, .hold_ms = 700, .name = "Hi-Beam Arm" };
    sb_inputs_set_cfg(inputs, 6, &in6);
    sb_output_cfg_t out7 = { .enabled = true, .camp_allowed = false, .priority = 2 };
    snprintf(out7.name, SB_NAME_LEN, "%s", k_jk_out_names[7]);
    sb_outputs_set_cfg(outputs, 7, &out7);
    sb_rules_set(ctx, 7, &(sb_rule_t){
        .enabled      = true,
        .primary      = SB_TRIG_CAN_HIGH_BEAM,
        .interlock    = SB_TRIG_IN_TOGGLE,
        .interlock_ch = 6,
        .require_ign  = true,
        .out_ch       = 7,
    });

    /* OUT9 (index 8): IN8 momentary or toggle (12V active) -> Camp/Scene floodlights */
    sb_input_cfg_t in7 = { .polarity = SB_ACTIVE_12V, .debounce_ms = 30, .hold_ms = 700, .name = "Scene Switch" };
    sb_inputs_set_cfg(inputs, 7, &in7);
    sb_output_cfg_t out8 = { .enabled = true, .camp_allowed = true, .priority = 2 };
    snprintf(out8.name, SB_NAME_LEN, "%s", k_jk_out_names[8]);
    sb_outputs_set_cfg(outputs, 8, &out8);
    sb_rules_set(ctx, 8, &(sb_rule_t){
        .enabled     = true,
        .primary     = SB_TRIG_IN_TOGGLE,
        .primary_ch  = 7,
        .interlock   = SB_TRIG_NONE,
        .require_ign = false,
        .out_ch      = 8,
    });

    /* OUT10 (index 9): CAN-IHS Door-open courtesy relay (priority 0) */
    sb_output_cfg_t out9 = { .enabled = true, .camp_allowed = true, .priority = 0 };
    snprintf(out9.name, SB_NAME_LEN, "%s", k_jk_out_names[9]);
    sb_outputs_set_cfg(outputs, 9, &out9);
    sb_rules_set(ctx, 9, &(sb_rule_t){
        .enabled     = true,
        .primary     = SB_TRIG_CAN_ANY_DOOR,
        .interlock   = SB_TRIG_NONE,
        .require_ign = false,
        .out_ch      = 9,
    });
}

static bool eval_trigger(sb_trigger_kind_t kind, uint8_t ch,
                         const sb_inputs_ctx_t *inputs,
                         const sb_can_state_t *can,
                         bool ign_on) {
    switch (kind) {
    case SB_TRIG_NONE:           return true;
    case SB_TRIG_IN_ACTIVE:      return (ch < SB_NUM_INPUTS) ? inputs->ch[ch].active : false;
    case SB_TRIG_IN_TOGGLE:      return (ch < SB_NUM_INPUTS) ? inputs->ch[ch].toggle_state : false;
    case SB_TRIG_IN_HOLD:        return (ch < SB_NUM_INPUTS) ? inputs->ch[ch].hold_active : false;
    case SB_TRIG_CAN_REVERSE:    return can->reverse;
    case SB_TRIG_CAN_HIGH_BEAM:  return can->high_beam;
    case SB_TRIG_CAN_ANY_DOOR:   return can->any_door_open;
    case SB_TRIG_CAN_IGN_RUN:    return can->ign_run;
    case SB_TRIG_CAN_PARK_BRAKE: return can->park_brake;
    case SB_TRIG_IGN_ON:         return ign_on;
    }
    return false;
}

void sb_rules_evaluate(const sb_rules_ctx_t *ctx,
                       const sb_inputs_ctx_t *inputs,
                       const sb_can_state_t *can,
                       bool ign_on,
                       sb_outputs_ctx_t *outputs) {
    sb_outputs_clear_requests(outputs);

    for (size_t i = 0; i < ctx->count; i++) {
        const sb_rule_t *r = &ctx->rules[i];
        if (!r->enabled || r->primary == SB_TRIG_NONE || r->out_ch >= SB_NUM_OUTPUTS) {
            continue;
        }
        if (r->require_ign && !ign_on) {
            continue;
        }
        if (!eval_trigger(r->primary, r->primary_ch, inputs, can, ign_on)) {
            continue;
        }
        if (r->interlock != SB_TRIG_NONE &&
            !eval_trigger(r->interlock, r->interlock_ch, inputs, can, ign_on)) {
            continue;
        }

        sb_outputs_request_on(outputs, r->out_ch);
    }
}
