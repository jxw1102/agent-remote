import bb.cascades 1.4

Sheet {
    id: loginSheet
    function show() { open(); }
    property variant api
    peekEnabled: false

    Page {
        titleBar: TitleBar {
            title: qsTr("Workshop")
            acceptAction: ActionItem {
                title: qsTr("Sign in")
                onTriggered: {
                    if (loginSheet.api)
                        loginSheet.api.login(emailField.text, passwordField.text);
                }
            }
        }
        Container {
            background: Color.Black
            horizontalAlignment: HorizontalAlignment.Fill
            verticalAlignment: VerticalAlignment.Fill
            leftPadding: 24
            rightPadding: 24
            topPadding: 28
            layout: StackLayout {}
            Label {
                text: qsTr("Sign in to your workshop")
                textStyle.color: Color.White
                textStyle.fontSize: FontSize.Large
            }
            Label {
                text: loginSheet.api ? loginSheet.api.loginMessage : ""
                visible: text != ""
                textStyle.color: Color.create("#e5706b")
                multiline: true
            }
            TextField {
                id: emailField
                hintText: qsTr("Email")
                inputMode: TextFieldInputMode.EmailAddress
            }
            TextField {
                id: passwordField
                hintText: qsTr("Password")
                inputMode: TextFieldInputMode.Password
            }
        }
    }
    function noteSignedIn() {
        if (loginSheet.api && loginSheet.api.loggedIn)
            loginSheet.close();
    }
}
