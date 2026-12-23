import QtQuick

// Fondo de pantalla con el mínimo de memoria y sin perder calidad:
// se decodifica a su tamaño real y solo si es mayor que la pantalla se reduce al
// tamaño de esta (recortado). Antes se pedía siempre el ancho de la pantalla y Qt
// ampliaba en memoria las imágenes pequeñas (1672 px → 3440 px: ~20 MB de más).
Image {
    id: fondo
    property bool reducida: false
    fillMode: Image.PreserveAspectCrop
    asynchronous: true
    cache: false
    sourceSize: reducida ? Qt.size(width, height) : undefined
    onSourceChanged: reducida = false
    onStatusChanged: if (status === Image.Ready && !reducida && width > 0
                         && (implicitWidth > width * 1.05 || implicitHeight > height * 1.05))
                         reducida = true
}
