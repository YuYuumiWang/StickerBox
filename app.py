"""表情匣 • local desktop entry point."""
import ctypes
import logging
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
logging.basicConfig(filename=ROOT / "运行日志.txt", encoding="utf-8", level=logging.WARNING,
                    format="%(asctime)s %(levelname)s %(message)s")

from PySide6.QtCore import QTimer, QUrl, QLockFile, qInstallMessageHandler
from PySide6.QtGui import QIcon, QFont
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from bridge import Bridge, Cards
from symbols import Symbols
import library as lib
import recycle


def run(check=None):
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("StickerBox.Local.Desktop")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("表情匣")
    app.setOrganizationName("StickerBox")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setWindowIcon(QIcon(str(ROOT / "ui" / "logo.svg")))
    if not check:
        name = recycle.instance_name(lib.ROOT)
        lock = QLockFile(str(ROOT / (name + ".lock")))
        lock.setStaleLockTime(0)
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not lock.tryLock(150):
            client = QLocalSocket()
            client.connectToServer(name)
            if client.waitForConnected(1000):
                client.write(b"open")
                client.waitForBytesWritten(500)
                client.disconnectFromServer()
                return 0
            if not lock.tryLock(1500):
                return 0
        server.listen(name)
        def qt_log(kind, context, message):
            logging.warning("Qt %s", message)
            if sys.stderr:
                print(message, file=sys.stderr)
        qInstallMessageHandler(qt_log)
    lib.setup()
    engine = QQmlApplicationEngine()
    engine.addImageProvider("symbols", Symbols())
    cards = Cards()
    bridge = Bridge(cards)
    engine.rootContext().setContextProperty("cards", cards)
    engine.rootContext().setContextProperty("api", bridge)
    engine.load(QUrl.fromLocalFile(str(ROOT / "ui" / "Main.qml")))
    if not engine.rootObjects():
        raise RuntimeError("无法载入窗口")
    window = bridge.window = engine.rootObjects()[0]
    if not check:
        def bring_forward():
            while server.hasPendingConnections():
                connection = server.nextPendingConnection()
                connection.disconnectFromServer()
                connection.deleteLater()
            if window.isMinimized() or not window.isVisible():
                window.showNormal()
            window.raise_()
            window.requestActivate()
        server.newConnection.connect(bring_forward)
    else:
        QTimer.singleShot(400, lambda: check(app, window, bridge))
    result = app.exec()
    pending = not check and recycle.delay_ms(bridge.db) is not None
    bridge.close()
    engine.deleteLater()
    app.processEvents()
    if pending:
        server.close()
        lock.unlock()
        try:
            recycle.finish_after_exit()
        except OSError:
            logging.exception("未能启动回收站清理，下次启动时重试")
    return result


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception:
        logging.exception("启动失败")
        ctypes.windll.user32.MessageBoxW(0, "程序启动失败，请查看表情匣目录里的运行日志.txt。", "表情匣", 16)
        raise
