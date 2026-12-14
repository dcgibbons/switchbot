#include "ble_gatt_esp32.h"
#include "wifi_ap_esp32.h"
#include "sb_api.h"

#include <string.h>
#include "esp_log.h"
#include "host/ble_hs.h"
#include "host/ble_store.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

static const char *TAG = "sb_ble";

static sb_app_t         *s_app = NULL;
static SemaphoreHandle_t s_mutex = NULL;
static volatile bool     s_ble_running = false;
static volatile bool     s_shutting_down = false;
static volatile uint32_t s_cached_passkey = 123456U;
static uint8_t           s_own_addr_type = 0;
static uint16_t          s_conn_handle = BLE_HS_CONN_HANDLE_NONE;
static uint16_t          s_telem_val_handle = 0;
static bool              s_notify_en = false;
static char              s_ble_read_json[512];
static char              s_ble_notify_json[512];

void ble_store_config_init(void);

/* Custom SwitchBot v1.0 Rev C GATT UUIDs (LSB-first: e0a50001..4-6d8c-4c3b-9e6a-5a7b4f10c300) */
static const ble_uuid128_t s_svc_uuid = BLE_UUID128_INIT(
    0x00, 0xc3, 0x10, 0x4f, 0x7b, 0x5a, 0x6a, 0x9e,
    0x3b, 0x4c, 0x8c, 0x6d, 0x01, 0x00, 0xa5, 0xe0);

static const ble_uuid128_t s_chr_telem_uuid = BLE_UUID128_INIT(
    0x00, 0xc3, 0x10, 0x4f, 0x7b, 0x5a, 0x6a, 0x9e,
    0x3b, 0x4c, 0x8c, 0x6d, 0x02, 0x00, 0xa5, 0xe0);

static const ble_uuid128_t s_chr_rules_uuid = BLE_UUID128_INIT(
    0x00, 0xc3, 0x10, 0x4f, 0x7b, 0x5a, 0x6a, 0x9e,
    0x3b, 0x4c, 0x8c, 0x6d, 0x03, 0x00, 0xa5, 0xe0);

static const ble_uuid128_t s_chr_cmd_uuid = BLE_UUID128_INIT(
    0x00, 0xc3, 0x10, 0x4f, 0x7b, 0x5a, 0x6a, 0x9e,
    0x3b, 0x4c, 0x8c, 0x6d, 0x04, 0x00, 0xa5, 0xe0);

static void ble_advertise(void);

static bool peer_is_authenticated(uint16_t conn_handle) {
    struct ble_gap_conn_desc desc;
    if (ble_gap_conn_find(conn_handle, &desc) != 0) {
        return false;
    }
    return desc.sec_state.encrypted && desc.sec_state.authenticated;
}

static int gatt_chr_access_cb(uint16_t conn_handle, uint16_t attr_handle,
                              struct ble_gatt_access_ctxt *ctxt, void *arg) {
    (void)attr_handle;
    int kind = (int)(intptr_t)arg;

    if (s_shutting_down || s_app == NULL || s_mutex == NULL) {
        return BLE_ATT_ERR_UNLIKELY;
    }
    if (!peer_is_authenticated(conn_handle)) {
        return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    }

    if (kind == 1 && ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        if (xSemaphoreTake(s_mutex, pdMS_TO_TICKS(100)) != pdTRUE) {
            return BLE_ATT_ERR_UNLIKELY;
        }
        size_t n = sb_api_ble_status_json(s_app, s_ble_read_json, sizeof(s_ble_read_json));
        xSemaphoreGive(s_mutex);
        int rc = os_mbuf_append(ctxt->om, s_ble_read_json, (uint16_t)n);
        return (rc == 0) ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
    }

    if (kind == 2 && ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        if (xSemaphoreTake(s_mutex, pdMS_TO_TICKS(100)) != pdTRUE) {
            return BLE_ATT_ERR_UNLIKELY;
        }
        size_t n = sb_api_ble_rules_summary_json(s_app, s_ble_read_json, sizeof(s_ble_read_json));
        xSemaphoreGive(s_mutex);
        int rc = os_mbuf_append(ctxt->om, s_ble_read_json, (uint16_t)n);
        return (rc == 0) ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
    }

    if (kind == 3 && ctxt->op == BLE_GATT_ACCESS_OP_WRITE_CHR) {
        uint16_t len = OS_MBUF_PKTLEN(ctxt->om);
        char cmd[512];
        if (len == 0 || len >= sizeof(cmd)) {
            return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
        }
        uint16_t copied = 0;
        if (ble_hs_mbuf_to_flat(ctxt->om, cmd, sizeof(cmd) - 1, &copied) != 0) {
            return BLE_ATT_ERR_UNLIKELY;
        }
        cmd[copied] = '\0';

        char cmd_name[24] = {0};
        if (sb_json_get_str(cmd, "cmd", cmd_name, sizeof(cmd_name)) &&
            strcmp(cmd_name, "wifi_ap") == 0) {
            bool en = true;
            (void)sb_json_get_bool(cmd, "enable", &en);
            sb_wifi_ap_request(en);
            return 0;
        }

        if (xSemaphoreTake(s_mutex, pdMS_TO_TICKS(100)) != pdTRUE) {
            return BLE_ATT_ERR_UNLIKELY;
        }
        if (s_shutting_down) {
            xSemaphoreGive(s_mutex);
            return BLE_ATT_ERR_UNLIKELY;
        }
        bool ok = sb_api_handle_ble_cmd(s_app, cmd);
        if (ok) {
            s_cached_passkey = s_app->wifi_cfg.ble_passkey;
        }
        xSemaphoreGive(s_mutex);
        return ok ? 0 : BLE_ATT_ERR_UNLIKELY;
    }

    return BLE_ATT_ERR_UNLIKELY;
}

static const struct ble_gatt_svc_def s_gatt_svcs[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &s_svc_uuid.u,
        .characteristics = (struct ble_gatt_chr_def[]) {
            {
                .uuid       = &s_chr_telem_uuid.u,
                .access_cb  = gatt_chr_access_cb,
                .arg        = (void *)(intptr_t)1,
                .val_handle = &s_telem_val_handle,
                .flags      = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_READ_ENC |
                              BLE_GATT_CHR_F_READ_AUTHEN | BLE_GATT_CHR_F_NOTIFY,
            },
            {
                .uuid      = &s_chr_rules_uuid.u,
                .access_cb = gatt_chr_access_cb,
                .arg       = (void *)(intptr_t)2,
                .flags     = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_READ_ENC |
                             BLE_GATT_CHR_F_READ_AUTHEN,
            },
            {
                .uuid      = &s_chr_cmd_uuid.u,
                .access_cb = gatt_chr_access_cb,
                .arg       = (void *)(intptr_t)3,
                .flags     = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_ENC |
                             BLE_GATT_CHR_F_WRITE_AUTHEN,
            },
            { 0 }
        },
    },
    { 0 }
};

static int gap_event_cb(struct ble_gap_event *ev, void *arg) {
    (void)arg;
    switch (ev->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (ev->connect.status == 0) {
            s_conn_handle = ev->connect.conn_handle;
            ble_gap_security_initiate(s_conn_handle);
            ESP_LOGI(TAG, "BLE client connected (handle=%u)", (unsigned)s_conn_handle);
        } else if (s_ble_running) {
            ble_advertise();
        }
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        if (ev->disconnect.conn.conn_handle == s_conn_handle) {
            s_conn_handle = BLE_HS_CONN_HANDLE_NONE;
            s_notify_en   = false;
        }
        ESP_LOGI(TAG, "BLE client disconnected");
        if (s_ble_running) {
            ble_advertise();
        }
        break;
    case BLE_GAP_EVENT_PASSKEY_ACTION: {
        if (ev->passkey.params.action == BLE_SM_IOACT_DISP) {
            struct ble_sm_io pkey;
            memset(&pkey, 0, sizeof(pkey));
            pkey.action = BLE_SM_IOACT_DISP;
            uint32_t pk = s_cached_passkey;
            if (s_app && s_mutex && xSemaphoreTake(s_mutex, pdMS_TO_TICKS(100)) == pdTRUE) {
                pk = s_app->wifi_cfg.ble_passkey;
                s_cached_passkey = pk;
                xSemaphoreGive(s_mutex);
            }
            pkey.passkey = pk;
            ble_sm_inject_io(ev->passkey.conn_handle, &pkey);
        }
        break;
    }
    case BLE_GAP_EVENT_REPEAT_PAIRING: {
        struct ble_gap_conn_desc desc;
        if (ble_gap_conn_find(ev->repeat_pairing.conn_handle, &desc) == 0) {
            ble_store_util_delete_peer(&desc.peer_id_addr);
        }
        return BLE_GAP_REPEAT_PAIRING_RETRY;
    }
    case BLE_GAP_EVENT_SUBSCRIBE:
        if (ev->subscribe.conn_handle == s_conn_handle &&
            ev->subscribe.attr_handle == s_telem_val_handle) {
            s_notify_en = ev->subscribe.cur_notify != 0;
        }
        break;
    default:
        break;
    }
    return 0;
}

static void ble_advertise(void) {
    struct ble_hs_adv_fields fields;
    memset(&fields, 0, sizeof(fields));
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    const char *name = ble_svc_gap_device_name();
    fields.name = (const uint8_t *)name;
    fields.name_len = (uint8_t)strlen(name);
    fields.name_is_complete = 1;
    ble_gap_adv_set_fields(&fields);

    struct ble_gap_adv_params params;
    memset(&params, 0, sizeof(params));
    params.conn_mode = BLE_GAP_CONN_MODE_UND;
    params.disc_mode = BLE_GAP_DISC_MODE_GEN;
    ble_gap_adv_start(s_own_addr_type, NULL, BLE_HS_FOREVER, &params, gap_event_cb, NULL);
}

static void ble_on_sync(void) {
    if (ble_hs_id_infer_auto(0, &s_own_addr_type) == 0) {
        ble_advertise();
    }
}

static void nimble_host_task(void *param) {
    (void)param;
    nimble_port_run();
    nimble_port_freertos_deinit();
}

void sb_ble_gatt_begin_shutdown(void) {
    s_shutting_down = true;
}

void sb_ble_gatt_sync_passkey(uint32_t passkey) {
    s_cached_passkey = passkey;
}

void sb_ble_gatt_init(sb_app_t *app, SemaphoreHandle_t mutex) {
    if (s_ble_running || app == NULL) {
        return;
    }
    s_app            = app;
    s_mutex          = mutex;
    s_shutting_down  = false;
    s_cached_passkey = app->wifi_cfg.ble_passkey;

    ESP_ERROR_CHECK(nimble_port_init());
    ble_hs_cfg.sync_cb           = ble_on_sync;
    ble_hs_cfg.store_status_cb   = ble_store_util_status_rr;
    ble_hs_cfg.sm_io_cap         = BLE_SM_IO_CAP_DISP_ONLY;
    ble_hs_cfg.sm_bonding        = 1;
    ble_hs_cfg.sm_mitm           = 1;
    ble_hs_cfg.sm_sc             = 1;
    ble_hs_cfg.sm_our_key_dist   = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;

    ble_svc_gap_init();
    ble_svc_gatt_init();
    ble_svc_gap_device_name_set("SwitchBot-RevC");
    ble_gatts_count_cfg(s_gatt_svcs);
    ble_gatts_add_svcs(s_gatt_svcs);
    ble_store_config_init();

    s_ble_running = true;
    nimble_port_freertos_init(nimble_host_task);
    ESP_LOGI(TAG, "NimBLE GATT service started ('SwitchBot-RevC', MITM passkey pairing)");
}

void sb_ble_gatt_notify_status(void) {
    if (s_shutting_down || !s_ble_running || !s_notify_en || s_conn_handle == BLE_HS_CONN_HANDLE_NONE ||
        s_app == NULL || s_mutex == NULL || !peer_is_authenticated(s_conn_handle)) {
        return;
    }
    if (xSemaphoreTake(s_mutex, pdMS_TO_TICKS(10)) != pdTRUE) {
        return;
    }
    size_t n = sb_api_ble_status_json(s_app, s_ble_notify_json, sizeof(s_ble_notify_json));
    xSemaphoreGive(s_mutex);

    if (n > 0) {
        struct os_mbuf *om = ble_hs_mbuf_from_flat(s_ble_notify_json, (uint16_t)n);
        if (om != NULL) {
            ble_gatts_notify_custom(s_conn_handle, s_telem_val_handle, om);
        }
    }
}

void sb_ble_gatt_stop(void) {
    if (!s_ble_running) {
        return;
    }
    s_ble_running = false;
    s_notify_en   = false;
    s_conn_handle = BLE_HS_CONN_HANDLE_NONE;
    nimble_port_stop();
    nimble_port_deinit();
    ESP_LOGI(TAG, "NimBLE GATT stopped");
}
