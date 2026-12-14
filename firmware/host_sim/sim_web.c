#include "mock_hal.h"
#include "sb_api.h"
#include "sb_app.h"
#include "sb_storage.h"

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    bool    can_heartbeat;
    bool    ign_run;
    bool    high_beam;
    bool    reverse;
    bool    door_driver;
    bool    door_pass;
    bool    door_tailgate;
    bool    park_brake;
    uint8_t dimmer_pct;
} sim_can_panel_t;

static volatile sig_atomic_t g_running = 1;
static void on_sig(int sig) { (void)sig; g_running = 0; }

static uint64_t host_monotonic_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000ULL + (uint64_t)(ts.tv_nsec / 1000000ULL);
}

static char *load_web_html(size_t *out_len) {
    const char *paths[] = {
        "firmware/web/index.html",
        "../web/index.html",
        "web/index.html",
        "../../web/index.html",
    };
    for (size_t i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
        FILE *f = fopen(paths[i], "rb");
        if (!f) continue;
        fseek(f, 0, SEEK_END);
        long sz = ftell(f);
        fseek(f, 0, SEEK_SET);
        if (sz > 0) {
            char *buf = malloc((size_t)sz + 1);
            if (buf && fread(buf, 1, (size_t)sz, f) == (size_t)sz) {
                buf[sz] = '\0';
                *out_len = (size_t)sz;
                fclose(f);
                return buf;
            }
            free(buf);
        }
        fclose(f);
    }
    return NULL;
}

static void push_sim_can_frames(mock_hal_state_t *m, const sim_can_panel_t *cp) {
    uint8_t ign_b = cp->ign_run ? 0x03 : 0x00;
    mock_hal_push_can_rx(m, &(sb_can_frame_t){ .id = 0x210, .dlc = 2, .data = { ign_b, 0x00 } });
    uint8_t hb_b = cp->high_beam ? 0x04 : 0x00;
    mock_hal_push_can_rx(m, &(sb_can_frame_t){ .id = 0x208, .dlc = 2, .data = { hb_b, 0x00 } });
    uint8_t rev_b = cp->reverse ? 0x10 : 0x00;
    mock_hal_push_can_rx(m, &(sb_can_frame_t){ .id = 0x214, .dlc = 2, .data = { rev_b, 0x00 } });
    uint8_t door_b = (uint8_t)((cp->door_driver ? 0x01 : 0) |
                               (cp->door_pass ? 0x02 : 0) |
                               (cp->door_tailgate ? 0x10 : 0));
    uint8_t pb_b = cp->park_brake ? 0x01 : 0x00;
    uint8_t dim_raw = (uint8_t)(((unsigned)cp->dimmer_pct * 200U) / 100U);
    mock_hal_push_can_rx(m, &(sb_can_frame_t){ .id = 0x2FA, .dlc = 4, .data = { door_b, pb_b, dim_raw, 0 } });
}

static sb_input_level_t active_level_for_polarity(sb_input_polarity_t pol) {
    switch (pol) {
    case SB_ACTIVE_GND:      return SB_IN_GND;
    case SB_ACTIVE_5V:       return SB_IN_HIGH_5V;
    case SB_ACTIVE_12V:
    case SB_ACTIVE_ANY_HIGH: return SB_IN_HIGH_12V;
    }
    return SB_IN_GND;
}

static void handle_sim_post(sb_app_t *app, mock_hal_state_t *m, sb_hal_t *hal,
                          sim_can_panel_t *cp, const char *body) {
    int iv = 0;
    bool bv = false;

    if (sb_json_get_bool(body, "wake", &bv) && bv) {
        mock_hal_wake_reset(m);
        m->ign_term_mv = m->vbatt_mv;
        cp->ign_run = true;
        cp->can_heartbeat = true;
        sb_power_init(&app->power, hal, &app->power.cfg);
        push_sim_can_frames(m, cp);
        sb_app_tick(app);
    }
    bool wake_can = false;
    if (sb_json_get_bool(body, "wake_can", &wake_can) && wake_can) {
        mock_hal_wake_reset(m);
        m->ign_term_mv = 0;
        cp->ign_run = false;
        cp->can_heartbeat = true;
        sb_power_init(&app->power, hal, &app->power.cfg);
        push_sim_can_frames(m, cp);
        sb_app_tick(app);
    }
    if (sb_json_get_int(body, "vbatt_mv", &iv)) {
        m->vbatt_mv = (uint16_t)(iv < 0 ? 0 : iv);
        if (m->ign_term_mv > 0) m->ign_term_mv = m->vbatt_mv;
    }
    if (sb_json_get_bool(body, "ign", &bv)) {
        m->ign_term_mv = bv ? m->vbatt_mv : 0;
        cp->ign_run = bv;
        cp->can_heartbeat = bv;
        if (bv && app->power.state != SB_PWR_DEEP_SLEEP) {
            push_sim_can_frames(m, cp);
        }
    }
    if (sb_json_get_int(body, "die_temp_c10", &iv)) {
        m->die_temp_c10 = (int16_t)iv;
    }

    int ch = 0, lvl = 0;
    if (sb_json_get_int(body, "in_ch", &ch) && ch >= 1 && ch <= 8 &&
        sb_json_get_int(body, "in_level", &lvl)) {
        uint8_t idx = (uint8_t)(ch - 1);
        size_t ticks = (app->inputs.cfg[idx].debounce_ms / 10U) + 3U;
        mock_hal_set_input_level(m, idx, (sb_input_level_t)lvl);
        for (size_t k = 0; k < ticks; k++) {
            mock_hal_advance_ms(m, 10);
            sb_app_tick(app);
        }
    }
    if (sb_json_get_int(body, "in_tap_ch", &ch) && ch >= 1 && ch <= 8) {
        uint8_t idx = (uint8_t)(ch - 1);
        sb_input_level_t act_lvl = active_level_for_polarity(app->inputs.cfg[idx].polarity);
        size_t ticks = (app->inputs.cfg[idx].debounce_ms / 10U) + 3U;
        mock_hal_set_input_level(m, idx, act_lvl);
        for (size_t k = 0; k < ticks; k++) {
            mock_hal_advance_ms(m, 10);
            sb_app_tick(app);
        }
        mock_hal_set_input_level(m, idx, SB_IN_OPEN);
        for (size_t k = 0; k < ticks; k++) {
            mock_hal_advance_ms(m, 10);
            sb_app_tick(app);
        }
    }

    bool can_dirty = false;
    bool explicit_hb = false;
    bool explicit_hb_val = false;
    if (sb_json_get_bool(body, "can_heartbeat", &bv)) {
        cp->can_heartbeat = bv;
        explicit_hb = true;
        explicit_hb_val = bv;
        can_dirty = true;
    }
    if (sb_json_get_bool(body, "can_high_beam", &bv))     { cp->high_beam = bv;     can_dirty = true; }
    if (sb_json_get_bool(body, "can_reverse", &bv))       { cp->reverse = bv;       can_dirty = true; }
    if (sb_json_get_bool(body, "can_door_driver", &bv))   { cp->door_driver = bv;   can_dirty = true; }
    if (sb_json_get_bool(body, "can_door_pass", &bv))     { cp->door_pass = bv;     can_dirty = true; }
    if (sb_json_get_bool(body, "can_door_tailgate", &bv)) { cp->door_tailgate = bv; can_dirty = true; }
    if (sb_json_get_bool(body, "can_park_brake", &bv))    { cp->park_brake = bv;    can_dirty = true; }
    if (sb_json_get_int(body, "can_dimmer_pct", &iv)) {
        cp->dimmer_pct = (uint8_t)(iv < 0 ? 0 : (iv > 100 ? 100 : iv));
        can_dirty = true;
    }
    if (can_dirty && !(explicit_hb && !explicit_hb_val) &&
        (cp->high_beam || cp->reverse || cp->door_driver || cp->door_pass ||
         cp->door_tailgate || cp->park_brake)) {
        cp->can_heartbeat = true;
    }
    if (can_dirty && cp->can_heartbeat && app->power.state == SB_PWR_DEEP_SLEEP) {
        mock_hal_wake_reset(m);
        m->ign_term_mv = 0;
        cp->ign_run = false;
        sb_power_init(&app->power, hal, &app->power.cfg);
    }
    if (can_dirty && app->power.state != SB_PWR_DEEP_SLEEP) {
        push_sim_can_frames(m, cp);
    }

    if (sb_json_get_int(body, "advance_ms", &iv) && iv > 0) {
        uint32_t rem = (uint32_t)iv;
        uint32_t step = (rem > 5000U) ? 1000U : 100U;
        while (rem > 0 && app->power.state != SB_PWR_DEEP_SLEEP) {
            uint32_t dt = (rem < step) ? rem : step;
            mock_hal_advance_ms(m, dt);
            if (cp->can_heartbeat) {
                push_sim_can_frames(m, cp);
            }
            sb_app_tick(app);
            rem -= dt;
        }
    }
}

static size_t sim_panel_json(const sim_can_panel_t *cp, char *buf, size_t cap) {
    int n = snprintf(buf, cap,
                     "{\"ok\":true,\"can_heartbeat\":%s,\"can_high_beam\":%s,"
                     "\"can_reverse\":%s,\"can_door_driver\":%s,\"can_door_pass\":%s,"
                     "\"can_door_tailgate\":%s,\"can_park_brake\":%s,\"can_dimmer_pct\":%u}",
                     cp->can_heartbeat ? "true" : "false",
                     cp->high_beam ? "true" : "false",
                     cp->reverse ? "true" : "false",
                     cp->door_driver ? "true" : "false",
                     cp->door_pass ? "true" : "false",
                     cp->door_tailgate ? "true" : "false",
                     cp->park_brake ? "true" : "false",
                     (unsigned)cp->dimmer_pct);
    return (n > 0) ? (size_t)n : 0;
}

static ssize_t read_http_request(int cfd, char *buf, size_t cap) {
    size_t total = 0;
    size_t hdr_end = 0;
    size_t want_total = 0;
    bool have_hdr = false;

    while (total + 1 < cap) {
        struct pollfd pfd = { .fd = cfd, .events = POLLIN, .revents = 0 };
        int pr = poll(&pfd, 1, 500);
        if (pr <= 0 || !(pfd.revents & POLLIN)) {
            break;
        }
        ssize_t r = recv(cfd, buf + total, cap - 1 - total, 0);
        if (r <= 0) {
            break;
        }
        total += (size_t)r;
        buf[total] = '\0';

        if (!have_hdr) {
            const char *sep = strstr(buf, "\r\n\r\n");
            if (sep != NULL) {
                have_hdr = true;
                hdr_end = (size_t)(sep - buf) + 4U;
                size_t clen = 0;
                const char *line = buf;
                while (line < sep) {
                    const char *eol = strstr(line, "\r\n");
                    if (eol == NULL || eol > sep) eol = sep;
                    if ((size_t)(eol - line) >= 15 && strncasecmp(line, "Content-Length:", 15) == 0) {
                        clen = (size_t)strtoul(line + 15, NULL, 10);
                        break;
                    }
                    line = eol + 2;
                }
                if (clen >= cap - hdr_end) {
                    want_total = cap - 1;
                } else {
                    want_total = hdr_end + clen;
                }
            }
        }
        if (have_hdr && total >= want_total) {
            break;
        }
    }
    return (total > 0 && have_hdr) ? (ssize_t)total : -1;
}

static void send_http(int fd, int code, const char *ctype, const char *body, size_t len) {
    char hdr[256];
    const char *msg = (code == 200) ? "OK" :
                      (code == 400) ? "Bad Request" :
                      (code == 500) ? "Internal Server Error" : "Not Found";
    int hlen = snprintf(hdr, sizeof(hdr),
                        "HTTP/1.1 %d %s\r\n"
                        "Content-Type: %s\r\n"
                        "Content-Length: %zu\r\n"
                        "Cache-Control: no-store\r\n"
                        "Connection: close\r\n\r\n",
                        code, msg, ctype, len);
    if (hlen > 0) {
        send(fd, hdr, (size_t)hlen, 0);
        size_t sent = 0;
        while (sent < len) {
            ssize_t n = send(fd, body + sent, len - sent, 0);
            if (n <= 0) break;
            sent += (size_t)n;
        }
    }
}

static void serve_client(int cfd, sb_app_t *app, mock_hal_state_t *m, sb_hal_t *hal,
                         sim_can_panel_t *cp, const char *html, size_t html_len) {
    char req[8192];
    if (read_http_request(cfd, req, sizeof(req)) <= 0) {
        close(cfd);
        return;
    }

    char method[16] = {0}, path[128] = {0};
    if (sscanf(req, "%15s %127s", method, path) != 2) {
        send_http(cfd, 400, "text/plain", "Bad Request", 11);
        close(cfd);
        return;
    }

    const char *body = strstr(req, "\r\n\r\n");
    body = body ? (body + 4) : "";

    static char json_buf[12288];

    if (strcmp(method, "GET") == 0 && strcmp(path, "/") == 0) {
        if (html) {
            send_http(cfd, 200, "text/html; charset=utf-8", html, html_len);
        } else {
            const char *nf = "firmware/web/index.html not found";
            send_http(cfd, 404, "text/plain", nf, strlen(nf));
        }
    } else if (strcmp(method, "GET") == 0 && strcmp(path, "/api/status") == 0) {
        size_t jlen = sb_api_status_json(app, true, m->sleep_entered, json_buf, sizeof(json_buf));
        send_http(cfd, 200, "application/json", json_buf, jlen);
    } else if (strcmp(method, "GET") == 0 && strcmp(path, "/api/rules") == 0) {
        size_t jlen = sb_api_rules_json(app, json_buf, sizeof(json_buf));
        send_http(cfd, 200, "application/json", json_buf, jlen);
    } else if (strcmp(method, "GET") == 0 && strcmp(path, "/api/can_log") == 0) {
        size_t jlen = sb_api_can_log_json(app, json_buf, sizeof(json_buf));
        send_http(cfd, 200, "application/json", json_buf, jlen);
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/can_profile") == 0) {
        bool ok = sb_api_handle_can_profile_cmd(app, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/wifi") == 0) {
        bool ok = sb_api_handle_wifi_cmd(app, body);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/ota") == 0) {
        const char *res = "{\"ok\":false,\"sim\":true,\"error\":\"OTA upload requires ESP32-S3 hardware\"}";
        send_http(cfd, 200, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/output") == 0) {
        bool ok = sb_api_handle_output_cmd(app, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/input") == 0) {
        bool ok = sb_api_handle_input_cmd(app, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/rgb") == 0) {
        bool ok = sb_api_handle_rgb_cmd(app, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/power") == 0) {
        bool ok = sb_api_handle_power_cmd(app, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/rule") == 0) {
        bool ok = sb_api_handle_rule_cmd(app, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 400, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/save") == 0) {
        bool ok = sb_storage_save(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 500, "application/json", res, strlen(res));
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/factory_reset") == 0) {
        bool ok = sb_storage_factory_reset(app, true);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        const char *res = ok ? "{\"ok\":true}" : "{\"ok\":false}";
        send_http(cfd, ok ? 200 : 500, "application/json", res, strlen(res));
    } else if (strcmp(method, "GET") == 0 && strcmp(path, "/api/sim") == 0) {
        size_t jlen = sim_panel_json(cp, json_buf, sizeof(json_buf));
        send_http(cfd, 200, "application/json", json_buf, jlen);
    } else if (strcmp(method, "POST") == 0 && strcmp(path, "/api/sim") == 0) {
        handle_sim_post(app, m, hal, cp, body);
        if (app->power.state != SB_PWR_DEEP_SLEEP) sb_app_tick(app);
        size_t jlen = sim_panel_json(cp, json_buf, sizeof(json_buf));
        send_http(cfd, 200, "application/json", json_buf, jlen);
    } else {
        const char *nf = "{\"error\":\"not found\"}";
        send_http(cfd, 404, "application/json", nf, strlen(nf));
    }

    close(cfd);
}

int main(int argc, char **argv) {
    int port = (argc >= 2) ? atoi(argv[1]) : 8080;
    if (port <= 0 || port > 65535) port = 8080;

    signal(SIGINT, on_sig);
    signal(SIGTERM, on_sig);
    signal(SIGPIPE, SIG_IGN);

    size_t html_len = 0;
    char *html = load_web_html(&html_len);
    if (!html) {
        fprintf(stderr, "Warning: could not locate firmware/web/index.html; run from repo root.\n");
    }

    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0) {
        perror("socket");
        free(html);
        return 1;
    }
    int yes = 1;
    setsockopt(sfd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof(yes));

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family      = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port        = htons((uint16_t)port);
    if (bind(sfd, (struct sockaddr *)&addr, sizeof(addr)) < 0 || listen(sfd, 16) < 0) {
        perror("bind/listen");
        close(sfd);
        free(html);
        return 1;
    }

    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);
    struct stat st;
    if (stat("firmware/build_sim", &st) == 0 && S_ISDIR(st.st_mode)) {
        mock_hal_set_storage_file(&m, "firmware/build_sim/switchbot_nvs.bin");
    } else {
        mock_hal_set_storage_file(&m, "switchbot_nvs.bin");
    }

    sb_app_t app;
    sb_app_init(&app, &hal, true);
    sb_app_tick(&app);

    sim_can_panel_t cp = { .can_heartbeat = true, .ign_run = true, .dimmer_pct = 100 };
    push_sim_can_frames(&m, &cp);
    sb_app_tick(&app);

    printf("SwitchBot v1.0 Rev C Virtual Bench Web UI running at http://127.0.0.1:%d/\n", port);
    fflush(stdout);

    uint64_t last_tick_real = host_monotonic_ms();
    uint64_t last_can_real  = last_tick_real;

    while (g_running) {
        struct pollfd pfd = { .fd = sfd, .events = POLLIN, .revents = 0 };
        int rc = poll(&pfd, 1, 20);
        if (rc > 0 && (pfd.revents & POLLIN)) {
            int cfd = accept(sfd, NULL, NULL);
            if (cfd >= 0) {
                serve_client(cfd, &app, &m, &hal, &cp, html, html_len);
            }
        }
        uint64_t now = host_monotonic_ms();
        uint64_t dt = now - last_tick_real;
        if (dt >= 20) {
            if (dt > 200) dt = 200;
            last_tick_real = now;
            if (app.power.state != SB_PWR_DEEP_SLEEP) {
                mock_hal_advance_ms(&m, (uint32_t)dt);
                if (cp.can_heartbeat && (now - last_can_real >= 200)) {
                    last_can_real = now;
                    push_sim_can_frames(&m, &cp);
                }
                sb_app_tick(&app);
            }
        }
    }

    close(sfd);
    free(html);
    return 0;
}
