import bb.cascades 1.4

Sheet {
    id: sheet
    property variant api
    property variant image
    peekEnabled: true
    function show(item) { image = item; open(); }
    function fitImage() {
        viewport.zoomToPoint(0, 0, 1, ScrollAnimation.None);
    }
    // Reset after opening, once the sheet and its title bar have been laid out.
    onOpened: fitImage()
    Page {
        titleBar: TitleBar {
            title: sheet.image && sheet.image.imageName ? sheet.image.imageName : qsTr("Image")
            dismissAction: ActionItem {
                title: qsTr("Done")
                onTriggered: sheet.close()
            }
        }
        Container {
            background: Color.create("#11141a")
            layout: DockLayout {}
            ScrollView {
                id: viewport
                horizontalAlignment: HorizontalAlignment.Fill
                verticalAlignment: VerticalAlignment.Fill
                scrollViewProperties {
                    scrollMode: ScrollMode.Both
                    pinchToZoomEnabled: true
                    initialScalingMethod: ScalingMethod.AspectFit
                    minContentScale: 1
                    maxContentScale: 8
                }
                Container {
                    preferredWidth: viewportWidth
                    preferredHeight: viewportHeight
                    minWidth: viewportWidth
                    maxWidth: viewportWidth
                    minHeight: viewportHeight
                    maxHeight: viewportHeight
                    property real viewportWidth: 720
                    property real viewportHeight: 720
                    id: canvas
                    layout: DockLayout {}
                    ImageView {
                        imageSource: sheet.image ? sheet.image.imgPath : ""
                        scalingMethod: ScalingMethod.AspectFit
                        horizontalAlignment: HorizontalAlignment.Center
                        verticalAlignment: VerticalAlignment.Center
                        preferredWidth: canvas.viewportWidth
                        preferredHeight: canvas.viewportHeight
                        minWidth: 0
                        minHeight: 0
                        maxWidth: canvas.viewportWidth
                        maxHeight: canvas.viewportHeight
                    }
                }
                attachedObjects: [
                    LayoutUpdateHandler {
                        onLayoutFrameChanged: {
                            if (layoutFrame.width > 0 && layoutFrame.height > 0
                                    && (canvas.viewportWidth != layoutFrame.width
                                        || canvas.viewportHeight != layoutFrame.height)) {
                                canvas.viewportWidth = layoutFrame.width;
                                canvas.viewportHeight = layoutFrame.height;
                                sheet.fitImage();
                            }
                        }
                    }
                ]
            }
        }
    }
}
