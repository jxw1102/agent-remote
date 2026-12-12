import bb.cascades 1.4

// Agent Remote's single FreeForm title row; no bottom action bar.
Container {
    id: header
    property variant api
    property string selected: "chat"
    signal selectedTab(string tab)
    signal settingsRequested()
    horizontalAlignment: HorizontalAlignment.Fill
    verticalAlignment: VerticalAlignment.Fill
    leftPadding: 4
    rightPadding: 4
    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
    ImageButton {
        preferredWidth: header.api ? header.api.iconButtonPx : 44
        preferredHeight: preferredWidth
        minWidth: preferredWidth
        maxWidth: preferredWidth
        verticalAlignment: VerticalAlignment.Center
        defaultImageSource: "asset:///images/ic_settings.png"
        pressedImageSource: defaultImageSource
        onClicked: header.settingsRequested()
    }
    Container {
        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
        layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
        WorkshopTab {
            title: qsTr("Chat")
            selected: header.selected == "chat"
            onTriggered: header.selectedTab("chat")
        }
        WorkshopTab {
            title: qsTr("Builds")
            selected: header.selected == "builds"
            onTriggered: header.selectedTab("builds")
        }
        WorkshopTab {
            title: qsTr("Device")
            selected: header.selected == "device"
            onTriggered: header.selectedTab("device")
        }
    }
    ImageButton {
        preferredWidth: header.api ? header.api.iconButtonPx : 44
        preferredHeight: preferredWidth
        minWidth: preferredWidth
        maxWidth: preferredWidth
        verticalAlignment: VerticalAlignment.Center
        defaultImageSource: "asset:///images/ic_reload.png"
        pressedImageSource: defaultImageSource
        onClicked: {
            if (!header.api) return;
            if (header.selected == "chat") header.api.refreshSessions();
            else header.api.workshop.refresh();
        }
    }
}
