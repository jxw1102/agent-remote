import bb.cascades 1.4
Container {
    id: tab
    property string title: ""
    property bool selected: false
    signal triggered()
    horizontalAlignment: HorizontalAlignment.Fill
    layoutProperties: StackLayoutProperties { spaceQuota: 1 }
    Button {
        text: tab.title
        horizontalAlignment: HorizontalAlignment.Fill
        onClicked: tab.triggered()
    }
    Container {
        preferredHeight: 3
        minHeight: 3
        maxHeight: 3
        horizontalAlignment: HorizontalAlignment.Fill
        background: tab.selected ? Color.create("#00a8df") : Color.Transparent
    }
}
