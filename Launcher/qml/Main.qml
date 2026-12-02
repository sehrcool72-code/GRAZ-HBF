// GRAZ HBF launcher UI. Backend: graz_launcher.py (context property "L").
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import QtMultimedia

ApplicationWindow {
    id: win
    width: 1280; height: 720
    minimumWidth: 1100; minimumHeight: 640
    visible: true
    color: "#000"
    title: "GRAZ HBF — Launcher (Beta)"
    flags: Qt.Window | Qt.FramelessWindowHint

    readonly property bool de: L.lang === "de"
    function t(a, b) { return de ? a : b }
    readonly property color red: "#d6232a"
    readonly property color dim: "#8c8c8c"
    readonly property string fDisplay: "Inter Display"
    readonly property string fText: "Inter"

    // ------------------------------------------------------------ background slideshow
    property var slides: ["bg_01.jpg", "bg_02.jpg", "bg_03.jpg", "bg_04.jpg", "bg_05.jpg", "bg_06.jpg", "bg_07.jpg"]
    property int slide: 0
    property bool frontA: true

    Item {
        id: bgRoot
        anchors.fill: parent
        Image {
            id: bgA
            anchors.fill: parent; fillMode: Image.PreserveAspectCrop; smooth: true
            source: assetsUrl + "bg/" + win.slides[0]
            opacity: win.frontA ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 1800; easing.type: Easing.InOutQuad } }
            transform: Scale { id: sA; origin.x: bgA.width * 0.55; origin.y: bgA.height * 0.45 }
        }
        Image {
            id: bgB
            anchors.fill: parent; fillMode: Image.PreserveAspectCrop; smooth: true
            opacity: win.frontA ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 1800; easing.type: Easing.InOutQuad } }
            transform: Scale { id: sB; origin.x: bgB.width * 0.45; origin.y: bgB.height * 0.5 }
        }
        NumberAnimation { id: kbA; target: sA; properties: "xScale,yScale"; from: 1.0; to: 1.09; duration: 11000; easing.type: Easing.Linear }
        NumberAnimation { id: kbB; target: sB; properties: "xScale,yScale"; from: 1.0; to: 1.09; duration: 11000; easing.type: Easing.Linear }
        Component.onCompleted: kbA.start()
    }
    Timer {
        interval: 9000; running: true; repeat: true
        onTriggered: {
            win.slide = (win.slide + 1) % win.slides.length
            if (win.frontA) { bgB.source = assetsUrl + "bg/" + win.slides[win.slide]; kbB.restart() }
            else { bgA.source = assetsUrl + "bg/" + win.slides[win.slide]; kbA.restart() }
            win.frontA = !win.frontA
        }
    }

    // darkening: left column, bottom, vignette, grain
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: "#f2000000" }
            GradientStop { position: 0.42; color: "#b0000000" }
            GradientStop { position: 0.75; color: "#30000000" }
            GradientStop { position: 1.0; color: "#70000000" }
        }
    }
    Rectangle {
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: parent.height * 0.45
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#00000000" }
            GradientStop { position: 1.0; color: "#e6000000" }
        }
    }
    Image { anchors.fill: parent; source: assetsUrl + "vignette.png"; opacity: 0.85 }
    Image {
        id: grain
        x: -64; y: -64; width: parent.width + 128; height: parent.height + 128
        source: assetsUrl + "grain.png"; fillMode: Image.Tile; opacity: 0.07; smooth: false
        Timer { interval: 70; running: true; repeat: true
            onTriggered: { grain.x = -Math.floor(Math.random() * 64); grain.y = -Math.floor(Math.random() * 64) } }
    }

    // power flicker: the station's lights dip, the logo glitches
    Rectangle { id: flick; anchors.fill: parent; color: "black"; opacity: 0 }
    property bool glitch: false
    SequentialAnimation {
        id: flickerAnim
        NumberAnimation { target: flick; property: "opacity"; to: 0.75; duration: 40 }
        PropertyAction { target: win; property: "glitch"; value: true }
        NumberAnimation { target: flick; property: "opacity"; to: 0.15; duration: 60 }
        NumberAnimation { target: flick; property: "opacity"; to: 0.85; duration: 50 }
        PauseAnimation { duration: 70 }
        NumberAnimation { target: flick; property: "opacity"; to: 0.0; duration: 220 }
        PropertyAction { target: win; property: "glitch"; value: false }
    }
    Timer {
        interval: 6000; running: true; repeat: true
        onTriggered: { interval = 5000 + Math.random() * 9000; flickerAnim.restart() }
    }

    // ------------------------------------------------------------ music
    MediaPlayer {
        id: music
        source: assetsUrl + "music.ogg"
        loops: MediaPlayer.Infinite
        audioOutput: AudioOutput { volume: L.musicOn ? 0.32 : 0.0; Behavior on volume { NumberAnimation { duration: 800 } } }
        Component.onCompleted: play()
    }

    // ------------------------------------------------------------ title bar
    Item {
        id: titleBar
        anchors.left: parent.left; anchors.right: parent.right; height: 40
        DragHandler { target: null; onActiveChanged: if (active) win.startSystemMove() }
        Row {
            anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
            spacing: 6
            BarButton { label: "DE"; active: win.de; onClicked: L.setLang("de") }
            BarButton { label: "EN"; active: !win.de; onClicked: L.setLang("en") }
            Item { width: 10; height: 1 }
            BarButton { label: L.musicOn ? "♪" : "♪̸"; tip: t("Musik", "Music"); active: L.musicOn; onClicked: L.setMusicOn(!L.musicOn) }
            BarButton { label: "—"; onClicked: win.showMinimized() }
            BarButton { label: "✕"; hoverRed: true; onClicked: Qt.quit() }
        }
    }

    // ------------------------------------------------------------ left column
    ColumnLayout {
        id: left
        anchors.left: parent.left; anchors.leftMargin: 72
        anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: 12
        width: 470
        spacing: 0

        Item {
            Layout.preferredWidth: 470; Layout.preferredHeight: 105
            Image { anchors.fill: parent; source: assetsUrl + "logo_clean.png"; fillMode: Image.PreserveAspectFit; visible: !win.glitch; smooth: true; mipmap: true }
            Image { anchors.fill: parent; source: assetsUrl + "logo_glitch.png"; fillMode: Image.PreserveAspectFit; visible: win.glitch; smooth: true; mipmap: true }
        }
        RowLayout {
            Layout.topMargin: 18; spacing: 14
            Rectangle {
                implicitWidth: betaText.implicitWidth + 22; implicitHeight: 26
                color: "transparent"; border.color: win.red; border.width: 1
                Text { id: betaText; anchors.centerIn: parent; text: "BETA"; color: win.red
                       font.family: win.fText; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 4 }
            }
            Text { text: t("2-SPIELER-ONLINE-KOOP", "2-PLAYER ONLINE CO-OP"); color: win.dim
                   font.family: win.fText; font.pixelSize: 12; font.letterSpacing: 3 }
        }
        Text {
            Layout.topMargin: 34; Layout.preferredWidth: 470
            text: t("Krampusnacht. Der letzte Zug ist weg.\nDann gehen die Lichter aus.",
                    "Krampus night. The last train is gone.\nThen the lights go out.")
            color: "#e8e8e8"; wrapMode: Text.WordWrap; lineHeight: 1.15
            font.family: win.fDisplay; font.pixelSize: 26; font.weight: Font.Light
        }
        Text {
            Layout.topMargin: 10; Layout.preferredWidth: 470
            text: t("Es kennt die Stimme deines besten Freundes.", "It knows your best friend's voice.")
            color: win.dim; font.family: win.fText; font.pixelSize: 14; font.italic: true
        }

        // primary button
        Item {
            id: play
            Layout.topMargin: 44; Layout.preferredWidth: 380; Layout.preferredHeight: 66
            readonly property bool busy: ["checking", "verifying", "installing", "running"].indexOf(L.state) >= 0
            readonly property string label: {
                switch (L.state) {
                case "installed": case "dev": return t("SPIELEN", "PLAY")
                case "notinstalled": return t("INSTALLIEREN", "INSTALL")
                case "update": return t("AKTUALISIEREN", "UPDATE")
                case "downloading": return t("ABBRECHEN", "CANCEL")
                case "verifying": return t("PRÜFE…", "VERIFYING…")
                case "installing": return t("INSTALLIERE…", "INSTALLING…")
                case "running": return t("LÄUFT…", "RUNNING…")
                case "checking": return t("SUCHE…", "CHECKING…")
                default: return t("ERNEUT VERSUCHEN", "RETRY")
                }
            }
            Rectangle {
                id: playBg
                anchors.fill: parent
                color: hover.hovered && !play.busy ? "#ffffff" : "#14ffffff"
                border.color: hover.hovered ? "#ffffff" : "#80ffffff"; border.width: 1
                Behavior on color { ColorAnimation { duration: 160 } }
            }
            Rectangle { anchors.left: parent.left; anchors.bottom: parent.bottom; height: 2
                        width: hover.hovered ? parent.width : 64; color: win.red
                        Behavior on width { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } } }
            Text {
                anchors.centerIn: parent
                text: play.label
                color: hover.hovered && !play.busy ? "#000" : "#fff"
                font.family: win.fText; font.pixelSize: 20; font.weight: Font.DemiBold; font.letterSpacing: 7
                Behavior on color { ColorAnimation { duration: 160 } }
            }
            HoverHandler { id: hover; cursorShape: play.busy ? Qt.BusyCursor : Qt.PointingHandCursor }
            TapHandler { enabled: !play.busy; onTapped: L.primaryAction() }
        }
        // progress
        Item {
            Layout.topMargin: 14; Layout.preferredWidth: 380; Layout.preferredHeight: 2
            visible: ["downloading", "verifying", "installing"].indexOf(L.state) >= 0
            Rectangle { anchors.fill: parent; color: "#33ffffff" }
            Rectangle { height: parent.height; width: parent.width * L.progress; color: win.red
                        Behavior on width { NumberAnimation { duration: 200 } } }
        }
        Text {
            Layout.topMargin: 12; Layout.preferredWidth: 470
            text: L.statusText; color: L.state === "error" ? "#ff6b6b" : "#bdbdbd"; wrapMode: Text.WordWrap
            font.family: win.fText; font.pixelSize: 13
        }
        Text {
            Layout.topMargin: 4; visible: L.speedText.length > 0
            text: L.speedText; color: win.dim; font.family: win.fText; font.pixelSize: 12
        }
        RowLayout {
            Layout.topMargin: 30; spacing: 26
            LinkButton { label: t("EINSTELLUNGEN", "SETTINGS"); onClicked: settings.open() }
            LinkButton { label: t("ORDNER", "FOLDER"); onClicked: L.openInstallDir() }
            LinkButton { label: "GITHUB"; visible: L.repo.length > 0; onClicked: L.openRepo() }
            LinkButton { label: t("AKTUALISIEREN", "REFRESH"); onClicked: L.checkUpdates() }
        }
    }

    // ------------------------------------------------------------ news panel
    Rectangle {
        id: newsPanel
        anchors.right: parent.right; anchors.rightMargin: 48
        anchors.top: parent.top; anchors.topMargin: 92
        anchors.bottom: parent.bottom; anchors.bottomMargin: 86
        width: 360
        color: "#99000000"; border.color: "#26ffffff"; border.width: 1
        Text { id: newsHead; x: 24; y: 22; text: t("NEUIGKEITEN", "NEWS"); color: "#fff"
               font.family: win.fText; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 4 }
        Rectangle { x: 24; anchors.top: newsHead.bottom; anchors.topMargin: 10; width: 28; height: 2; color: win.red }
        ListView {
            anchors.fill: parent; anchors.topMargin: 66; anchors.margins: 24
            clip: true; spacing: 26
            model: L.news
            delegate: Column {
                width: ListView.view.width; spacing: 6
                Text { text: modelData.date || ""; color: win.dim; font.family: win.fText; font.pixelSize: 11; font.letterSpacing: 2 }
                Text { width: parent.width; text: modelData.title || ""; color: "#fff"; wrapMode: Text.WordWrap
                       font.family: win.fDisplay; font.pixelSize: 18; font.weight: Font.Light }
                Text { width: parent.width; text: modelData.body || ""; color: "#b8b8b8"; wrapMode: Text.WordWrap
                       textFormat: Text.MarkdownText; maximumLineCount: 7; elide: Text.ElideRight
                       font.family: win.fText; font.pixelSize: 13; lineHeight: 1.2 }
            }
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        }
    }

    // ------------------------------------------------------------ footer
    Text {
        anchors.left: parent.left; anchors.leftMargin: 72; anchors.bottom: parent.bottom; anchors.bottomMargin: 26
        text: "Launcher " + L.launcherVersion + "  ·  " + t("Spiel ", "Game ") + (L.installedVersion || "—") + "  ·  " + L.platformName
        color: "#6f6f6f"; font.family: win.fText; font.pixelSize: 11; font.letterSpacing: 1
    }
    Text {
        anchors.right: parent.right; anchors.rightMargin: 48; anchors.bottom: parent.bottom; anchors.bottomMargin: 26
        text: t("Beta-Version · Fehler sind zu erwarten · Ingame-Grafik", "Beta build · expect bugs · in-engine graphics")
        color: "#6f6f6f"; font.family: win.fText; font.pixelSize: 11; font.letterSpacing: 1
    }

    // ------------------------------------------------------------ settings
    Popup {
        id: settings
        anchors.centerIn: parent
        width: 560; height: 430; modal: true; focus: true
        background: Rectangle { color: "#f20a0a0a"; border.color: "#40ffffff" }
        Overlay.modal: Rectangle { color: "#b0000000" }
        contentItem: ColumnLayout {
            spacing: 14
            Text { text: t("EINSTELLUNGEN", "SETTINGS"); color: "#fff"; font.family: win.fText; font.pixelSize: 13
                   font.weight: Font.DemiBold; font.letterSpacing: 4 }
            Rectangle { width: 28; height: 2; color: win.red }
            Field { title: t("Installationsordner", "Install folder"); id: fDir; value: L.installDir
                    action: t("ÄNDERN", "CHANGE"); onAct: folderDialog.open() }
            Field { title: t("GitHub-Repository (Besitzer/Name)", "GitHub repository (owner/name)"); id: fRepo; value: L.repo }
            Field { title: t("Zusätzliche Startparameter", "Extra launch arguments"); id: fArgs; value: L.extraArgs }
            CheckRow { label: t("Im Fenster starten", "Start windowed"); checked: L.windowed; onToggled: (v) => L.setWindowed(v) }
            Item { Layout.fillHeight: true }
            RowLayout {
                Layout.alignment: Qt.AlignRight; spacing: 22
                LinkButton { label: t("ABBRECHEN", "CANCEL"); onClicked: settings.close() }
                LinkButton {
                    label: t("SPEICHERN", "SAVE"); accent: true
                    onClicked: { L.setInstallDir(fDir.text); L.setExtraArgs(fArgs.text); L.setRepo(fRepo.text); settings.close() }
                }
            }
        }
    }
    FolderDialog {
        id: folderDialog
        onAccepted: fDir.text = selectedFolder.toString().replace("file://", "")
    }

    // ------------------------------------------------------------ components
    component BarButton: Item {
        id: bb
        property string label; property string tip; property bool active: false; property bool hoverRed: false
        signal clicked
        width: 34; height: 28
        Rectangle { anchors.fill: parent; color: bbh.hovered ? (bb.hoverRed ? win.red : "#26ffffff") : "transparent" }
        Text { anchors.centerIn: parent; text: bb.label; color: bb.active || bbh.hovered ? "#fff" : "#8a8a8a"
               font.family: win.fText; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 1 }
        HoverHandler { id: bbh; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: bb.clicked() }
        ToolTip.visible: bb.tip.length > 0 && bbh.hovered; ToolTip.text: bb.tip
    }
    component LinkButton: Item {
        id: lb
        property string label; property bool accent: false
        signal clicked
        implicitWidth: lbt.implicitWidth; implicitHeight: 22
        Text { id: lbt; text: lb.label; color: lbh.hovered ? "#fff" : (lb.accent ? win.red : "#9a9a9a")
               font.family: win.fText; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 3 }
        Rectangle { anchors.top: lbt.bottom; anchors.topMargin: 4; height: 1; width: lbh.hovered ? lbt.width : 0; color: win.red
                    Behavior on width { NumberAnimation { duration: 180 } } }
        HoverHandler { id: lbh; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: lb.clicked() }
    }
    component Field: ColumnLayout {
        id: fd
        property string title; property string value; property string action: ""
        property alias text: tf.text
        signal act
        Layout.fillWidth: true; spacing: 6
        Text { text: fd.title; color: "#9a9a9a"; font.family: win.fText; font.pixelSize: 12 }
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            TextField {
                id: tf; Layout.fillWidth: true; text: fd.value; color: "#fff"
                font.family: win.fText; font.pixelSize: 13; selectByMouse: true
                background: Rectangle { color: "#14ffffff"; border.color: tf.activeFocus ? "#ffffff" : "#33ffffff" }
            }
            LinkButton { visible: fd.action.length > 0; label: fd.action; onClicked: fd.act() }
        }
    }
    component CheckRow: RowLayout {
        id: cr
        property string label; property bool checked
        signal toggled(bool v)
        spacing: 12
        Rectangle { width: 16; height: 16; color: cr.checked ? win.red : "transparent"; border.color: "#80ffffff"
                    TapHandler { onTapped: cr.toggled(!cr.checked) } }
        Text { text: cr.label; color: "#ddd"; font.family: win.fText; font.pixelSize: 13
               TapHandler { onTapped: cr.toggled(!cr.checked) } }
    }
}
