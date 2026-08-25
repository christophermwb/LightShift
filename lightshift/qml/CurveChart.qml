import QtQuick
import org.kde.kirigami as Kirigami

// The day's colour-temperature curve, tinted with the colour each temperature
// actually produces, plus a marker for the current time.
Item {
    id: root

    property var points: []
    property real nowHour: 0
    property int dayTemp: 6500
    property int nightTemp: 3300

    implicitHeight: Kirigami.Units.gridUnit * 11

    onPointsChanged: canvas.requestPaint()
    onNowHourChanged: canvas.requestPaint()
    onDayTempChanged: canvas.requestPaint()
    onNightTempChanged: canvas.requestPaint()

    // Approximate sRGB for a black-body temperature (Tanner Helland's fit).
    // Only used for the fill tint, so approximate is fine.
    function kelvinColor(k) {
        const t = k / 100;
        let r, g, b;
        if (t <= 66) {
            r = 255;
            g = 99.4708025861 * Math.log(t) - 161.1195681661;
        } else {
            r = 329.698727446 * Math.pow(t - 60, -0.1332047592);
            g = 288.1221695283 * Math.pow(t - 60, -0.0755148492);
        }
        if (t >= 66) b = 255;
        else if (t <= 19) b = 0;
        else b = 138.5177312231 * Math.log(t - 10) - 305.0447927307;
        const c = v => Math.max(0, Math.min(255, v)) / 255;
        return Qt.rgba(c(r), c(g), c(b), 1);
    }

    Canvas {
        id: canvas
        anchors.fill: parent
        renderStrategy: Canvas.Cooperative

        readonly property int padL: Kirigami.Units.gridUnit * 3
        readonly property int padR: Kirigami.Units.gridUnit
        readonly property int padT: Kirigami.Units.smallSpacing * 2
        readonly property int padB: Kirigami.Units.gridUnit * 1.6

        onPaint: {
            const ctx = getContext("2d");
            ctx.reset();
            const W = width, H = height;
            const x0 = padL, x1 = W - padR;
            const y0 = padT, y1 = H - padB;
            const plotW = x1 - x0, plotH = y1 - y0;
            if (plotW <= 0 || plotH <= 0) return;

            // Fixed scale: the full range KWin accepts, so the curve's height
            // is comparable between settings rather than auto-rescaling.
            const tMin = 1000, tMax = 6500;
            const xOf = h => x0 + (h / 24) * plotW;
            const yOf = k => y1 - ((k - tMin) / (tMax - tMin)) * plotH;

            const grid = Kirigami.Theme.textColor;
            ctx.strokeStyle = Qt.rgba(grid.r, grid.g, grid.b, 0.12);
            ctx.fillStyle = Qt.rgba(grid.r, grid.g, grid.b, 0.55);
            ctx.lineWidth = 1;
            ctx.font = (Kirigami.Theme.defaultFont.pointSize * 0.85) + "pt sans-serif";

            // Hour gridlines every 3 h, labelled every 6 h.
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            for (let h = 0; h <= 24; h += 3) {
                const x = Math.round(xOf(h)) + 0.5;
                ctx.beginPath();
                ctx.moveTo(x, y0);
                ctx.lineTo(x, y1);
                ctx.stroke();
                if (h % 6 === 0 && h < 24) {
                    ctx.fillText(("0" + h).slice(-2) + ":00", x, y1 + 4);
                }
            }

            // Temperature gridlines.
            ctx.textAlign = "right";
            ctx.textBaseline = "middle";
            for (const k of [2000, 3000, 4000, 5000, 6500]) {
                const y = Math.round(yOf(k)) + 0.5;
                ctx.beginPath();
                ctx.moveTo(x0, y);
                ctx.lineTo(x1, y);
                ctx.stroke();
                ctx.fillText(k + "K", x0 - 6, y);
            }

            if (!root.points || root.points.length < 2) return;

            // Fill under the curve with a gradient between the two tints.
            const grad = ctx.createLinearGradient(0, yOf(root.dayTemp), 0, yOf(root.nightTemp));
            const warm = root.kelvinColor(root.nightTemp);
            const cool = root.kelvinColor(root.dayTemp);
            grad.addColorStop(0, Qt.rgba(cool.r, cool.g, cool.b, 0.30));
            grad.addColorStop(1, Qt.rgba(warm.r, warm.g, warm.b, 0.45));

            ctx.beginPath();
            ctx.moveTo(xOf(root.points[0].x), y1);
            for (const p of root.points) ctx.lineTo(xOf(p.x), yOf(p.y));
            ctx.lineTo(xOf(root.points[root.points.length - 1].x), y1);
            ctx.closePath();
            ctx.fillStyle = grad;
            ctx.fill();

            // The curve itself.
            ctx.beginPath();
            ctx.moveTo(xOf(root.points[0].x), yOf(root.points[0].y));
            for (const p of root.points) ctx.lineTo(xOf(p.x), yOf(p.y));
            ctx.strokeStyle = Kirigami.Theme.highlightColor;
            ctx.lineWidth = 2;
            ctx.lineJoin = "round";
            ctx.stroke();

            // Now marker.
            const nx = Math.round(xOf(root.nowHour)) + 0.5;
            ctx.setLineDash([3, 3]);
            ctx.beginPath();
            ctx.moveTo(nx, y0);
            ctx.lineTo(nx, y1);
            ctx.strokeStyle = Kirigami.Theme.negativeTextColor;
            ctx.lineWidth = 1.5;
            ctx.stroke();
            ctx.setLineDash([]);
        }
    }

    Connections {
        target: Kirigami.Theme
        function onColorsChanged() { canvas.requestPaint(); }
    }
}
