import bb.cascades 1.4
Sheet {
    id: sheet
    function show() { open(); }
    property variant api
    Page {
        actionBarVisibility: ChromeVisibility.Hidden
        titleBar: TitleBar {
            title: qsTr("Workshop settings")
            dismissAction: ActionItem { title: qsTr("Close"); onTriggered: sheet.close() }
        }
        Container {
            background: Color.create("#121212")
            leftPadding: 20
            rightPadding: 20
            topPadding: 14
            Label { text: qsTr("Sound cues"); textStyle.color: Color.White }
            ToggleButton {
                checked: sheet.api ? sheet.api.soundCues : true
                onCheckedChanged: if (sheet.api) sheet.api.soundCues = checked
            }
            Label { text: qsTr("Your Workshop account protects chat, builds and device pairing."); textStyle.color: Color.create("#b8bfc5"); multiline: true }
            Button {
                text: qsTr("Log out")
                onClicked: { if (sheet.api) sheet.api.logout(); sheet.close(); }
            }
        }
    }
}
