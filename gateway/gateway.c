#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/socket.h>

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

static unsigned char stream_buf[4096];
static size_t stream_len = 0;

static void handle_frame(unsigned char cmd, unsigned short seq,
                         const unsigned char *payload, unsigned short len) {
    if (cmd == 0x01) {
        printf("[heartbeat] seq=%u\n", seq);
    } else if (cmd == 0x10 && len == 14) {
        short temp_raw = (short)(payload[0] | (payload[1] << 8));
        unsigned short hum_raw = payload[2] | (payload[3] << 8);
        unsigned int lux = payload[4] | (payload[5] << 8) |
                           (payload[6] << 16) | ((unsigned int)payload[7] << 24);
        unsigned short adc = payload[8] | (payload[9] << 8);
        printf("[sensor] seq=%u temp=%.2fC hum=%.2f%% lux=%u adc=%u\n",
               seq, temp_raw / 100.0, hum_raw / 100.0, lux, adc);
    } else {
        printf("[unknown] cmd=0x%02x seq=%u len=%u\n", cmd, seq, len);
    }
    fflush(stdout);
}

static void feed_stream(const unsigned char *data, size_t n) {
    if (stream_len + n > sizeof(stream_buf)) stream_len = 0;
    memcpy(stream_buf + stream_len, data, n);
    stream_len += n;

    size_t pos = 0;
    while (1) {
        while (pos + 1 < stream_len &&
               !(stream_buf[pos] == 0xAA && stream_buf[pos + 1] == 0x55))
            pos++;
        if (stream_len - pos < 8) break;
        unsigned short len = stream_buf[pos + 6] | (stream_buf[pos + 7] << 8);
        if (len > 256) { pos++; continue; }
        size_t frame_len = 8 + len + 2;
        if (stream_len - pos < frame_len) break;
        unsigned short got_crc = stream_buf[pos + 8 + len] |
                                 (stream_buf[pos + 9 + len] << 8);
        unsigned short calc_crc = crc16_modbus(stream_buf + pos + 2, 6 + len);
        if (got_crc == calc_crc) {
            unsigned char cmd = stream_buf[pos + 3];
            unsigned short seq = stream_buf[pos + 4] | (stream_buf[pos + 5] << 8);
            handle_frame(cmd, seq, stream_buf + pos + 8, len);
        } else {
            printf("[drop] crc error\n");
            fflush(stdout);
        }
        pos += frame_len;
    }
    memmove(stream_buf, stream_buf + pos, stream_len - pos);
    stream_len -= pos;
}

int main(void) {
    printf("crc test: %04x\n", crc16_modbus((const unsigned char *)"123456789", 9));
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
    printf("gateway listening on 9000, waiting for simulator...\n");
    fflush(stdout);
    int client_fd = accept(server_fd, NULL, NULL);
    if (client_fd < 0) { perror("accept"); return 1; }
    printf("simulator connected!\n");
    unsigned char buf[1024];
    ssize_t n;
    while ((n = recv(client_fd, buf, sizeof(buf), 0)) > 0) {
        feed_stream(buf, (size_t)n);
    }
    printf("simulator disconnected\n");
    close(client_fd);
    close(server_fd);
    return 0;
}
