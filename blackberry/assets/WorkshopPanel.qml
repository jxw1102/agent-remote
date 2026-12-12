import bb.cascades 1.4

Container {
    id: panel
    property variant api
    property string tab: "device"
    signal tabRequested(string tab)
    property bool ready: false
    property bool requestedBuilds: false
    property bool selectedTab: false
    onSelectedTabChanged: if (selectedTab) ensureLoaded()
    property bool signedIn: api ? api.loggedIn : false
    onSignedInChanged: {
        if (!signedIn) requestedBuilds = false;
        else if (selectedTab) ensureLoaded();
    }
    function ensureLoaded() {
        if (!ready || !selectedTab || tab != "builds" || !api || !api.loggedIn || !workshop || requestedBuilds) return;
        requestedBuilds = true;
        workshop.refresh();
    }
    onWorkshopChanged: {
        requestedBuilds = false;
        if (ready) { rebuild(); if (selectedTab) ensureLoaded(); }
    }
    onCreationCompleted: { ready = true; rebuild(); if (selectedTab) ensureLoaded(); }
    property variant workshop: api ? api.workshop : null
    horizontalAlignment: HorizontalAlignment.Fill
    verticalAlignment: VerticalAlignment.Fill
    background: Color.create("#121212")
    layout: StackLayout {}
    Container {
        visible: panel.tab == "device"
        horizontalAlignment: HorizontalAlignment.Fill
        leftPadding: 20
        rightPadding: 20
        topPadding: 14
        bottomPadding: 10
        Button {
            text: panel.workshop && panel.workshop.serverStarting ? qsTr("Starting server…") : qsTr("Start server")
            enabled: panel.workshop ? !panel.workshop.serverStarting : false
            onClicked: if (panel.workshop) panel.workshop.startServer()
        }
        Label {
            text: panel.workshop ? panel.workshop.serverStatus : ""
            textStyle.color: Color.create("#81d7a2")
            textStyle.fontSize: FontSize.XSmall
            multiline: true
        }
        Label {
            text: qsTr("Connect device to server")
            textStyle.color: Color.White
            textStyle.fontSize: FontSize.Medium
        }
        Label {
            text: qsTr("Let the agent install and run a saved build over SSH.")
            textStyle.color: Color.create("#b8bfc5")
            textStyle.fontSize: FontSize.XSmall
            multiline: true
        }
        Button {
            text: panel.workshop && panel.workshop.connected ? qsTr("Disconnect") : qsTr("Connect device")
            onClicked: {
                if (!panel.workshop) return;
                if (panel.workshop.connected) panel.workshop.disconnectDevice();
                else panel.workshop.connectDevice();
            }
        }
        Label {
            text: panel.workshop ? panel.workshop.connectionStatus : ""
            textStyle.color: Color.create("#81d7a2")
            textStyle.fontSize: FontSize.XSmall
            multiline: true
        }
        Divider {}
        Label {
            text: qsTr("Download and install")
            textStyle.color: Color.White
            textStyle.fontSize: FontSize.Medium
        }
        Label {
            text: qsTr("Install a saved build on this rooted Passport while the server sleeps.")
            textStyle.color: Color.create("#b8bfc5")
            textStyle.fontSize: FontSize.XSmall
            multiline: true
        }
        Button {
            text: qsTr("Browse builds")
            onClicked: panel.tabRequested("builds")
        }
    }
    Container {
        visible: panel.tab == "builds"
        horizontalAlignment: HorizontalAlignment.Fill
        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
        leftPadding: 14
        rightPadding: 14
        topPadding: 8
        DropDown {
            id: buildPicker
            title: qsTr("Saved build")
            enabled: panel.workshop ? !panel.workshop.busy : false
            onSelectedValueChanged: {
                if (panel.workshop && selectedValue) panel.workshop.selectedBuild = "" + selectedValue;
            }
        }
        Container {
            layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
            Button {
                text: qsTr("Download and install")
                enabled: panel.workshop ? !panel.workshop.busy && panel.workshop.selectedBuild != "" : false
                onClicked: panel.workshop.installSelected()
            }
            Button {
                text: qsTr("Open app")
                enabled: panel.workshop ? panel.workshop.canOpen : false
                onClicked: panel.workshop.openInstalled()
            }
        }
        ActivityIndicator {
            running: panel.workshop ? panel.workshop.busy : false
            visible: running
            preferredWidth: 36
            preferredHeight: 36
        }
        Label {
            text: panel.workshop ? panel.workshop.status : ""
            textStyle.color: Color.White
            textStyle.fontSize: FontSize.XSmall
            multiline: true
        }
        Label {
            text: qsTr("Builds are checksum-verified before installation. Rooted installer access is required.")
            textStyle.color: Color.create("#a9b0b5")
            textStyle.fontSize: FontSize.XSmall
            multiline: true
        }
    }
    property variant buildRows: panel.workshop ? panel.workshop.builds : []
    onBuildRowsChanged: if (ready) rebuild()
    function rebuild() {
        buildPicker.removeAll();
        var rows = panel.buildRows;
        for (var i = 0; i < rows.length; ++i) {
            var row = rows[i];
            var option = buildOption.createObject();
            option.text = row.name + " · " + row.id.substring(0, 8);
            option.value = row.id;
            option.selected = panel.workshop && panel.workshop.selectedBuild == row.id;
            buildPicker.add(option);
        }
    }
    attachedObjects: [ComponentDefinition { id: buildOption; Option {} }]
}
