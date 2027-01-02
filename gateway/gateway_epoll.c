/* edge-gateway-sim: epoll 多客户端版
 *
 * 和单客户端版的区别只有三处，其余协议解析逻辑完全一样：
 *   1. 不再阻塞在 accept() 上等一个客户端，而是用 epoll 同时盯
 *      监听 socket 和所有已连接的客户端，谁有数据就处理谁。
 *   2. 每个客户端有自己独立的流缓冲区（struct client 里的 buf）。
 *      这点很关键：如果所有客户端共用一个缓冲区，A 的半帧和
 *      B 的整帧会搅在一起，解析就全乱了。
 *   3. 日志带上 fd 号，这样两个模拟器同时发数据时能分清是谁的。
 */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/epoll.h>
#include <time.h>

#define MAX_CLIENTS 64
#define MAX_EVENTS 64
#define HEARTBEAT_TIMEOUT_SEC 12

static unsigned short crc16_modbus(const unsigned char *data, size_t len) {
    unsigned short crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int j = 0; j < 8; j++) {
            if (crc & 1) crc = (crc >> 1) ^ 0xA001;
            else crc >>= 1;
        }
    }
    return crc;
}

/* 每个客户端一份状态：fd + 它自己的半帧缓冲区 */
struct client {
    int fd;
    unsigned char buf[4096];
    size_t len;
    time_t last_seen;  /* last time any data arrived from this client */
};

static struct client clients[MAX_CLIENTS];
static FILE *log_fp = NULL;  /* sensor data log (CSV) */

static struct client *find_client(int fd) {
    for (int i = 0; i < MAX_CLIENTS; i++)
        if (clients[i].fd == fd) return &clients[i];
    return NULL;
}

static struct client *add_client(int fd) {
    for (int i = 0; i < MAX_CLIENTS; i++) {
        if (clients[i].fd == -1) {
            clients[i].fd = fd;
            clients[i].len = 0;
            clients[i].last_seen = time(NULL);
            return &clients[i];
        }
    }
    return NULL;
}

static void remove_client(int fd) {
    struct client *c = find_client(fd);
    if (c) { c->fd = -1; c->len = 0; }
}

static void handle_frame(int fd, unsigned char cmd, unsigned short seq,
                         const unsigned char *payload, unsigned short len) {
    if (cmd == 0x01) {
        printf("[fd=%d] [heartbeat] seq=%u\n", fd, seq);
    } else if (cmd == 0x10 && len == 14) {
        short temp_raw = (short)(payload[0] | (payload[1] << 8));
        unsigned short hum_raw = payload[2] | (payload[3] << 8);
        unsigned int lux = payload[4] | (payload[5] << 8) |
                           (payload[6] << 16) | ((unsigned int)payload[7] << 24);
        unsigned short adc = payload[8] | (payload[9] << 8);
        printf("[fd=%d] [sensor] seq=%u temp=%.2fC hum=%.2f%% lux=%u adc=%u\n",
               fd, seq, temp_raw / 100.0, hum_raw / 100.0, lux, adc);
        if (log_fp) {
            fprintf(log_fp, "%ld,%d,%u,%.2f,%.2f,%u,%u\n",
                    (long)time(NULL), fd, seq,
                    temp_raw / 100.0, hum_raw / 100.0, lux, adc);
            fflush(log_fp);
        }
    } else {
        printf("[fd=%d] [unknown] cmd=0x%02x seq=%u len=%u\n", fd, cmd, seq, len);
    }
    fflush(stdout);
}

/* 和单客户端版一模一样的流式解析，只是缓冲区换成这个客户端自己的 */
static void feed_stream(struct client *c, const unsigned char *data, size_t n) {
    if (c->len + n > sizeof(c->buf)) c->len = 0;
    memcpy(c->buf + c->len, data, n);
    c->len += n;

    size_t pos = 0;
    while (1) {
        while (pos + 1 < c->len &&
               !(c->buf[pos] == 0xAA && c->buf[pos + 1] == 0x55))
            pos++;
        if (c->len - pos < 8) break;
        unsigned short len = c->buf[pos + 6] | (c->buf[pos + 7] << 8);
        if (len > 256) { pos++; continue; }
        size_t frame_len = 8 + len + 2;
        if (c->len - pos < frame_len) break;
        unsigned short got_crc = c->buf[pos + 8 + len] |
                                 (c->buf[pos + 9 + len] << 8);
        unsigned short calc_crc = crc16_modbus(c->buf + pos + 2, 6 + len);
        if (got_crc == calc_crc) {
            unsigned char cmd = c->buf[pos + 3];
            unsigned short seq = c->buf[pos + 4] | (c->buf[pos + 5] << 8);
            handle_frame(c->fd, cmd, seq, c->buf + pos + 8, len);
        } else {
            printf("[fd=%d] [drop] crc error\n", c->fd);
            fflush(stdout);
        }
        pos += frame_len;
    }
    memmove(c->buf, c->buf + pos, c->len - pos);
    c->len -= pos;
}

int main(void) {
    printf("crc test: %04x\n", crc16_modbus((const unsigned char *)"123456789", 9));
    for (int i = 0; i < MAX_CLIENTS; i++) clients[i].fd = -1;

    int server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd < 0) { perror("socket"); return 1; }
    int opt = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port = htons(9000);
    if (bind(server_fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind"); return 1;
    }
    if (listen(server_fd, 5) < 0) { perror("listen"); return 1; }

    /* 建 epoll，先把监听 socket 放进去盯着 */
    int epfd = epoll_create1(0);
    if (epfd < 0) { perror("epoll_create1"); return 1; }
    struct epoll_event ev;
    ev.events = EPOLLIN;
    ev.data.fd = server_fd;
    if (epoll_ctl(epfd, EPOLL_CTL_ADD, server_fd, &ev) < 0) {
        perror("epoll_ctl"); return 1;
    }

    log_fp = fopen("sensor_log.csv", "a");
    if (log_fp && ftell(log_fp) == 0)
        fprintf(log_fp, "timestamp,fd,seq,temp_c,hum_pct,lux,adc\n");
    printf("gateway (epoll) listening on 9000, waiting for simulators...\n");
    fflush(stdout);

    struct epoll_event events[MAX_EVENTS];
    while (1) {
        /* 睡在这里等，谁有动静就被叫醒，返回有动静的个数 */
        int ready = epoll_wait(epfd, events, MAX_EVENTS, 1000);
        if (ready < 0) { perror("epoll_wait"); break; }

        for (int i = 0; i < ready; i++) {
            int fd = events[i].data.fd;
            if (fd == server_fd) {
                /* 监听 socket 有动静 = 有新客户端连进来 */
                int client_fd = accept(server_fd, NULL, NULL);
                if (client_fd < 0) { perror("accept"); continue; }
                if (!add_client(client_fd)) {
                    printf("too many clients, closing fd=%d\n", client_fd);
                    close(client_fd);
                    continue;
                }
                ev.events = EPOLLIN;
                ev.data.fd = client_fd;
                epoll_ctl(epfd, EPOLL_CTL_ADD, client_fd, &ev);
                printf("[fd=%d] simulator connected!\n", client_fd);
                fflush(stdout);
            } else {
                /* 某个客户端有数据（或者断开了） */
                struct client *c = find_client(fd);
                unsigned char buf[1024];
                ssize_t n = recv(fd, buf, sizeof(buf), 0);
                if (n <= 0) {
                    printf("[fd=%d] simulator disconnected\n", fd);
                    fflush(stdout);
                    epoll_ctl(epfd, EPOLL_CTL_DEL, fd, NULL);
                    remove_client(fd);
                    close(fd);
                } else if (c) {
                    c->last_seen = time(NULL);
                    feed_stream(c, buf, (size_t)n);
                }
            }
        }
        /* heartbeat timeout sweep: drop clients silent for too long */
        time_t now = time(NULL);
        for (int i = 0; i < MAX_CLIENTS; i++) {
            if (clients[i].fd != -1 &&
                now - clients[i].last_seen > HEARTBEAT_TIMEOUT_SEC) {
                printf("[fd=%d] heartbeat timeout, disconnecting\n", clients[i].fd);
                fflush(stdout);
                epoll_ctl(epfd, EPOLL_CTL_DEL, clients[i].fd, NULL);
                close(clients[i].fd);
                clients[i].fd = -1;
                clients[i].len = 0;
            }
        }
    }
    close(epfd);
    close(server_fd);
    return 0;
}
