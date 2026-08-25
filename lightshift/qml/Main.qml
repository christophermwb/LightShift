import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: window

    title: "LightShift"
    minimumWidth: Kirigami.Units.gridUnit * 30
    minimumHeight: Kirigami.Units.gridUnit * 32
    width: Kirigami.Units.gridUnit * 36
    height: Kirigami.Units.gridUnit * 44

    // Keeps the "now" marker and the live readout moving.
    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: lightShift.tick()
    }

    footer: Controls.ToolBar {
        visible: lightShift.dirty
        RowLayout {
            anchors.fill: parent
            Kirigami.InlineMessage {
                Layout.fillWidth: true
                visible: true
                type: Kirigami.MessageType.Information
                text: "Unapplied changes"
            }
            Controls.Button {
                text: "Revert"
                icon.name: "edit-undo"
                onClicked: lightShift.revert()
            }
            Controls.Button {
                text: "Apply"
                icon.name: "dialog-ok-apply"
                highlighted: true
                onClicked: lightShift.apply()
            }
        }
    }

    pageStack.initialPage: Kirigami.ScrollablePage {
        title: "LightShift"

        actions: [
            Kirigami.Action {
                text: "Reload"
                icon.name: "view-refresh"
                onTriggered: lightShift.reload()
            }
        ]

        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing

            Kirigami.InlineMessage {
                Layout.fillWidth: true
                visible: !lightShift.nightlight.connected
                type: Kirigami.MessageType.Error
                text: "Not connected to KWin's Night Light service. Settings can still be edited, but the live readout below is unavailable."
            }

            Kirigami.InlineMessage {
                Layout.fillWidth: true
                visible: lightShift.constantMode
                type: Kirigami.MessageType.Warning
                text: "Night Light is set to hold one temperature all day, so the schedule below will not run. Switch to a schedule to use it."
                actions: [
                    Kirigami.Action {
                        text: "Use a schedule"
                        icon.name: "clock"
                        onTriggered: lightShift.useSchedule()
                    }
                ]
            }

            // ---- master switch + live state ----------------------------
            Kirigami.AbstractCard {
                Layout.fillWidth: true
                contentItem: RowLayout {
                    spacing: Kirigami.Units.largeSpacing

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Kirigami.Heading {
                            level: 3
                            text: "Night Light"
                        }
                        Controls.Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            opacity: 0.7
                            text: lightShift.active
                                  ? lightShift.sourceSummary
                                  : "Screen stays at its normal colour"
                        }
                    }

                    ColumnLayout {
                        spacing: 0
                        Kirigami.Heading {
                            Layout.alignment: Qt.AlignRight
                            level: 2
                            text: lightShift.nightlight.connected
                                  ? lightShift.nightlight.currentTemperature + " K"
                                  : "—"
                        }
                        Controls.Label {
                            Layout.alignment: Qt.AlignRight
                            opacity: 0.7
                            font: Kirigami.Theme.smallFont
                            text: "on screen now"
                        }
                    }

                    Controls.Switch {
                        checked: lightShift.active
                        onToggled: lightShift.active = checked
                    }
                }
            }

            // ---- the curve ---------------------------------------------
            Kirigami.AbstractCard {
                Layout.fillWidth: true
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing

                    RowLayout {
                        Layout.fillWidth: true
                        Kirigami.Heading {
                            Layout.fillWidth: true
                            level: 4
                            text: "Through the day"
                        }
                        Controls.Label {
                            opacity: 0.7
                            font: Kirigami.Theme.smallFont
                            text: lightShift.projectedTemperature + " K at this hour"
                        }
                    }

                    CurveChart {
                        Layout.fillWidth: true
                        points: lightShift.curve
                        nowHour: lightShift.nowHour
                        dayTemp: lightShift.dayTemp
                        nightTemp: lightShift.nightTemp
                        opacity: lightShift.active ? 1.0 : 0.45
                    }

                    Controls.Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        opacity: 0.7
                        font: Kirigami.Theme.smallFont
                        text: lightShift.scheduleSummary
                    }
                }
            }

            // ---- temperatures -------------------------------------------
            Kirigami.FormLayout {
                Layout.fillWidth: true

                Kirigami.Separator {
                    Kirigami.FormData.isSection: true
                    Kirigami.FormData.label: "Temperature"
                }

                RowLayout {
                    Kirigami.FormData.label: "Day:"
                    Controls.Slider {
                        Layout.fillWidth: true
                        from: 2000; to: 6500; stepSize: 100
                        snapMode: Controls.Slider.SnapAlways
                        value: lightShift.dayTemp
                        onMoved: lightShift.dayTemp = value
                    }
                    Controls.Label {
                        Layout.minimumWidth: Kirigami.Units.gridUnit * 3.5
                        horizontalAlignment: Text.AlignRight
                        text: lightShift.dayTemp + " K"
                    }
                    Controls.Button {
                        icon.name: "view-preview"
                        display: Controls.AbstractButton.IconOnly
                        text: "Preview day temperature"
                        Controls.ToolTip.text: text
                        Controls.ToolTip.visible: hovered
                        onClicked: lightShift.preview(lightShift.dayTemp)
                    }
                }

                RowLayout {
                    Kirigami.FormData.label: "Night:"
                    Controls.Slider {
                        Layout.fillWidth: true
                        from: 1000; to: 6500; stepSize: 100
                        snapMode: Controls.Slider.SnapAlways
                        value: lightShift.nightTemp
                        onMoved: lightShift.nightTemp = value
                    }
                    Controls.Label {
                        Layout.minimumWidth: Kirigami.Units.gridUnit * 3.5
                        horizontalAlignment: Text.AlignRight
                        text: lightShift.nightTemp + " K"
                    }
                    Controls.Button {
                        icon.name: "view-preview"
                        display: Controls.AbstractButton.IconOnly
                        text: "Preview night temperature"
                        Controls.ToolTip.text: text
                        Controls.ToolTip.visible: hovered
                        onClicked: lightShift.preview(lightShift.nightTemp)
                    }
                }

                Controls.Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    opacity: 0.7
                    font: Kirigami.Theme.smallFont
                    text: "Preview shows a temperature for about 15 seconds, then returns."
                }

                // ---- schedule ------------------------------------------
                Kirigami.Separator {
                    Kirigami.FormData.isSection: true
                    Kirigami.FormData.label: "Schedule"
                }

                Controls.RadioButton {
                    Kirigami.FormData.label: "Base on:"
                    text: "Sunrise and sunset"
                    checked: !lightShift.useCustomTimes
                    onToggled: if (checked) lightShift.useCustomTimes = false
                }

                Controls.RadioButton {
                    text: "Times I choose"
                    checked: lightShift.useCustomTimes
                    onToggled: if (checked) lightShift.useCustomTimes = true
                }

                // -- location mode --
                Controls.CheckBox {
                    Kirigami.FormData.label: "Location:"
                    visible: !lightShift.useCustomTimes
                    text: "Detect automatically"
                    checked: lightShift.autoLocation
                    onToggled: lightShift.autoLocation = checked
                }

                RowLayout {
                    Kirigami.FormData.label: "Coordinates:"
                    visible: !lightShift.useCustomTimes && !lightShift.autoLocation
                    Controls.TextField {
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                        text: lightShift.latitudeText
                        validator: DoubleValidator {
                            bottom: -90; top: 90
                            decimals: 5
                            notation: DoubleValidator.StandardNotation
                        }
                        onEditingFinished: lightShift.latitudeText = text
                    }
                    Controls.Label { text: "lat" }
                    Controls.TextField {
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                        text: lightShift.longitudeText
                        validator: DoubleValidator {
                            bottom: -180; top: 180
                            decimals: 5
                            notation: DoubleValidator.StandardNotation
                        }
                        onEditingFinished: lightShift.longitudeText = text
                    }
                    Controls.Label { text: "lon" }
                }

                Controls.Label {
                    Kirigami.FormData.label: ""
                    visible: !lightShift.useCustomTimes
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    opacity: 0.7
                    font: Kirigami.Theme.smallFont
                    text: "The ramp length follows civil twilight at your latitude and cannot be changed in this mode."
                }

                // -- custom times mode --
                Controls.TextField {
                    Kirigami.FormData.label: "Start warming:"
                    visible: lightShift.useCustomTimes
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                    text: lightShift.sunsetStart
                    inputMask: "99:99"
                    onEditingFinished: lightShift.sunsetStart = text
                }

                Controls.TextField {
                    Kirigami.FormData.label: "Start cooling:"
                    visible: lightShift.useCustomTimes
                    Layout.preferredWidth: Kirigami.Units.gridUnit * 6
                    text: lightShift.sunriseStart
                    inputMask: "99:99"
                    onEditingFinished: lightShift.sunriseStart = text
                }

                RowLayout {
                    Kirigami.FormData.label: "Ramp over:"
                    visible: lightShift.useCustomTimes
                    Controls.Slider {
                        Layout.fillWidth: true
                        // from:5 rather than 1 so the snap grid lands on round
                        // numbers: 5, 10 ... 90, 120. Starting at 1 offset it
                        // by one and put 90 out of reach.
                        from: 5; to: 240; stepSize: 5
                        snapMode: Controls.Slider.SnapAlways
                        value: lightShift.transitionMinutes
                        onMoved: lightShift.transitionMinutes = value
                    }
                    Controls.SpinBox {
                        Layout.preferredWidth: Kirigami.Units.gridUnit * 5
                        from: 5; to: 240; stepSize: 5
                        editable: true
                        value: lightShift.transitionMinutes
                        onValueModified: lightShift.transitionMinutes = value
                    }
                    Controls.Label { text: "min" }
                }
            }
        }
    }

    Connections {
        target: lightShift
        function onSaved() {
            window.showPassiveNotification("Applied", "short");
        }
    }
}
