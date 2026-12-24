import re
import sys

QT_PLUGINS = {
    "win32": {"iconengines/qsvgicon", "platforms/qwindows", "styles/qmodernwindowsstyle", "tls/qschannelbackend"},
    "darwin": {"iconengines/qsvgicon", "platforms/qcocoa", "styles/qmacstyle", "tls/qsecuretransportbackend"},
    "linux": {"iconengines/qsvgicon", "platforms/qwayland", "platforms/qxcb",
              "platforminputcontexts/composeplatforminputcontextplugin",
              "platforminputcontexts/ibusplatforminputcontextplugin",
              "platformthemes/qgtk3", "platformthemes/qxdgdesktopportal", "tls/qopensslbackend",
              "wayland-decoration-client/adwaita", "wayland-decoration-client/bradient",
              "wayland-shell-integration/xdg-shell"},
}
# Only removed plugins load these libraries.
UNUSED_LIBRARIES = {"opengl32sw", "Qt6OpenGL", "Qt6EglFSDeviceIntegration", "Qt6EglFsKmsSupport",
                    "Qt6WlShellIntegration", "xcb-glx"}


def is_needed(name, platform=sys.platform):
    path = name.replace("\\", "/")
    if "/translations/" in path:
        return False
    plugin = re.search(r"/plugins/([^/]+/)(?:lib)?([^/]+?)\.(?:dll|dylib|so)$", path)
    if plugin:
        return plugin[1] + plugin[2] in QT_PLUGINS[platform]
    library = re.match(r"(?:lib)?(.+?)\.(?:dll|dylib|so)", path.rsplit("/", 1)[-1])
    if not library:
        return True
    # Qt uses OpenSSL only on Linux.
    if platform != "linux" and re.match(r"(crypto|ssl)[-.]\d", library[1]):
        return False
    return library[1] not in UNUSED_LIBRARIES
