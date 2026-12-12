import bb.cascades 1.4

Sheet {
    id: sheet
    property variant task
    peekEnabled: false
    Page {
        titleBar: TitleBar {
            title: sheet.task ? sheet.task.title : qsTr("Assignment")
            dismissAction: ActionItem { title: qsTr("Done"); onTriggered: sheet.close() }
        }
        ScrollView {
            Container {
                background: Color.create("#121212")
                leftPadding: 20
                rightPadding: 20
                topPadding: 20
                Label {
                    text: sheet.task ? sheet.task.provider + " · " + sheet.task.status : ""
                    textStyle.color: Color.create("#a78bfa")
                }
                Label {
                    text: sheet.task ? sheet.task.instruction : ""
                    textFormat: TextFormat.Plain
                    multiline: true
                    textStyle.color: Color.White
                }
                Label {
                    text: sheet.task ? (sheet.task.error || sheet.task.result || sheet.task.phase || qsTr("Waiting for the worker…")) : ""
                    textFormat: TextFormat.Plain
                    multiline: true
                    textStyle.color: Color.create("#c9d2df")
                }
            }
        }
    }
}
