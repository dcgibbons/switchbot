#include "mock_hal.h"
#include "sb_app.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *pwr_name(sb_power_state_t s) {
    switch (s) {
    case SB_PWR_BOOT:       return "BOOT";
    case SB_PWR_ACTIVE:     return "ACTIVE";
    case SB_PWR_CAMP_MODE:  return "CAMP_MODE";
    case SB_PWR_SLEEP_PREP: return "SLEEP_PREP";
    case SB_PWR_DEEP_SLEEP: return "DEEP_SLEEP";
    }
    return "?";
}

static const char *lvl_name(sb_input_level_t l) {
    switch (l) {
    case SB_IN_OPEN:     return "OPEN";
    case SB_IN_GND:      return "GND";
    case SB_IN_HIGH_5V:  return "5V";
    case SB_IN_HIGH_12V: return "12V";
    }
    return "?";
}

static void print_status(const sb_app_t *app, const mock_hal_state_t *m) {
    sb_telemetry_t t;
    sb_app_get_telemetry(app, &t);
    printf("t=%ums state=%s vbatt=%umV ign=%d temp=%.1fC bias=%d can_en=%d bus=%d camp_rem=%ums sleep=%s\n",
           m->time_ms, pwr_name(t.power_state), t.vbatt_mv, t.ign_on,
           t.die_temp_c10 / 10.0, t.bias_enabled, t.can_enabled,
           t.can.bus_active, t.camp_remaining_ms, m->sleep_entered ? "YES" : "NO");
    printf("  IN : ");
    for (int i = 0; i < SB_NUM_INPUTS; i++) {
        printf("%d:%s(tog=%d) ", i + 1, lvl_name(t.in_level[i]), t.in_toggle[i]);
    }
    printf("\n  OUT: ");
    for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
        printf("%d:%s ", i + 1, t.out_on[i] ? "ON" : "OFF");
    }
    printf("\n  RGB: z0=(%u,%u,%u) z1=(%u,%u,%u)\n",
           m->rgb_pixels[0][0].r, m->rgb_pixels[0][0].g, m->rgb_pixels[0][0].b,
           m->rgb_pixels[1][0].r, m->rgb_pixels[1][0].g, m->rgb_pixels[1][0].b);
}

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_app_t app;
    sb_app_init(&app, &hal, true);
    sb_app_tick(&app);

    printf("SwitchBot Rev C Virtual Bench (type 'help' for commands)\n");
    char line[256];
    while (fgets(line, sizeof(line), stdin) != NULL) {
        char cmd[32] = {0};
        if (sscanf(line, "%31s", cmd) != 1 || cmd[0] == '#') {
            continue;
        }
        if (strcmp(cmd, "quit") == 0 || strcmp(cmd, "exit") == 0) {
            break;
        } else if (strcmp(cmd, "help") == 0) {
            printf("Commands: status | tick <ms> | vbatt <mV> | ign <0|1> | temp <C> | in <1..8> <open|gnd|5v|12v> | can <hex_id> <b0> <b1> <b2> | camp <min> | wake | quit\n");
        } else if (strcmp(cmd, "status") == 0) {
            print_status(&app, &m);
        } else if (strcmp(cmd, "tick") == 0) {
            unsigned ms = 10;
            sscanf(line, "%*s %u", &ms);
            for (unsigned t = 0; t < ms; t += 10) {
                mock_hal_advance_ms(&m, 10);
                sb_app_tick(&app);
            }
            print_status(&app, &m);
        } else if (strcmp(cmd, "vbatt") == 0) {
            unsigned mv = 12600;
            if (sscanf(line, "%*s %u", &mv) == 1) m.vbatt_mv = (uint16_t)mv;
        } else if (strcmp(cmd, "ign") == 0) {
            int on = 0;
            if (sscanf(line, "%*s %d", &on) == 1) m.ign_term_mv = on ? m.vbatt_mv : 0;
        } else if (strcmp(cmd, "temp") == 0) {
            double c = 25.0;
            if (sscanf(line, "%*s %lf", &c) == 1) m.die_temp_c10 = (int16_t)(c * 10.0);
        } else if (strcmp(cmd, "in") == 0) {
            int ch = 0; char val[16] = {0};
            if (sscanf(line, "%*s %d %15s", &ch, val) == 2 && ch >= 1 && ch <= 8) {
                if (strcmp(val, "gnd") == 0) mock_hal_set_input_level(&m, (uint8_t)(ch - 1), SB_IN_GND);
                else if (strcmp(val, "5v") == 0) mock_hal_set_input_level(&m, (uint8_t)(ch - 1), SB_IN_HIGH_5V);
                else if (strcmp(val, "12v") == 0) mock_hal_set_input_level(&m, (uint8_t)(ch - 1), SB_IN_HIGH_12V);
                else mock_hal_set_input_level(&m, (uint8_t)(ch - 1), SB_IN_OPEN);
            }
        } else if (strcmp(cmd, "can") == 0) {
            unsigned id = 0, b0 = 0, b1 = 0, b2 = 0, b3 = 0;
            int n = sscanf(line, "%*s %x %x %x %x %x", &id, &b0, &b1, &b2, &b3);
            if (n >= 2) {
                sb_can_frame_t f = { .id = id, .dlc = 4, .data = { (uint8_t)b0, (uint8_t)b1, (uint8_t)b2, (uint8_t)b3 } };
                mock_hal_push_can_rx(&m, &f);
            }
        } else if (strcmp(cmd, "camp") == 0) {
            unsigned mins = 60;
            if (sscanf(line, "%*s %u", &mins) == 1) {
                app.power.cfg.camp_mode_enabled = (mins > 0);
                app.power.cfg.camp_timeout_ms = mins * 60U * 1000U;
            }
        } else if (strcmp(cmd, "wake") == 0) {
            mock_hal_wake_reset(&m);
            m.ign_term_mv = m.vbatt_mv;
            sb_power_init(&app.power, &hal, &app.power.cfg);
            sb_app_tick(&app);
            print_status(&app, &m);
        } else {
            printf("Unknown command: %s\n", cmd);
        }
    }
    return 0;
}
