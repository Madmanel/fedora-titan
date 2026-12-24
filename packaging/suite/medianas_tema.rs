//! Modo claro u oscuro y acento del escritorio (~/.config/qt-shell/theme.json), también con la app abierta.
use std::path::PathBuf;
use std::time::{Duration, SystemTime};

use slint::{Color, ComponentHandle, Timer, TimerMode};

use crate::{AppWindow, Tema};

fn archivo() -> PathBuf {
    PathBuf::from(std::env::var_os("HOME").unwrap_or_default()).join(".config/qt-shell/theme.json")
}

fn cambiado() -> Option<SystemTime> {
    std::fs::metadata(archivo()).and_then(|m| m.modified()).ok()
}

fn acento(texto: &str) -> Option<Color> {
    let hex = texto.strip_prefix('#').filter(|h| h.len() == 6)?;
    let n = u32::from_str_radix(hex, 16).ok()?;
    Some(Color::from_rgb_u8((n >> 16) as u8, (n >> 8) as u8, n as u8))
}

fn aplicar(ui: &AppWindow) {
    let Ok(texto) = std::fs::read_to_string(archivo()) else { return };
    let Ok(d) = serde_json::from_str::<serde_json::Value>(&texto) else { return };
    let tema = ui.global::<Tema>();
    tema.set_escritorio_oscuro(d["mode"] == "dark");
    if let Some(c) = d["accent"].as_str().and_then(acento) {
        tema.set_acento(c);
    }
}

/// Hay que conservar el temporizador que devuelve: al soltarlo se para.
pub fn seguir(ui: &AppWindow) -> Timer {
    aplicar(ui);
    let mut visto = cambiado();
    let debil = ui.as_weak();
    let t = Timer::default();
    t.start(TimerMode::Repeated, Duration::from_secs(1), move || {
        let ahora = cambiado();
        if ahora != visto {
            visto = ahora;
            if let Some(ui) = debil.upgrade() {
                aplicar(&ui);
            }
        }
    });
    t
}
