// Compilar (necesita el XML de wlr-virtual-pointer-unstable-v1 de wlr-protocols):
//   wayland-scanner client-header wlr-virtual-pointer-unstable-v1.xml vp.h
//   wayland-scanner private-code  wlr-virtual-pointer-unstable-v1.xml vp.c
//   gcc -O1 -o vptr vptr.c vp.c $(pkg-config --cflags --libs wayland-client)
// Ejemplo (Wayfire anidado de 1920x1080): WAYLAND_DISPLAY=wayland-2 ./vptr 1920 1080 m 960 2 d m 960 160 u
// vptr: puntero virtual (wlr-virtual-pointer) para pruebas.  vptr W H cmd...
//   m X Y  (mover absoluto)   d (pulsar izq)   u (soltar)   r (clic derecho)   s MS (esperar)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include <wayland-client.h>
#include "vp.h"
static struct zwlr_virtual_pointer_manager_v1 *mgr; static struct wl_seat *seat;
static void reg(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v) {
    if (!strcmp(i, zwlr_virtual_pointer_manager_v1_interface.name)) mgr = wl_registry_bind(r, n, &zwlr_virtual_pointer_manager_v1_interface, 1);
    else if (!strcmp(i, wl_seat_interface.name)) seat = wl_registry_bind(r, n, &wl_seat_interface, 1);
}
static void rem(void *d, struct wl_registry *r, uint32_t n) {}
static const struct wl_registry_listener rl = { reg, rem };
static uint32_t ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
int main(int c, char **v) {
    struct wl_display *dpy = wl_display_connect(NULL); if (!dpy) { fprintf(stderr, "sin display\n"); return 1; }
    struct wl_registry *r = wl_display_get_registry(dpy); wl_registry_add_listener(r, &rl, NULL); wl_display_roundtrip(dpy);
    if (!mgr) { fprintf(stderr, "sin virtual-pointer\n"); return 1; }
    struct zwlr_virtual_pointer_v1 *p = zwlr_virtual_pointer_manager_v1_create_virtual_pointer(mgr, seat);
    uint32_t W = atoi(v[1]), H = atoi(v[2]);
    for (int i = 3; i < c; i++) {
        if (!strcmp(v[i], "m")) { zwlr_virtual_pointer_v1_motion_absolute(p, ms(), atoi(v[i+1]), atoi(v[i+2]), W, H); zwlr_virtual_pointer_v1_frame(p); i += 2; }
        else if (!strcmp(v[i], "d")) { zwlr_virtual_pointer_v1_button(p, ms(), 0x110, 1); zwlr_virtual_pointer_v1_frame(p); }
        else if (!strcmp(v[i], "r")) { zwlr_virtual_pointer_v1_button(p, ms(), 0x111, 1); zwlr_virtual_pointer_v1_frame(p); wl_display_roundtrip(dpy); zwlr_virtual_pointer_v1_button(p, ms(), 0x111, 0); zwlr_virtual_pointer_v1_frame(p); }
        else if (!strcmp(v[i], "u")) { zwlr_virtual_pointer_v1_button(p, ms(), 0x110, 0); zwlr_virtual_pointer_v1_frame(p); }
        else if (!strcmp(v[i], "s")) { wl_display_flush(dpy); usleep(atoi(v[i+1]) * 1000); i++; }
        wl_display_roundtrip(dpy);
    }
    wl_display_roundtrip(dpy); return 0;
}
