import bb.cascades 1.4

// Static Tab contents retain the chat stack, draft/scroll and device/build controls.
TabbedPane {
    id: workshopTabs
    property variant api: _api
    property variant link: _link
    showTabsOnActionBar: false
    sidebarState: SidebarState.Hidden
    peekEnabled: false

    function showWorkshopTab(tab) {
        if (tab == "chat") activeTab = chatTab;
        else if (tab == "builds") activeTab = buildsTab;
        else if (tab == "device") activeTab = deviceTab;
    }

    Tab {
        id: chatTab
        title: qsTr("Chat")
        NavigationPane {
            id: chatNav
            property variant api: workshopTabs.api
            property variant link: workshopTabs.link
            backButtonsVisible: false
            onPopTransitionEnded: page.destroy()
            // Conversation navigation is independent of the persistent top-level tabs.
            function showWorkshopTab(tab) { workshopTabs.showWorkshopTab(tab); }
            Page {
                id: home
                actionBarVisibility: ChromeVisibility.Hidden
                titleBar: TitleBar {
                    kind: TitleBarKind.FreeForm
                    scrollBehavior: TitleBarScrollBehavior.Sticky
                    kindProperties: FreeFormTitleBarKindProperties {
                        WorkshopHeader {
                            api: chatNav.api
                            selected: "chat"
                            onSelectedTab: chatNav.showWorkshopTab(tab)
                            onSettingsRequested: settingsSheet.show()
                        }
                    }
                }
                Container {
                    background: Color.create("#121212")
                    horizontalAlignment: HorizontalAlignment.Fill
                    verticalAlignment: VerticalAlignment.Fill
                    leftPadding: 12
                    rightPadding: 12
                    topPadding: 8
                    Label {
                        text: qsTr("Workshop")
                        textStyle.color: Color.White
                        textStyle.fontSize: FontSize.Medium
                    }
                    Container {
                        layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                        Button { text: qsTr("New session"); onClicked: newSession.show() }
                        Button { text: qsTr("Log out"); onClicked: { chatNav.api.logout(); loginSheet.open(); } }
                    }
                    Label {
                        text: chatNav.api ? chatNav.api.sessionsStatus : ""
                        visible: text != ""
                        textStyle.color: Color.create("#b0b8bf")
                        textStyle.fontSize: FontSize.XSmall
                        multiline: true
                    }
                    ListView {
                        id: list
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                        dataModel: ArrayDataModel { id: model }
                        listItemComponents: [
                            ListItemComponent {
                                type: ""
                                StandardListItem {
                                    title: ListItemData.title || qsTr("Session")
                                    description: ListItemData.last_text || ""
                                }
                            }
                        ]
                        onTriggered: {
                            var row = model.data(indexPath);
                            if (!row || !row.id) return;
                            chatNav.api.openSessionRow(0, "" + row.id);
                            var page = chatNav.api.createTranscriptPage();
                            if (!page) return;
                            page.api = chatNav.api;
                            page.nav = chatNav;
                            page.sessionTitle = row.title || qsTr("Session");
                            chatNav.push(page);
                        }
                    }
                }
                // Use pinned-property notifications, matching the on-device transcript pattern.
                property bool accountUiReady: false
                property bool signedIn: chatNav.api ? chatNav.api.loggedIn : false
                onSignedInChanged: {
                    if (!home.accountUiReady) return;
                    loginSheet.noteSignedIn();
                    if (!home.signedIn) loginSheet.open();
                }
                property int revision: chatNav.api ? chatNav.api.sessionsRev : 0
                onRevisionChanged: {
                    if (!home.accountUiReady) return;
                    model.clear();
                    if (chatNav.api) model.append(chatNav.api.sessions);
                }
                onCreationCompleted: {
                    home.accountUiReady = true;
                    loginSheet.noteSignedIn();
                    if (!chatNav.api.loggedIn) loginSheet.open();
                    else chatNav.api.refreshSessions();
                }
                attachedObjects: [
                    LoginSheet { id: loginSheet; api: chatNav.api },
                    WorkshopSettings { id: settingsSheet; api: chatNav.api },
                    WorkshopNewSession {
                        id: newSession
                        api: chatNav.api
                        onStartRequested: {
                            chatNav.api.startNewSession(cwd, prompt, "dsh");
                            var page = chatNav.api.createTranscriptPage();
                            if (!page) return;
                            page.api = chatNav.api;
                            page.nav = chatNav;
                            page.sessionTitle = qsTr("New session");
                            chatNav.push(page);
                        }
                    }
                ]
            }
        }
    }
    Tab {
        id: buildsTab
        title: qsTr("Builds")
        WorkshopAuxPage {
            id: buildsPage
            api: workshopTabs.api
            nav: chatNav
            workshopTab: "builds"
            selectedTab: workshopTabs.activeTab == buildsTab
        }
    }
    Tab {
        id: deviceTab
        title: qsTr("Device")
        WorkshopAuxPage {
            api: workshopTabs.api
            nav: chatNav
            workshopTab: "device"
            selectedTab: workshopTabs.activeTab == deviceTab
        }
    }
}
