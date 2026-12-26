/* Métricas del widget de Oliba: la misma línea JSON cada 5 s que la versión en Python, con ~1 MB en vez de ~9.
 * Compilar: gcc -O2 -Wall -Wextra -o oliba-stats oliba-stats.c   |   oliba-stats [segundos] */
#include <ctype.h>
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/statvfs.h>
#include <time.h>
#include <unistd.h>

typedef unsigned long long ull;
struct proc { int pid; ull start, ticks; };
static struct proc *old; static size_t nold;

static int leer(const char *ruta, char *b, size_t n) {
    FILE *f = fopen(ruta, "re");
    if (!f) return -1;
    size_t r = fread(b, 1, n - 1, f);
    fclose(f);
    b[r] = 0;
    while (r && b[r - 1] == '\n') b[--r] = 0;
    return (int)r;
}
static const char *humano(double n, char *b, size_t t) {
    const char *u[] = {"B", "KB", "MB", "GB", "TB"};
    int i = 0;
    while (i < 4 && n >= 1024) { n /= 1024; i++; }
    snprintf(b, t, i ? "%.1f %s" : "%.0f %s", n, u[i]);
    return b;
}
static void red(ull *rx, ull *tx) {
    FILE *f = fopen("/proc/net/dev", "re");
    char l[512];
    *rx = *tx = 0;
    if (!f) return;
    while (fgets(l, sizeof l, f)) {
        char *p = strchr(l, ':'), *n = l;
        ull v[9];
        if (!p) continue;
        *p = 0;
        while (*n == ' ') n++;
        if (!strcmp(n, "lo")) continue;
        if (sscanf(p + 1, "%llu %llu %llu %llu %llu %llu %llu %llu %llu", v, v+1, v+2, v+3, v+4, v+5, v+6, v+7, v+8) == 9) {
            *rx += v[0]; *tx += v[8];
        }
    }
    fclose(f);
}
static void cpu(ull *total, ull *ocioso) {
    ull v[8] = {0};
    FILE *f = fopen("/proc/stat", "re");
    *total = *ocioso = 0;
    if (!f) return;
    if (fscanf(f, "cpu %llu %llu %llu %llu %llu %llu %llu %llu", v, v+1, v+2, v+3, v+4, v+5, v+6, v+7) >= 5)
        for (int i = 0; i < 8; i++) *total += v[i];
    *ocioso = v[3] + v[4];
    fclose(f);
}
/* Batería del equipo; las de ratones y mandos (scope=Device) no cuentan. 1 si hay. */
static int bateria(int *pct, int *enchufada) {
    DIR *d = opendir("/sys/class/power_supply");
    struct dirent *e;
    int hay = 0, ac = 0;
    char r[600], b[64], est[64] = "", mejor[256] = "";
    if (!d) return 0;
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.') continue;
        snprintf(r, sizeof r, "/sys/class/power_supply/%s/type", e->d_name);
        if (leer(r, b, sizeof b) < 0) continue;
        if (!strcasecmp(b, "mains")) {
            snprintf(r, sizeof r, "/sys/class/power_supply/%s/online", e->d_name);
            if (leer(r, b, sizeof b) > 0 && b[0] == '1') ac = 1;
        } else if (!strcasecmp(b, "battery") && (!hay || strcmp(e->d_name, mejor) < 0)) {
            snprintf(r, sizeof r, "/sys/class/power_supply/%s/scope", e->d_name);
            if (leer(r, b, sizeof b) > 0 && !strcasecmp(b, "device")) continue;
            snprintf(r, sizeof r, "/sys/class/power_supply/%s/capacity", e->d_name);
            if (leer(r, b, sizeof b) <= 0 || !isdigit((unsigned char)b[0])) continue;
            *pct = atoi(b);
            snprintf(r, sizeof r, "/sys/class/power_supply/%s/status", e->d_name);
            if (leer(r, est, sizeof est) < 0) est[0] = 0;
            snprintf(mejor, sizeof mejor, "%s", e->d_name);
            hay = 1;
        }
    }
    closedir(d);
    *enchufada = ac || !strcasecmp(est, "charging") || !strcasecmp(est, "full") || !strcasecmp(est, "not charging");
    return hay;
}
static int temperatura(double *t) {
    static const char *pref[] = {"coretemp", "k10temp", "acpitz", "cpu_thermal"};
    int mejor = 99;
    char r[300], b[64];
    for (int i = 0; i < 64; i++) {
        snprintf(r, sizeof r, "/sys/class/hwmon/hwmon%d/name", i);
        if (leer(r, b, sizeof b) < 0) continue;
        int p = 50;
        for (int k = 0; k < 4; k++) if (!strcmp(b, pref[k])) p = k;
        if (p >= mejor) continue;
        for (int k = 1; k < 4; k++) {
            snprintf(r, sizeof r, "/sys/class/hwmon/hwmon%d/temp%d_input", i, k);
            if (leer(r, b, sizeof b) > 0) { *t = atof(b) / 1000; mejor = p; break; }
        }
    }
    return mejor < 99;
}
static int porpid(const void *a, const void *b) { return ((const struct proc *)a)->pid - ((const struct proc *)b)->pid; }
/* Proceso con más CPU desde la vuelta anterior (100 % = un núcleo) */
static double procesos(double dt, char *nombre, size_t tn) {
    DIR *d = opendir("/proc");
    struct dirent *e;
    struct proc *nue = NULL;
    size_t n = 0, cap = 0;
    double max = 0;
    long hz = sysconf(_SC_CLK_TCK);
    nombre[0] = 0;
    if (!d) return 0;
    while ((e = readdir(d))) {
        char r[300], b[1024], *ini, *fin;
        ull ut, st, start;
        if (!isdigit((unsigned char)e->d_name[0])) continue;
        snprintf(r, sizeof r, "/proc/%s/stat", e->d_name);
        if (leer(r, b, sizeof b) <= 0 || !(ini = strchr(b, '(')) || !(fin = strrchr(b, ')'))) continue;
        if (sscanf(fin + 2, "%*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %llu %llu %*d %*d %*d %*d %*d %*d %llu", &ut, &st, &start) != 3) continue;
        if (n == cap) {
            struct proc *m = realloc(nue, (cap = cap ? cap * 2 : 256) * sizeof *nue);
            if (!m) break;
            nue = m;
        }
        nue[n++] = (struct proc){atoi(e->d_name), start, ut + st};
        struct proc *o = nold ? bsearch(&nue[n-1], old, nold, sizeof *old, porpid) : NULL;
        if (o && o->start == start && dt > 0) {
            double c = 100.0 * (double)(ut + st - o->ticks) / (double)hz / dt;
            if (c > max) { max = c; *fin = 0; snprintf(nombre, tn, "%s", ini + 1); }
        }
    }
    closedir(d);
    qsort(nue, n, sizeof *nue, porpid);
    free(old);
    old = nue; nold = n;
    return max;
}
static void json(const char *s) {
    putchar('"');
    for (; *s; s++)
        if (*s == '"' || *s == '\\') printf("\\%c", *s);
        else if ((unsigned char)*s < 32) printf("\\u%04x", *s);
        else putchar(*s);
    putchar('"');
}
static double ahora(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec + t.tv_nsec / 1e9; }

int main(int argc, char **argv) {
    int cada = argc > 1 && atoi(argv[1]) > 0 ? atoi(argv[1]) : 5;
    ull ct, ci, ct2, ci2, rx, tx, rx2, tx2;
    char nombre[64], a[32], b[32];
    double t = ahora();
    cpu(&ct, &ci); red(&rx, &tx); procesos(0, nombre, sizeof nombre);
    for (;;) {
        sleep((unsigned)cada);
        double t2 = ahora(), dt = t2 - t > 0.1 ? t2 - t : 0.1, temp = 0;
        ull tot = 0, disp = 0;
        int pct = 0, ench = 0;
        FILE *f = fopen("/proc/meminfo", "re");
        if (f) {
            char l[128];
            while (fgets(l, sizeof l, f)) { sscanf(l, "MemTotal: %llu", &tot); if (sscanf(l, "MemAvailable: %llu", &disp) == 1) break; }
            fclose(f);
        }
        cpu(&ct2, &ci2); red(&rx2, &tx2);
        double top = procesos(dt, nombre, sizeof nombre);
        double c = ct2 > ct ? 100.0 * (1 - (double)(ci2 > ci ? ci2 - ci : 0) / (double)(ct2 - ct)) : 0;
        struct statvfs s = {0};
        statvfs("/", &s);
        double usado = (double)(s.f_blocks - s.f_bfree) * s.f_frsize, libre = (double)s.f_bavail * s.f_frsize;
        int hb = bateria(&pct, &ench), ht = temperatura(&temp);
        printf("{\"cpu\": %.1f, \"mem_text\": \"%s/%s\", \"mem_pct\": %.0f, ", c < 0 ? 0 : c,
               humano((tot - disp) * 1024.0, a, sizeof a), humano(tot * 1024.0, b, sizeof b), tot ? 100.0 * (tot - disp) / tot : 0);
        printf("\"disk_text\": \"%s/%s\", \"disk_pct\": %.0f, ", humano(usado, a, sizeof a),
               humano((double)s.f_blocks * s.f_frsize, b, sizeof b), usado + libre > 0 ? 100 * usado / (usado + libre) : 0);
        printf("\"down\": \"%.1f\", \"up\": \"%.1f\", ", rx2 > rx ? (rx2 - rx) / dt / 1024 : 0, tx2 > tx ? (tx2 - tx) / dt / 1024 : 0);
        printf("\"has_bat\": %s, \"bat_pct\": %d, \"bat_plugged\": %s, \"has_temp\": %s, \"temp\": %.1f, \"top_name\": ",
               hb ? "true" : "false", pct, ench ? "true" : "false", ht ? "true" : "false", temp);
        json(nombre);
        printf(", \"top_cpu\": %.1f}\n", top);
        if (fflush(stdout)) return 0;   /* el shell se ha cerrado */
        ct = ct2; ci = ci2; rx = rx2; tx = tx2; t = t2;
    }
}
