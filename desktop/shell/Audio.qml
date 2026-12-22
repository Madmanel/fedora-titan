pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Pipewire

Singleton {
    readonly property var sink: Pipewire.defaultAudioSink
    readonly property bool available: !!sink && sink.ready && !!sink.audio
    readonly property real volume: available ? sink.audio.volume : 0
    readonly property bool muted: available ? sink.audio.muted : false
    readonly property string icon: muted || volume === 0 ? "audio-volume-muted-symbolic"
        : volume < 0.34 ? "audio-volume-low-symbolic"
        : volume < 0.67 ? "audio-volume-medium-symbolic" : "audio-volume-high-symbolic"
    function set(v) { if (available) { sink.audio.muted = false; sink.audio.volume = Math.max(0, Math.min(1, v)) } }
    function toggleMute() { if (available) sink.audio.muted = !sink.audio.muted }
    PwObjectTracker { objects: [Pipewire.defaultAudioSink] }
}
