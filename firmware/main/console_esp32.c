#include "console_esp32.h"
#include "sb_storage.h"
#include "wifi_ap_esp32.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/task.h"

static sb_app_t         *s_app = NULL;
static SemaphoreHandle_t s_mutex = NULL;
static volatile bool     s_shutting_down = false;

void sb_console_begin_shutdown(void) {
    s_shutting_down = true;
}

static void print_help(void) {
    printf("SwitchBot USB-C Bench Console:\n"
           "  help                   - show commands\n"
           "  status                 - print VBATT, IGN, temp, power state, IN1-8, OUT1-10\n"
           "  can                    - dump recent CAN-IHS frames\n"
           "  out <1..10> <on|off|auto> - force output ON/OFF or return to Auto\n"
           "  ap <on|off>            - start or stop Wi-Fi SoftAP\n"
           "  save                   - commit config to NVS\n"
           "  reset                  - factory reset NVS to Jeep JK defaults\n");
}

static void handle_line(char *line) {
    if (s_shutting_down) {
        return;
    }
    char cmd[16] = {0};
    char arg1[16] = {0};
    char arg2[16] = {0};
    int n = sscanf(line, "%15s %15s %15s", cmd, arg1, arg2);
    if (n <= 0) {
        return;
    }

    if (strcmp(cmd, "help") == 0) {
        print_help();
    } else if (strcmp(cmd, "ap") == 0 && n >= 2) {
        if (strcmp(arg1, "on") == 0)       sb_wifi_ap_request(true);
        else if (strcmp(arg1, "off") == 0) sb_wifi_ap_request(false);
        else printf("Usage: ap <on|off>\n");
    } else if (xSemaphoreTake(s_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        if (s_shutting_down) {
            xSemaphoreGive(s_mutex);
            return;
        }
        if (strcmp(cmd, "status") == 0) {
            sb_telemetry_t t;
            sb_app_get_telemetry(s_app, &t);
            printf("state=%d vbatt=%umV ign=%d temp=%.1fC ap=%s dirty=%d saves=%u\n",
                   (int)t.power_state, (unsigned)t.vbatt_mv, t.ign_on,
                   t.die_temp_c10 / 10.0, sb_wifi_ap_is_running() ? "ON" : "OFF",
                   s_app->config_dirty, (unsigned)s_app->save_count);
            printf("  IN : ");
            for (int i = 0; i < SB_NUM_INPUTS; i++) {
                printf("%d:%s ", i + 1, t.in_active[i] ? "ACT" : "IDL");
            }
            printf("\n  OUT: ");
            for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
                printf("%d:%s ", i + 1, t.out_on[i] ? "ON" : "OFF");
            }
            printf("\n");
        } else if (strcmp(cmd, "can") == 0) {
            const sb_can_jk_ctx_t *c = &s_app->can;
            printf("CAN active=%d rx=%u frames=%u\n",
                   c->state.bus_active, (unsigned)c->state.rx_count, (unsigned)c->log_count);
            for (size_t i = 0; i < c->log_count; i++) {
                size_t pos = (c->log_head + SB_CAN_LOG_CAP - 1U - i) % SB_CAN_LOG_CAP;
                const sb_can_log_entry_t *e = &c->log[pos];
                printf("  [%u] 0x%03X (%u):", (unsigned)e->ts_ms, (unsigned)e->frame.id, (unsigned)e->frame.dlc);
                for (uint8_t k = 0; k < e->frame.dlc && k < SB_CAN_DATA_LEN; k++) {
                    printf(" %02X", e->frame.data[k]);
                }
                printf("\n");
            }
        } else if (strcmp(cmd, "out") == 0 && n == 3) {
            int ch = atoi(arg1);
            if (ch >= 1 && ch <= SB_NUM_OUTPUTS) {
                uint8_t idx = (uint8_t)(ch - 1);
                if (strcmp(arg2, "on") == 0)       sb_app_set_manual_output(s_app, idx, true, true);
                else if (strcmp(arg2, "off") == 0) sb_app_set_manual_output(s_app, idx, true, false);
                else if (strcmp(arg2, "auto") == 0) sb_app_set_manual_output(s_app, idx, false, false);
                else printf("Usage: out <1..10> <on|off|auto>\n");
            } else {
                printf("Channel must be 1..10\n");
            }
        } else if (strcmp(cmd, "save") == 0) {
            printf("save: %s\n", sb_storage_save(s_app) ? "OK" : "FAIL");
        } else if (strcmp(cmd, "reset") == 0) {
            printf("factory_reset: %s\n", sb_storage_factory_reset(s_app, true) ? "OK" : "FAIL");
        } else {
            printf("Unknown command '%s' (type 'help')\n", cmd);
        }
        xSemaphoreGive(s_mutex);
    } else {
        printf("Busy (mutex timeout)\n");
    }
}

static void console_task(void *arg) {
    (void)arg;
    char line[128];
    while (!s_shutting_down) {
        if (fgets(line, sizeof(line), stdin) != NULL) {
            handle_line(line);
        } else {
            clearerr(stdin);
            vTaskDelay(pdMS_TO_TICKS(50));
        }
    }
    vTaskDelete(NULL);
}

void sb_console_start(sb_app_t *app, SemaphoreHandle_t mutex) {
    if (s_app != NULL) {
        return;
    }
    s_shutting_down = false;
    s_app           = app;
    s_mutex         = mutex;
    xTaskCreate(console_task, "sb_console", 6144, NULL, 2, NULL);
}
