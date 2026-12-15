import bb.cascades 1.4

// Options applied to the NEXT turn, each gated by the daemon's caps:
//   - execution         Interactive (host TUI) | Headless (CLI) only.
//                       Both always bypass tool permissions.
//   - model             (--model; claude aliases / grok / codex ids)
//   - reasoning effort  (grok --effort; hidden when the harness has none)
// Execution and the cue switches are app-wide. MODEL belongs to the open
// session: against a daemon that can hold one (>= 2.27, capSessionOptions)
// the pick is pinned to that session and leaves the others alone, and the
// dropdown shows what THIS session runs on. Older daemons keep the app-wide
// behaviour, which is why the footer below says which one is in force.
Sheet {
    id: sessionSheet

    property variant api          // pinned by main.qml (api: nav.api)
    property bool ready: false

    peekEnabled: false

    // Fill a DropDown from a string list, selecting `current`.
    function fillDropdown(dd, list, current) {
        dd.removeAll();
        var sel = 0;
        for (var i = 0; i < list.length; i++) {
            var name = "" + list[i];
            var opt = Qt.createQmlObject(
                "import bb.cascades 1.4; Option {}", dd);
            opt.text = sessionSheet.api && sessionSheet.api.workshopApp
                    ? (name.indexOf("pro") >= 0 ? "pro" : "flash")
                    : ((name == "default") ? qsTr("Default") : name);
            opt.value = name;
            dd.add(opt);
            if (name == current)
                sel = i;
        }
        if (dd.count() > 0)
            dd.selectedIndex = sel;
    }

    property bool catalogueOpen: false
    property int cataloguePing: api ? api.pingState : 0
    onCataloguePingChanged: {
        if (catalogueOpen && cataloguePing == 2) refreshCatalogues(true);
    }
    onClosed: catalogueOpen = false

    function refreshCatalogues(preserveSelection) {
        if (!sessionSheet.api) return;
        var wasReady = ready;
        ready = false;
            // Prefer the OPEN session's harness catalogues (provider_details),
            // not the multi-host root union — that made Claude sessions show
            // Grok effort pickers.
            var models = sessionSheet.api.sessionModels;
            if (! models || models.length == 0)
                models = sessionSheet.api.models;
            if (! models || models.length == 0)
                models = [ "default" ];
            // What this session actually runs on: its pin, else the model
            // it last ran on, else the app-wide override. A session can run
            // on a model the harness no longer lists, so add it rather than
            // silently showing the list's first entry instead.
            var mo = "" + (preserveSelection && modelDrop.selectedValue
                             ? modelDrop.selectedValue : (sessionSheet.api.sessionModelEffective || ""));
            if (mo == "")
                mo = "default";
            if (mo != "default" && models.indexOf(mo) < 0)
                models = models.concat([ mo ]);
            fillDropdown(modelDrop, models, mo);

            var efforts = sessionSheet.api.sessionEfforts;
            if (! efforts)
                efforts = [];
            var eo = preserveSelection && effortDrop.selectedValue
                    ? effortDrop.selectedValue : sessionSheet.api.effortOverride;
            if (efforts.length > 0)
                fillDropdown(effortDrop, efforts, eo == "" ? "default" : eo);

        ready = wasReady;
    }

    function show() {
        ready = false;
        if (sessionSheet.api) {
            var pm = "" + sessionSheet.api.permissionMode;
            interToggle.checked = (pm == "interactive");

            refreshCatalogues(false);

            goalToggle.checked = sessionSheet.api.goalWatching;
            sessionSheet.api.fetchGoal();
            soundToggle.checked = sessionSheet.api.soundCues;
            ledToggle.checked = sessionSheet.api.ledCues;
            processToggle.checked = sessionSheet.api.processView;
        }
        ready = true;
        catalogueOpen = true;
        open();
        if (sessionSheet.api) sessionSheet.api.ping();
    }

    Page {
        titleBar: TitleBar {
            title: qsTr("Session")
            dismissAction: ActionItem {
                title: qsTr("Done")
                onTriggered: sessionSheet.close()
            }
        }

        ScrollView {
            // Passport: the capacitive-keyboard swipe scrolls the page's
            // MAIN scrollable. Cascades only auto-picks one when it has no
            // siblings (see ListView::scrollRole), and every list here sits
            // beside chrome - so nothing was ever the main scrollable and the
            // gesture had nothing to drive. Say so explicitly.
            scrollRole: ScrollRole.Main
            Container {
                leftPadding: 24
                rightPadding: 24
                topPadding: 20
                bottomPadding: 24

                // ---- Execution: Interactive | Headless only ------------
                // Both always auto-run tools (no phone Allow/Deny panel).
                Label {
                    text: qsTr("Execution")
                    visible: sessionSheet.api ? sessionSheet.api.capInteractive : true
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Container {
                    visible: sessionSheet.api ? sessionSheet.api.capInteractive : true
                    horizontalAlignment: HorizontalAlignment.Fill
                    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                    Label {
                        text: interToggle.checked
                              ? qsTr("Interactive — host TUI")
                              : qsTr("Headless — one-shot CLI")
                        verticalAlignment: VerticalAlignment.Center
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                    }
                    ToggleButton {
                        id: interToggle
                        verticalAlignment: VerticalAlignment.Center
                        onCheckedChanged: {
                            if (sessionSheet.ready && sessionSheet.api)
                                sessionSheet.api.setPermissionMode(
                                    checked ? "interactive" : "headless");
                        }
                    }
                }
                Label {
                    visible: sessionSheet.api ? sessionSheet.api.capInteractive : true
                    text: interToggle.checked
                          ? qsTr("Runs in a tmux TUI on the host. Tools auto-run; session survives daemon restarts.")
                          : qsTr("One-shot CLI turn. Tools auto-run; no permission prompts on the phone.")
                    multiline: true
                    topMargin: 0
                    bottomMargin: 20
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#666666")
                }

                // ---- Model ---------------------------------------------
                Label {
                    text: qsTr("Model")
                    visible: sessionSheet.api ? sessionSheet.api.sessionCapSetModel : false
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Label {
                    visible: (sessionSheet.api ? sessionSheet.api.sessionCapSetModel : false)
                             && sessionSheet.api.currentSessionId != ""
                    text: {
                        var a = sessionSheet.api;
                        if (! a) return "";
                        if (a.capSessionOptions)
                            return a.sessionModelPinned != ""
                                ? qsTr("This session only. It last ran on %1.")
                                    .arg(a.sessionModel != "" ? a.sessionModel
                                                              : qsTr("no model yet"))
                                : qsTr("This session only.");
                        return a.sessionModel != ""
                               ? qsTr("This session last ran on %1").arg(a.sessionModel)
                               : "";
                    }
                    multiline: true
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#666666")
                    bottomMargin: 4
                }
                DropDown {
                    id: modelDrop
                    visible: sessionSheet.api ? sessionSheet.api.sessionCapSetModel : false
                    bottomMargin: 20
                    onSelectedValueChanged: {
                        if (sessionSheet.ready && sessionSheet.api && selectedValue)
                            sessionSheet.api.pinSessionModel("" + selectedValue);
                    }
                }

                // ---- Reasoning effort (grok / codex only) --------------
                Label {
                    text: qsTr("Reasoning effort")
                    visible: sessionSheet.api ? sessionSheet.api.sessionCapSetEffort : false
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                DropDown {
                    id: effortDrop
                    visible: sessionSheet.api ? sessionSheet.api.sessionCapSetEffort : false
                    onSelectedValueChanged: {
                        if (sessionSheet.ready && sessionSheet.api && selectedValue)
                            sessionSheet.api.setEffortOverride("" + selectedValue);
                    }
                }

                Label {
                    text: qsTr("Applies to the next message in every session.")
                    topMargin: 8
                    multiline: true
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#666666")
                }

                // ---- Process view (the OPEN session only) ---------------
                Label {
                    text: qsTr("Process view")
                    visible: sessionSheet.api
                             ? sessionSheet.api.currentSessionId != "" : false
                    topMargin: 24
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Container {
                    visible: sessionSheet.api
                             ? sessionSheet.api.currentSessionId != "" : false
                    horizontalAlignment: HorizontalAlignment.Fill
                    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                    Label {
                        text: qsTr("Show working steps")
                        verticalAlignment: VerticalAlignment.Center
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                    }
                    ToggleButton {
                        id: processToggle
                        verticalAlignment: VerticalAlignment.Center
                        onCheckedChanged: {
                            if (sessionSheet.ready && sessionSheet.api
                                    && sessionSheet.api.processView != checked)
                                sessionSheet.api.setProcessView(checked);
                        }
                    }
                }
                Label {
                    visible: sessionSheet.api
                             ? sessionSheet.api.currentSessionId != "" : false
                    text: qsTr("Adds the agent's tool calls, results and thinking under each message. This session only; tap a step to expand it.")
                    multiline: true
                    topMargin: 0
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#666666")
                }

                // ---- Goal (codex threads that carry one) ---------------
                // A goal makes codex restart itself after every turn - until
                // it does not. The switch asks the daemon to type
                // /goal resume when the thread goes quiet with work left.
                Label {
                    text: qsTr("Goal")
                    visible: sessionSheet.api
                             ? sessionSheet.api.goalObjective != "" : false
                    topMargin: 24
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Container {
                    visible: sessionSheet.api
                             ? sessionSheet.api.goalObjective != "" : false
                    horizontalAlignment: HorizontalAlignment.Fill
                    background: Color.create("#1a1a1a")
                    leftPadding: 10
                    rightPadding: 10
                    topPadding: 8
                    bottomPadding: 8
                    Label {
                        text: sessionSheet.api ? sessionSheet.api.goalObjective : ""
                        multiline: true
                        textStyle.fontSize: FontSize.XSmall
                        textStyle.color: Color.create("#d0d0d0")
                    }
                }
                Container {
                    visible: sessionSheet.api
                             ? sessionSheet.api.goalObjective != "" : false
                    horizontalAlignment: HorizontalAlignment.Fill
                    topMargin: 8
                    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                    Label {
                        text: qsTr("Keep it moving")
                        verticalAlignment: VerticalAlignment.Center
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                    }
                    ToggleButton {
                        id: goalToggle
                        enabled: sessionSheet.api ? sessionSheet.api.goalActive : false
                        checked: sessionSheet.api ? sessionSheet.api.goalWatching : false
                        verticalAlignment: VerticalAlignment.Center
                        onCheckedChanged: {
                            if (sessionSheet.ready && sessionSheet.api
                                    && sessionSheet.api.goalWatching != checked)
                                sessionSheet.api.setGoalWatch(checked);
                        }
                    }
                }
                Label {
                    visible: sessionSheet.api
                             ? (sessionSheet.api.goalObjective != ""
                                && sessionSheet.api.goalLine != "") : false
                    text: sessionSheet.api ? sessionSheet.api.goalLine : ""
                    multiline: true
                    topMargin: 0
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#666666")
                }

                // ---- Text size (app-wide) ------------------------------
                // One scale for the whole transcript: the painted blocks are
                // re-rasterized at the new pixel size and the Label rows carry
                // the matching point size. The Live TUI is a fixed character
                // grid and keeps its own size.
                Label {
                    text: qsTr("Text size")
                    topMargin: 24
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Container {
                    horizontalAlignment: HorizontalAlignment.Fill
                    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                    Button {
                        text: qsTr("A-")
                        enabled: sessionSheet.api
                                 ? sessionSheet.api.textScale > 0.8 : false
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                        onClicked: {
                            if (sessionSheet.api)
                                sessionSheet.api.setTextScale(
                                    sessionSheet.api.textScale - 0.1);
                        }
                    }
                    Button {
                        text: qsTr("Reset")
                        leftMargin: 8
                        enabled: sessionSheet.api
                                 ? Math.abs(sessionSheet.api.textScale - 1.0) > 0.001
                                 : false
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                        onClicked: {
                            if (sessionSheet.api)
                                sessionSheet.api.setTextScale(1.0);
                        }
                    }
                    Button {
                        text: qsTr("A+")
                        leftMargin: 8
                        enabled: sessionSheet.api
                                 ? sessionSheet.api.textScale < 1.6 : false
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                        onClicked: {
                            if (sessionSheet.api)
                                sessionSheet.api.setTextScale(
                                    sessionSheet.api.textScale + 0.1);
                        }
                    }
                }
                // The sample is drawn at the size the transcript will use, so
                // the choice can be made here instead of by closing the sheet
                // and squinting.
                Container {
                    horizontalAlignment: HorizontalAlignment.Fill
                    background: Color.create("#1a1a1a")
                    topMargin: 10
                    leftPadding: 12
                    rightPadding: 12
                    topPadding: 8
                    bottomPadding: 8
                    Label {
                        text: sessionSheet.api
                              ? qsTr("%1% - the transcript reads like this.")
                                .arg(Math.round(sessionSheet.api.textScale * 100))
                              : ""
                        multiline: true
                        textStyle.fontSize: FontSize.PointValue
                        textStyle.fontSizeValue: sessionSheet.api
                                                 ? sessionSheet.api.fontBodyPt : 7
                        textStyle.color: Color.create("#d0d0d0")
                    }
                    Label {
                        text: qsTr("> and your own messages like this")
                        multiline: true
                        textStyle.fontFamily: "Andale Mono WT"
                        textStyle.fontSize: FontSize.PointValue
                        textStyle.fontSizeValue: sessionSheet.api
                                                 ? sessionSheet.api.fontMonoPt : 6
                        textStyle.color: Color.create("#e4e4e4")
                    }
                }
                Label {
                    text: qsTr("Applies to every session's transcript - replies, your own messages, code and tables. The live TUI keeps the host's own grid.")
                    multiline: true
                    topMargin: 6
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#666666")
                }

                // ---- Share (open session, daemon ≥ 2.7) ----------------
                Label {
                    text: qsTr("Share")
                    visible: sessionSheet.api
                             ? (sessionSheet.api.capShare
                                && sessionSheet.api.currentSessionId != "")
                             : false
                    topMargin: 24
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Button {
                    visible: sessionSheet.api
                             ? (sessionSheet.api.capShare
                                && sessionSheet.api.currentSessionId != "")
                             : false
                    text: qsTr("Create read-only link")
                    horizontalAlignment: HorizontalAlignment.Fill
                    onClicked: {
                        if (sessionSheet.api)
                            sessionSheet.api.shareCurrentSession();
                    }
                }
                Label {
                    visible: sessionSheet.api
                             ? (sessionSheet.api.shareStatus != "") : false
                    text: sessionSheet.api ? sessionSheet.api.shareStatus : ""
                    multiline: true
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#888888")
                }
                Label {
                    visible: sessionSheet.api
                             ? (sessionSheet.api.shareUrl != "") : false
                    text: sessionSheet.api ? sessionSheet.api.shareUrl : ""
                    multiline: true
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#aaaaaa")
                }
                Label {
                    visible: sessionSheet.api
                             ? (sessionSheet.api.capShare
                                && sessionSheet.api.currentSessionId != "")
                             : false
                    text: qsTr("Anyone with the link can read this transcript for 7 days. They cannot send messages or see other sessions.")
                    multiline: true
                    topMargin: 0
                    textStyle.fontSize: FontSize.XXSmall
                    textStyle.color: Color.create("#666666")
                }

                // ---- Progress cues (Chime) -----------------------------
                Label {
                    text: qsTr("Alerts")
                    topMargin: 24
                    textStyle.fontSize: FontSize.XSmall
                    textStyle.color: Color.create("#888888")
                }
                Container {
                    horizontalAlignment: HorizontalAlignment.Fill
                    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                    Label {
                        text: qsTr("Beep (media volume)")
                        verticalAlignment: VerticalAlignment.Center
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                    }
                    ToggleButton {
                        id: soundToggle
                        verticalAlignment: VerticalAlignment.Center
                        onCheckedChanged: {
                            if (sessionSheet.ready && sessionSheet.api)
                                sessionSheet.api.setSoundCues(checked);
                        }
                    }
                }
                Container {
                    horizontalAlignment: HorizontalAlignment.Fill
                    layout: StackLayout { orientation: LayoutOrientation.LeftToRight }
                    Label {
                        text: qsTr("Flash the LED")
                        verticalAlignment: VerticalAlignment.Center
                        layoutProperties: StackLayoutProperties { spaceQuota: 1 }
                    }
                    ToggleButton {
                        id: ledToggle
                        verticalAlignment: VerticalAlignment.Center
                        onCheckedChanged: {
                            if (sessionSheet.ready && sessionSheet.api)
                                sessionSheet.api.setLedCues(checked);
                        }
                    }
                }
            }
        }
    }
}
