import bb.cascades 1.4
Sheet {
    id: sheet
    property variant api
    signal startRequested(string cwd, string prompt, string provider)
    function show() { open(); }
    Page {
        actionBarVisibility: ChromeVisibility.Hidden
        titleBar: TitleBar {
            title: qsTr("New session")
            dismissAction: ActionItem { title: qsTr("Cancel"); onTriggered: sheet.close() }
            acceptAction: ActionItem {
                title: qsTr("Start")
                enabled: sheet.api ? !sheet.api.jobRunning : false
                onTriggered: {
                    if (!prompt.text.trim()) return;
                    sheet.startRequested("", prompt.text.trim(), "dsh");
                    sheet.close();
                }
            }
        }
        Container {
            background: Color.create("#121212")
            leftPadding: 20
            rightPadding: 20
            topPadding: 16
            Label { text: qsTr("What would you like to make?"); textStyle.color: Color.White }
            TextArea {
                id: prompt
                hintText: qsTr("Describe your native app or the change you need…")
                maximumLength: 8000
            }
            DropDown {
                title: qsTr("Model")
                Option { text: "flash"; value: "deepseek-flash"; selected: true }
                Option { text: "pro"; value: "deepseek-v4-pro" }
                onSelectedValueChanged: if (sheet.api && selectedValue) sheet.api.modelOverride = selectedValue
            }
        }
    }
}
