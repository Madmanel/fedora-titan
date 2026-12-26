/* Motor RDP: libfreerdp sin ventana propia. Ver motor.h. */
#include "motor.h"
#include <freerdp/channels/channels.h>
#include <freerdp/channels/cliprdr.h>
#include <freerdp/channels/disp.h>
#include <freerdp/client.h>
#include <freerdp/client/channels.h>
#include <freerdp/client/cliprdr.h>
#include <freerdp/client/cmdline.h>
#include <freerdp/client/disp.h>
#include <freerdp/freerdp.h>
#include <freerdp/gdi/gdi.h>
#include <freerdp/input.h>
#include <freerdp/log.h>
#include <freerdp/utils/helpers.h>
#include <winpr/input.h>
#include <winpr/string.h>
#include <winpr/synch.h>

typedef struct {
    rdpClientContext comun;
} Contexto;

static rdpContext *ctx;
static CliprdrClientContext *porta;
static DispClientContext *disp;
/* cerrojo: protege los canales, el texto y las respuestas, que tocan varios hilos */
static pthread_mutex_t cerrojo = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t respuesta = PTHREAD_COND_INITIALIZER;
static char *texto_local;
static bool disp_listo, porta_lista, conectado;
static int acepto = -1, clave_nueva, cert_rechazado, quiere_an, quiere_al, puesto_an, puesto_al;

/* ------------------------------------------------------------------ preguntas a la ventana */

static bool pedir_clave(void)
{
    pthread_mutex_lock(&cerrojo);
    clave_nueva = 0;
    avisar("pide_clave 1");
    while (!clave_nueva)
        pthread_cond_wait(&respuesta, &cerrojo);
    pthread_mutex_unlock(&cerrojo);
    return true;
}

static BOOL identificar(freerdp *inst, char **usuario, char **clave, char **dominio, rdp_auth_reason motivo)
{
    (void)inst;
    if (motivo == AUTH_SMARTCARD_PIN || motivo == AUTH_FIDO_PIN)
        return FALSE;
    /* Sin NLA el propio equipo enseña su pantalla de inicio de sesión: no hace falta preguntar. */
    if (motivo == AUTH_TLS || motivo == AUTH_RDP)
        return TRUE;
    if (!pedir_clave())
        return FALSE;
    char *u = NULL, *d = NULL;
    pthread_mutex_lock(&cerrojo);
    bool bien = freerdp_parse_username(con.usuario ? con.usuario : "", &u, &d);
    free(*usuario);
    free(*clave);
    *usuario = u;
    *clave = strdup(con.clave ? con.clave : "");
    if (d) {
        free(*dominio);
        *dominio = d;
    }
    pthread_mutex_unlock(&cerrojo);
    return bien;
}

static DWORD preguntar_certificado(const char *asunto, const char *huella)
{
    char *b = a_base64(asunto ? asunto : "", asunto ? strlen(asunto) : 0);
    pthread_mutex_lock(&cerrojo);
    acepto = -1;
    avisar("certificado %s %s", huella && *huella ? huella : "-", b ? b : "");
    while (acepto < 0)
        pthread_cond_wait(&respuesta, &cerrojo);
    int r = acepto;
    cert_rechazado = !r;
    pthread_mutex_unlock(&cerrojo);
    free(b);
    return r ? 2 : 0;           /* 2: solo esta vez; la ventana recuerda las huellas aceptadas */
}

static DWORD ver_certificado(freerdp *i, const char *equipo, UINT16 puerto, const char *nombre, const char *asunto,
                             const char *emisor, const char *huella, DWORD opciones)
{
    (void)i, (void)equipo, (void)puerto, (void)nombre, (void)emisor, (void)opciones;
    return preguntar_certificado(asunto, huella);
}

static DWORD ver_certificado_cambiado(freerdp *i, const char *equipo, UINT16 puerto, const char *nombre,
                                      const char *asunto, const char *emisor, const char *huella, const char *a1,
                                      const char *e1, const char *h1, DWORD opciones)
{
    (void)i, (void)equipo, (void)puerto, (void)nombre, (void)emisor, (void)a1, (void)e1, (void)h1, (void)opciones;
    return preguntar_certificado(asunto, huella);
}

/* ------------------------------------------------------------------ portapapeles (solo texto) */

static UINT ofrecer_texto(void)     /* con el cerrojo */
{
    if (!porta || !porta_lista)
        return CHANNEL_RC_OK;
    CLIPRDR_FORMAT f = { .formatId = CF_UNICODETEXT };
    CLIPRDR_FORMAT_LIST l = { .common = { .msgType = CB_FORMAT_LIST }, .numFormats = texto_local ? 1 : 0, .formats = &f };
    return porta->ClientFormatList(porta, &l);
}

static UINT porta_monitor(CliprdrClientContext *c, const CLIPRDR_MONITOR_READY *m)
{
    (void)m;
    CLIPRDR_GENERAL_CAPABILITY_SET g = { .capabilitySetType = CB_CAPSTYPE_GENERAL, .capabilitySetLength = 12,
                                         .version = CB_CAPS_VERSION_2, .generalFlags = CB_USE_LONG_FORMAT_NAMES };
    CLIPRDR_CAPABILITIES cap = { .cCapabilitiesSets = 1, .capabilitySets = (CLIPRDR_CAPABILITY_SET *)&g };
    UINT r = c->ClientCapabilities(c, &cap);
    if (r != CHANNEL_RC_OK)
        return r;
    pthread_mutex_lock(&cerrojo);
    porta_lista = true;
    r = ofrecer_texto();
    pthread_mutex_unlock(&cerrojo);
    return r;
}

static UINT porta_capacidades(CliprdrClientContext *c, const CLIPRDR_CAPABILITIES *x)
{
    (void)c, (void)x;
    return CHANNEL_RC_OK;
}

static UINT porta_oferta(CliprdrClientContext *c, const CLIPRDR_FORMAT_LIST *l)
{
    CLIPRDR_FORMAT_LIST_RESPONSE r = { .common = { .msgType = CB_FORMAT_LIST_RESPONSE, .msgFlags = CB_RESPONSE_OK } };
    UINT e = c->ClientFormatListResponse(c, &r);
    for (UINT32 i = 0; e == CHANNEL_RC_OK && i < l->numFormats; i++)
        if (l->formats[i].formatId == CF_UNICODETEXT) {
            CLIPRDR_FORMAT_DATA_REQUEST p = { .common = { .msgType = CB_FORMAT_DATA_REQUEST },
                                              .requestedFormatId = CF_UNICODETEXT };
            c->lastRequestedFormatId = CF_UNICODETEXT;
            return c->ClientFormatDataRequest(c, &p);
        }
    return e;
}

static UINT porta_oferta_vista(CliprdrClientContext *c, const CLIPRDR_FORMAT_LIST_RESPONSE *x)
{
    (void)c, (void)x;
    return CHANNEL_RC_OK;
}

static UINT porta_piden(CliprdrClientContext *c, const CLIPRDR_FORMAT_DATA_REQUEST *p)
{
    CLIPRDR_FORMAT_DATA_RESPONSE r = { .common = { .msgType = CB_FORMAT_DATA_RESPONSE, .msgFlags = CB_RESPONSE_FAIL } };
    WCHAR *w = NULL;
    size_t n = 0;
    pthread_mutex_lock(&cerrojo);
    if (p->requestedFormatId == CF_UNICODETEXT && texto_local)
        w = ConvertUtf8ToWCharAlloc(texto_local, &n);
    pthread_mutex_unlock(&cerrojo);
    if (w) {
        r.common.msgFlags = CB_RESPONSE_OK;
        r.common.dataLen = (UINT32)((n + 1) * sizeof(WCHAR));
        r.requestedFormatData = (const BYTE *)w;
    }
    UINT e = c->ClientFormatDataResponse(c, &r);
    free(w);
    return e;
}

static UINT porta_llega(CliprdrClientContext *c, const CLIPRDR_FORMAT_DATA_RESPONSE *r)
{
    (void)c;
    if (!(r->common.msgFlags & CB_RESPONSE_OK) || r->common.dataLen < 2 || r->common.dataLen > MAX_TEXTO)
        return CHANNEL_RC_OK;
    size_t n = 0;
    char *t = ConvertWCharNToUtf8Alloc((const WCHAR *)r->requestedFormatData, r->common.dataLen / sizeof(WCHAR), &n);
    if (t) {
        char *p = t;                        /* Windows separa las líneas con \r\n */
        for (const char *q = t; *q; q++)
            if (q[0] != '\r' || q[1] != '\n')
                *p++ = *q;
        avisar_texto("texto", t, (size_t)(p - t));
    }
    free(t);
    return CHANNEL_RC_OK;
}

static void poner_texto(const char *b64)
{
    char *t = de_base64(b64), *w = malloc(strlen(t) * 2 + 1), *p = w;
    for (const char *q = t; w && *q; q++) {
        if (*q == '\n' && (q == t || q[-1] != '\r'))
            *p++ = '\r';
        *p++ = *q;
    }
    free(t);
    if (!w)
        return;
    *p = 0;
    pthread_mutex_lock(&cerrojo);
    free(texto_local);
    texto_local = w;
    (void)ofrecer_texto();
    pthread_mutex_unlock(&cerrojo);
}

/* ------------------------------------------------------------------ tamaño de la pantalla remota */

static void pedir_tamano(void)      /* con el cerrojo */
{
    if (!disp || !disp_listo || !quiere_an || (quiere_an == puesto_an && quiere_al == puesto_al))
        return;
    DISPLAY_CONTROL_MONITOR_LAYOUT l = {
        .Flags = DISPLAY_CONTROL_MONITOR_PRIMARY, .Width = (UINT32)quiere_an, .Height = (UINT32)quiere_al,
        .PhysicalWidth = (UINT32)quiere_an / 4, .PhysicalHeight = (UINT32)quiere_al / 4,
        .Orientation = ORIENTATION_LANDSCAPE, .DesktopScaleFactor = 100, .DeviceScaleFactor = 100,
    };
    if (disp->SendMonitorLayout(disp, 1, &l) == CHANNEL_RC_OK)
        puesto_an = quiere_an, puesto_al = quiere_al;
}

static UINT disp_capacidades(DispClientContext *d, UINT32 n, UINT32 a, UINT32 b)
{
    (void)d, (void)n, (void)a, (void)b;
    pthread_mutex_lock(&cerrojo);
    disp_listo = true;
    pedir_tamano();
    pthread_mutex_unlock(&cerrojo);
    return CHANNEL_RC_OK;
}

/* ------------------------------------------------------------------ canales */

static void canal_abierto(void *c, const ChannelConnectedEventArgs *e)
{
    if (!strcmp(e->name, CLIPRDR_SVC_CHANNEL_NAME)) {
        CliprdrClientContext *p = e->pInterface;
        p->MonitorReady = porta_monitor;
        p->ServerCapabilities = porta_capacidades;
        p->ServerFormatList = porta_oferta;
        p->ServerFormatListResponse = porta_oferta_vista;
        p->ServerFormatDataRequest = porta_piden;
        p->ServerFormatDataResponse = porta_llega;
        pthread_mutex_lock(&cerrojo);
        porta = p;
        pthread_mutex_unlock(&cerrojo);
    } else if (!strcmp(e->name, DISP_DVC_CHANNEL_NAME)) {
        DispClientContext *d = e->pInterface;
        d->DisplayControlCaps = disp_capacidades;
        pthread_mutex_lock(&cerrojo);
        disp = d;
        pthread_mutex_unlock(&cerrojo);
    } else
        freerdp_client_OnChannelConnectedEventHandler(c, e);
}

static void canal_cerrado(void *c, const ChannelDisconnectedEventArgs *e)
{
    pthread_mutex_lock(&cerrojo);
    if (!strcmp(e->name, CLIPRDR_SVC_CHANNEL_NAME))
        porta = NULL, porta_lista = false;
    else if (!strcmp(e->name, DISP_DVC_CHANNEL_NAME))
        disp = NULL, disp_listo = false;
    pthread_mutex_unlock(&cerrojo);
    if (strcmp(e->name, CLIPRDR_SVC_CHANNEL_NAME) && strcmp(e->name, DISP_DVC_CHANNEL_NAME))
        freerdp_client_OnChannelDisconnectedEventHandler(c, e);
}

/* ------------------------------------------------------------------ imagen y puntero */

static size_t n_gdi;                /* tamaño del mapa que tiene FreeRDP */

static void soltar_mapa(void *m)
{
    munmap(m, n_gdi);
}

static BOOL empezar_cuadro(rdpContext *c)
{
    HGDI_WND w = c->gdi->primary->hdc->hwnd;
    w->invalid->null = TRUE;
    w->ninvalid = 0;
    return TRUE;
}

static BOOL acabar_cuadro(rdpContext *c)
{
    HGDI_RGN r = c->gdi->primary->hdc->hwnd->invalid;
    if (!r->null) {
        juntar_zona(r->x, r->y, r->w, r->h);
        soltar_zona(false);
    }
    return TRUE;
}

static BOOL otro_tamano(rdpContext *c)
{
    UINT32 an = freerdp_settings_get_uint32(c->settings, FreeRDP_DesktopWidth);
    UINT32 al = freerdp_settings_get_uint32(c->settings, FreeRDP_DesktopHeight);
    uint8_t *m = crear_imagen((int)an, (int)al);
    if (!m)
        return FALSE;
    if (!gdi_resize_ex(c->gdi, an, al, an * 4, PIXEL_FORMAT_BGRX32, m, soltar_mapa)) {
        munmap(m, n_imagen);
        return FALSE;
    }
    n_gdi = n_imagen;
    avisar_imagen((int)an, (int)al);
    return TRUE;
}

static BOOL puntero_nuevo(rdpContext *c, rdpPointer *p)
{
    (void)c, (void)p;
    return TRUE;
}

static void puntero_fuera(rdpContext *c, rdpPointer *p)
{
    (void)c, (void)p;
}

static BOOL puntero_poner(rdpContext *c, rdpPointer *p)
{
    if (!p->width || !p->height || p->width > 512 || p->height > 512)
        return TRUE;
    size_t n = (size_t)p->width * p->height * 4;
    BYTE *px = calloc(1, n);
    if (px && freerdp_image_copy_from_pointer_data(px, PIXEL_FORMAT_BGRA32, 0, 0, 0, p->width, p->height,
                                                   p->xorMaskData, p->lengthXorMask, p->andMaskData,
                                                   p->lengthAndMask, p->xorBpp, &c->gdi->palette)) {
        char *b = a_base64(px, n);
        if (b)
            avisar("puntero %u %u %u %u %s", p->width, p->height, p->xPos, p->yPos, b);
        free(b);
    }
    free(px);
    return TRUE;
}

static BOOL puntero_oculto(rdpContext *c)
{
    (void)c;
    avisar("puntero 0");
    return TRUE;
}

static BOOL puntero_normal(rdpContext *c)
{
    (void)c;
    avisar("puntero");
    return TRUE;
}

static BOOL puntero_mover(rdpContext *c, UINT32 x, UINT32 y)
{
    (void)c, (void)x, (void)y;      /* en Wayland una aplicación no puede mover el ratón */
    return TRUE;
}

/* ------------------------------------------------------------------ conexión */

static BOOL antes(freerdp *inst)
{
    rdpContext *c = inst->context;
    return freerdp_settings_set_uint32(c->settings, FreeRDP_OsMajorType, OSMAJORTYPE_UNIX) &&
           freerdp_settings_set_uint32(c->settings, FreeRDP_OsMinorType, OSMINORTYPE_NATIVE_WAYLAND) &&
           PubSub_SubscribeChannelConnected(c->pubSub, canal_abierto) >= 0 &&
           PubSub_SubscribeChannelDisconnected(c->pubSub, canal_cerrado) >= 0;
}

static BOOL despues(freerdp *inst)
{
    rdpContext *c = inst->context;
    UINT32 an = freerdp_settings_get_uint32(c->settings, FreeRDP_DesktopWidth);
    UINT32 al = freerdp_settings_get_uint32(c->settings, FreeRDP_DesktopHeight);
    uint8_t *m = crear_imagen((int)an, (int)al);
    if (!m)
        return FALSE;
    n_gdi = n_imagen;
    if (!gdi_init_ex(inst, PIXEL_FORMAT_BGRX32, an * 4, m, soltar_mapa))
        return FALSE;
    rdpPointer p = { .size = sizeof(rdpPointer), .New = puntero_nuevo, .Free = puntero_fuera, .Set = puntero_poner,
                     .SetNull = puntero_oculto, .SetDefault = puntero_normal, .SetPosition = puntero_mover };
    graphics_register_pointer(c->graphics, &p);
    c->update->BeginPaint = empezar_cuadro;
    c->update->EndPaint = acabar_cuadro;
    c->update->DesktopResize = otro_tamano;
    pthread_mutex_lock(&cerrojo);
    puesto_an = (int)an, puesto_al = (int)al;
    conectado = true;
    pthread_mutex_unlock(&cerrojo);
    avisar("conectado");
    avisar_imagen((int)an, (int)al);
    return TRUE;
}

static void al_cortar(freerdp *inst)
{
    PubSub_UnsubscribeChannelConnected(inst->context->pubSub, canal_abierto);
    PubSub_UnsubscribeChannelDisconnected(inst->context->pubSub, canal_cerrado);
    gdi_free(inst);
}

static BOOL cliente_nuevo(freerdp *inst, rdpContext *c)
{
    (void)c;
    inst->PreConnect = antes;
    inst->PostConnect = despues;
    inst->PostDisconnect = al_cortar;
    inst->AuthenticateEx = identificar;
    inst->VerifyCertificateEx = ver_certificado;
    inst->VerifyChangedCertificateEx = ver_certificado_cambiado;
    return TRUE;
}

static bool ajustes(rdpSettings *s)
{
    char *u = NULL, *d = NULL;
    if (con.usuario && *con.usuario && !freerdp_parse_username(con.usuario, &u, &d))
        return false;
    bool bien = freerdp_settings_set_string(s, FreeRDP_ServerHostname, con.equipo) &&
        freerdp_settings_set_uint32(s, FreeRDP_ServerPort, con.puerto ? (UINT32)con.puerto : 3389) &&
        (!u || freerdp_settings_set_string(s, FreeRDP_Username, u)) &&
        (!d || freerdp_settings_set_string(s, FreeRDP_Domain, d)) &&
        (!con.clave || !*con.clave || freerdp_settings_set_string(s, FreeRDP_Password, con.clave)) &&
        freerdp_settings_set_uint32(s, FreeRDP_DesktopWidth, (UINT32)con.ancho & ~1u) &&
        freerdp_settings_set_uint32(s, FreeRDP_DesktopHeight, (UINT32)con.alto) &&
        freerdp_settings_set_uint32(s, FreeRDP_ColorDepth, 32) &&
        freerdp_settings_set_uint32(s, FreeRDP_KeyboardLayout, con.teclado) &&
        freerdp_settings_set_uint32(s, FreeRDP_TcpConnectTimeout, 12000) &&
        freerdp_settings_set_bool(s, FreeRDP_SoftwareGdi, TRUE) &&
        freerdp_settings_set_bool(s, FreeRDP_NetworkAutoDetect, TRUE) &&
        freerdp_settings_set_bool(s, FreeRDP_SupportDisplayControl, TRUE) &&
        freerdp_settings_set_bool(s, FreeRDP_DynamicResolutionUpdate, TRUE) &&
        freerdp_settings_set_bool(s, FreeRDP_RedirectClipboard, con.portapapeles) &&
        freerdp_settings_set_bool(s, FreeRDP_AudioPlayback, con.sonido) &&
        freerdp_settings_set_bool(s, FreeRDP_UnicodeInput, TRUE) &&
        /* Codificación moderna (progresiva y RemoteFX). H.264 no: la distribución no lo lleva de serie. */
        freerdp_settings_set_bool(s, FreeRDP_SupportGraphicsPipeline, TRUE) &&
        freerdp_settings_set_bool(s, FreeRDP_RemoteFxCodec, TRUE) &&
        freerdp_settings_set_bool(s, FreeRDP_GfxH264, FALSE);
    free(u);
    free(d);
    return bien;
}

/* ------------------------------------------------------------------ teclado, ratón y órdenes */

static void raton(int x, int y, int b)
{
    static int antes_b;
    static const struct { int bit; UINT16 f; } normales[] = {
        { 1, PTR_FLAGS_BUTTON1 }, { 2, PTR_FLAGS_BUTTON3 }, { 4, PTR_FLAGS_BUTTON2 } };
    UINT16 px = (UINT16)(x < 0 ? 0 : x), py = (UINT16)(y < 0 ? 0 : y);
    rdpInput *in = ctx->input;
    (void)freerdp_input_send_mouse_event(in, PTR_FLAGS_MOVE, px, py);
    for (int i = 0; i < 3; i++)
        if ((b ^ antes_b) & normales[i].bit)
            (void)freerdp_input_send_mouse_event(
                in, normales[i].f | (b & normales[i].bit ? PTR_FLAGS_DOWN : 0), px, py);
    for (int i = 0; i < 2; i++)
        if ((b ^ antes_b) & (8 << i))
            (void)freerdp_input_send_extended_mouse_event(
                in, (i ? PTR_XFLAGS_BUTTON2 : PTR_XFLAGS_BUTTON1) | (b & (8 << i) ? PTR_XFLAGS_DOWN : 0), px, py);
    antes_b = b;
}

static void rueda(UINT16 eje, int d, UINT16 x, UINT16 y)
{
    while (d) {
        int paso = d > 120 ? 120 : d < -120 ? -120 : d;
        UINT16 f = paso > 0 ? (UINT16)paso : (UINT16)(PTR_FLAGS_WHEEL_NEGATIVE | ((0x100 + paso) & 0xff));
        (void)freerdp_input_send_mouse_event(ctx->input, eje | f, x, y);
        d -= paso;
    }
}

static void tecla(int evdev, bool abajo)
{
    if (evdev == 119) {             /* Pausa: tiene una secuencia propia */
        if (abajo)
            (void)freerdp_input_send_keyboard_pause_event(ctx->input);
        return;
    }
    DWORD vk = GetVirtualKeyCodeFromKeycode((DWORD)evdev, WINPR_KEYCODE_TYPE_EVDEV);
    DWORD sc = GetVirtualScanCodeFromVirtualKeyCode(vk, WINPR_KBD_TYPE_IBM_ENHANCED);
    if (sc)
        (void)freerdp_input_send_keyboard_event_ex(ctx->input, abajo, FALSE, sc);
}

static void atender(const char *o)
{
    const char *a;
    int n[4] = { 0 };
    if ((a = es(o, "raton"))) {
        if (sscanf(a, "%d %d %d", &n[0], &n[1], &n[2]) == 3)
            raton(n[0], n[1], n[2]);
    } else if ((a = es(o, "rueda"))) {
        if (sscanf(a, "%d %d %d %d", &n[0], &n[1], &n[2], &n[3]) == 4) {
            rueda(PTR_FLAGS_WHEEL, n[2], (UINT16)n[0], (UINT16)n[1]);
            rueda(PTR_FLAGS_HWHEEL, -n[3], (UINT16)n[0], (UINT16)n[1]);
        }
    } else if ((a = es(o, "tecla"))) {
        unsigned ks;
        if (sscanf(a, "%d %u %d", &n[0], &ks, &n[1]) == 3)
            tecla(n[0], n[1] != 0);
    } else if ((a = es(o, "bloqueos"))) {
        if (sscanf(a, "%d %d", &n[0], &n[1]) == 2)
            (void)freerdp_input_send_synchronize_event(
                ctx->input, (n[0] ? KBD_SYNC_CAPS_LOCK : 0) | (n[1] ? KBD_SYNC_NUM_LOCK : 0));
    } else if ((a = es(o, "tamano"))) {
        if (sscanf(a, "%d %d", &n[0], &n[1]) == 2 && n[0] >= 200 && n[1] >= 200 && n[0] <= 8192 && n[1] <= 8192) {
            pthread_mutex_lock(&cerrojo);
            quiere_an = n[0] & ~1;
            quiere_al = n[1];
            pedir_tamano();
            pthread_mutex_unlock(&cerrojo);
        }
    } else if ((a = es(o, "texto"))) {
        if (con.portapapeles)
            poner_texto(a);
    } else if (es(o, "listo"))
        soltar_zona(true);
}

static void *hilo_ordenes(void *x)
{
    (void)x;
    char *o;
    while ((o = esperar_orden())) {
        const char *a;
        pthread_mutex_lock(&cerrojo);
        bool ya = conectado;
        if ((a = es(o, "acepto"))) {
            acepto = atoi(a) != 0;
            pthread_cond_signal(&respuesta);
        } else if (orden_de_datos(o) && es(o, "clave")) {
            clave_nueva = 1;
            pthread_cond_signal(&respuesta);
        }
        pthread_mutex_unlock(&cerrojo);
        if (ya)
            atender(o);
    }
    _exit(0);                       /* la ventana se ha cerrado */
}

static void contar_fallo(UINT32 e)
{
    const char *cod = "otro";
    switch (e) {
    case FREERDP_ERROR_CONNECT_LOGON_FAILURE:
    case FREERDP_ERROR_CONNECT_WRONG_PASSWORD:
    case FREERDP_ERROR_AUTHENTICATION_FAILED:
    case FREERDP_ERROR_CONNECT_NO_OR_MISSING_CREDENTIALS:
        cod = "clave";
        break;
    case FREERDP_ERROR_CONNECT_ACCOUNT_LOCKED_OUT:
        cod = "bloqueada";
        break;
    case FREERDP_ERROR_CONNECT_PASSWORD_EXPIRED:
    case FREERDP_ERROR_CONNECT_PASSWORD_CERTAINLY_EXPIRED:
    case FREERDP_ERROR_CONNECT_PASSWORD_MUST_CHANGE:
        cod = "caducada";
        break;
    case FREERDP_ERROR_CONNECT_ACCOUNT_DISABLED:
    case FREERDP_ERROR_CONNECT_ACCOUNT_RESTRICTION:
    case FREERDP_ERROR_CONNECT_ACCOUNT_EXPIRED:
    case FREERDP_ERROR_CONNECT_ACCESS_DENIED:
        cod = "permiso";
        break;
    case FREERDP_ERROR_DNS_ERROR:
    case FREERDP_ERROR_DNS_NAME_NOT_FOUND:
        cod = "nombre";
        break;
    case FREERDP_ERROR_CONNECT_FAILED:
    case FREERDP_ERROR_CONNECT_TRANSPORT_FAILED:
    case FREERDP_ERROR_CONNECT_ACTIVATION_TIMEOUT:
        cod = "red";
        break;
    }
    fallo(cert_rechazado ? "certificado" : cod, freerdp_get_last_error_string(e));
}

int main(void)
{
    preparar_motor();
    if (!leer_datos())
        return 1;
    WLog_SetLogLevel(WLog_GetRoot(), WLOG_ERROR);
    /* Almacén propio de certificados (vacío): decide siempre la ventana, no lo aceptado en otras apps. */
    if (!freerdp_setApplicationDetails("oliba", "remote", -1))
        return 1;
    RDP_CLIENT_ENTRY_POINTS ep = { .Size = sizeof ep, .Version = RDP_CLIENT_INTERFACE_VERSION,
                                   .ContextSize = sizeof(Contexto), .ClientNew = cliente_nuevo };
    if (!(ctx = freerdp_client_context_new(&ep)) || !ajustes(ctx->settings)) {
        fallo("otro", "No se pudo preparar la conexión");
        return 1;
    }
    pthread_t h;
    if (pthread_create(&h, NULL, hilo_ordenes, NULL))
        return 1;

    freerdp *inst = ctx->instance;
    if (!freerdp_connect(inst)) {
        contar_fallo(freerdp_get_last_error(ctx));
        _exit(1);
    }
    while (!freerdp_shall_disconnect_context(ctx)) {
        HANDLE hs[MAXIMUM_WAIT_OBJECTS];
        DWORD n = freerdp_get_event_handles(ctx, hs, MAXIMUM_WAIT_OBJECTS);
        if (!n || WaitForMultipleObjects(n, hs, FALSE, INFINITE) == WAIT_FAILED || !freerdp_check_event_handles(ctx))
            break;
    }
    UINT32 info = freerdp_error_info(inst);
    if (info == ERRINFO_DISCONNECTED_BY_OTHER_CONNECTION)
        fallo("otra", freerdp_get_error_info_string(info));
    else if (info == ERRINFO_SERVER_INSUFFICIENT_PRIVILEGES || info == ERRINFO_SERVER_DENIED_CONNECTION)
        fallo("permiso", freerdp_get_error_info_string(info));
    else
        avisar("fin");
    _exit(0);                       /* el sistema recoge la memoria y los hilos */
}
