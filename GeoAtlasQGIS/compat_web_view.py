"""Qt 5/Qt 6 compatible HTML view used by the plugin dialogs."""

from qgis.PyQt.QtCore import QUrl, pyqtSignal


try:
    from qgis.PyQt.QtWebKitWidgets import QWebView
except (ImportError, ModuleNotFoundError):
    QWebView = None


if QWebView is not None:

    class CompatWebView(QWebView):
        """QGIS 3 WebKit implementation."""

        supports_synchronous_javascript = True

        def evaluateJavaScript(self, script, callback=None):
            result = self.page().mainFrame().evaluateJavaScript(script)
            if callback is not None:
                callback(result)
            return result


else:
    try:
        from qgis.PyQt.QtWebEngineCore import QWebEnginePage
        from qgis.PyQt.QtWebEngineWidgets import QWebEngineView
    except (ImportError, ModuleNotFoundError):
        QWebEnginePage = None
        QWebEngineView = None


if QWebView is None and QWebEngineView is not None:

    class _ExternalLinkPage(QWebEnginePage):
        externalLinkRequested = pyqtSignal(QUrl)

        def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
            link_clicked = QWebEnginePage.NavigationType.NavigationTypeLinkClicked
            if navigation_type == link_clicked and url.scheme() in ('http', 'https'):
                self.externalLinkRequested.emit(url)
                return False
            return super().acceptNavigationRequest(
                url,
                navigation_type,
                is_main_frame,
            )


    class CompatWebView(QWebEngineView):
        """QGIS 4 WebEngine implementation with the WebKit API we use."""

        linkClicked = pyqtSignal(QUrl)
        supports_synchronous_javascript = False

        def __init__(self, parent=None):
            super().__init__(parent)
            page = _ExternalLinkPage(self)
            page.externalLinkRequested.connect(self.linkClicked)
            self.setPage(page)

        def evaluateJavaScript(self, script, callback=None):
            self.page().runJavaScript(script, callback or (lambda _result: None))
            return None

        def setOpenLinks(self, _enabled):
            pass

        def setOpenExternalLinks(self, _enabled):
            pass

        def setHorizontalScrollBarPolicy(self, _policy):
            pass

        def setVerticalScrollBarPolicy(self, _policy):
            pass


if QWebView is None and QWebEngineView is None:
    import re

    from qgis.PyQt.QtCore import QByteArray, QPoint, QRectF, Qt
    from qgis.PyQt.QtGui import QDesktopServices
    from qgis.PyQt.QtSvg import QSvgRenderer
    from qgis.PyQt.QtWidgets import (
        QGraphicsItem,
        QGraphicsScene,
        QGraphicsView,
        QFrame,
        QHBoxLayout,
        QTextBrowser,
        QWidget,
    )

    def _extract_first_svg(html):
        """Return the first complete SVG and the remaining HTML."""
        start = re.search(r"<svg\b", html or "", re.IGNORECASE)
        if start is None:
            return "", html or ""

        depth = 0
        for tag in re.finditer(r"</?svg\b[^>]*>", html[start.start():], re.IGNORECASE):
            if tag.group(0).lower().startswith("</svg"):
                depth -= 1
                if depth == 0:
                    end = start.start() + tag.end()
                    svg = html[start.start():end]
                    styles = "\n".join(
                        re.findall(
                            r"<style\b[^>]*>(.*?)</style>",
                            html,
                            re.IGNORECASE | re.DOTALL,
                        )
                    )
                    if styles:
                        svg = re.sub(
                            r"(<svg\b[^>]*>)",
                            lambda match: (
                                match.group(1)
                                + "<style><![CDATA["
                                + styles.replace("]]>", "] ]>")
                                + "]]></style>"
                            ),
                            svg,
                            count=1,
                            flags=re.IGNORECASE,
                        )
                    return svg, html[:start.start()] + html[end:]
            elif not tag.group(0).rstrip().endswith("/>"):
                depth += 1
        return "", html or ""


    class _SvgGraphicsView(QGraphicsView):
        zoomRequested = pyqtSignal(int, QPoint)

        def wheelEvent(self, event):
            position = (
                event.position().toPoint()
                if hasattr(event, "position")
                else event.pos()
            )
            self.zoomRequested.emit(event.angleDelta().y(), position)
            event.accept()


    class _SvgGraphicsItem(QGraphicsItem):
        def __init__(self, renderer):
            super().__init__()
            self._renderer = renderer

        def boundingRect(self):
            bounds = self._renderer.viewBoxF()
            return bounds if bounds.isValid() else QRectF(0, 0, 1, 1)

        def paint(self, painter, _option, _widget=None):
            self._renderer.render(painter, self.boundingRect())


    class CompatWebView(QWidget):
        """Qt SVG/rich-text fallback for QGIS builds without a web module."""

        linkClicked = pyqtSignal(QUrl)
        loadFinished = pyqtSignal(bool)
        zoomRequested = pyqtSignal(int, QPoint)
        supports_synchronous_javascript = False

        def __init__(self, parent=None):
            super().__init__(parent)
            self._svg_item = None
            self._zoom_factor = 1.0
            self._scene = QGraphicsScene(self)
            self._svg_view = _SvgGraphicsView(self)
            self._svg_view.setScene(self._scene)
            self._svg_view.setDragMode(
                QGraphicsView.DragMode.ScrollHandDrag
            )
            self._svg_view.setFrameShape(QFrame.Shape.NoFrame)
            self._svg_view.zoomRequested.connect(self.zoomRequested)

            self._legend = QTextBrowser(self)
            self._legend.setOpenLinks(False)
            self._legend.setOpenExternalLinks(False)
            self._legend.setTextInteractionFlags(
                Qt.TextInteractionFlag.LinksAccessibleByMouse
                | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
            )
            self._legend.anchorClicked.connect(self.linkClicked)
            self._legend.setFrameShape(QFrame.Shape.NoFrame)

            layout = QHBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
            layout.addWidget(self._svg_view, 4)
            layout.addWidget(self._legend, 1)

        def setHtml(self, html, _base_url=None):
            svg, legend_html = _extract_first_svg(html)
            self._scene.clear()
            self._svg_item = None
            if svg:
                renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")), self)
                if renderer.isValid():
                    self._svg_item = _SvgGraphicsItem(renderer)
                    self._scene.addItem(self._svg_item)

            self._legend.setHtml(legend_html)
            plain_legend = self._legend.toPlainText().strip()
            self._legend.setVisible(bool(plain_legend))
            self.setSvgZoomFactor(1.0)
            self.loadFinished.emit(self._svg_item is not None or bool(plain_legend))

        def setSvgZoomFactor(self, factor, anchor=None):
            self._zoom_factor = factor
            if self._svg_item is None:
                return
            anchor_scene = None
            if anchor is not None:
                if not isinstance(anchor, QPoint):
                    anchor = QPoint(int(anchor[0]), int(anchor[1]))
                anchor_scene = self._svg_view.mapToScene(anchor)
            self._svg_view.fitInView(
                self._svg_item,
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            self._svg_view.scale(factor, factor)
            if anchor_scene is not None:
                self._svg_view.centerOn(anchor_scene)

        def setZoomFactor(self, factor):
            self.setSvgZoomFactor(factor)

        def evaluateJavaScript(self, _script, callback=None):
            if callback is not None:
                callback(None)
            return None

        def page(self):
            return None

        def setOpenLinks(self, _enabled):
            pass

        def setOpenExternalLinks(self, _enabled):
            pass

        def setHorizontalScrollBarPolicy(self, policy):
            self._svg_view.setHorizontalScrollBarPolicy(policy)

        def setVerticalScrollBarPolicy(self, policy):
            self._svg_view.setVerticalScrollBarPolicy(policy)
