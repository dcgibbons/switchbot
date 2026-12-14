#pragma once

#include <stddef.h>
#include <stdint.h>
#include "sb_can_jk.h"
#include "sb_inputs.h"
#include "sb_outputs.h"
#include "sb_types.h"

typedef struct {
    sb_rule_t rules[SB_MAX_RULES];
    size_t    count;
} sb_rules_ctx_t;

void sb_rules_init(sb_rules_ctx_t *ctx);
void sb_rules_load_jk_defaults(sb_rules_ctx_t *ctx, sb_inputs_ctx_t *inputs, sb_outputs_ctx_t *outputs);
bool sb_rules_set(sb_rules_ctx_t *ctx, size_t idx, const sb_rule_t *rule);
bool sb_rules_append(sb_rules_ctx_t *ctx, const sb_rule_t *rule, size_t *out_idx);
bool sb_rules_delete(sb_rules_ctx_t *ctx, size_t idx);
void sb_rules_evaluate(const sb_rules_ctx_t *ctx,
                       const sb_inputs_ctx_t *inputs,
                       const sb_can_state_t *can,
                       bool ign_on,
                       sb_outputs_ctx_t *outputs);
