import bb.cascades 1.4
Page {
    id: page
    property variant api
    property variant nav
    property string workshopTab: "device"
    property bool selectedTab: false
    actionBarVisibility: ChromeVisibility.Hidden
    titleBar: TitleBar {
        kind: TitleBarKind.FreeForm
        kindProperties: FreeFormTitleBarKindProperties {
            WorkshopHeader {
                api: page.api
                selected: contentPanel.tab
                onSelectedTab: if (page.nav) page.nav.showWorkshopTab(tab)
                onSettingsRequested: accountSheet.show()
            }
        }
    }
    WorkshopPanel {
        id: contentPanel
        api: page.api
        tab: page.workshopTab
        selectedTab: page.selectedTab
        onTabRequested: if (page.nav) page.nav.showWorkshopTab(tab)
    }
    attachedObjects: [
        WorkshopSettings { id: accountSheet; api: page.api }
    ]
}
