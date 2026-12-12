import bb.cascades 1.4
Sheet {
    id: sheet
    property variant api
    peekEnabled: false
    Page {
        actionBarVisibility: ChromeVisibility.Hidden
        titleBar: TitleBar {
            title: qsTr("Workshop")
            dismissAction: ActionItem { title: qsTr("Close"); onTriggered: sheet.close() }
        }
        WorkshopPanel { api: sheet.api; tab: "device" }
    }
}
