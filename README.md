# <img src="assets/icon.png" alt="" width="64" height="64" align="middle"> &nbsp; murums PS4 Unfself UI

<p align="center">
  <a href="https://github.com/murums04/ps4-unfself-ui/releases/latest"><img src="https://img.shields.io/github/v/release/murums04/ps4-unfself-ui?label=release&amp;color=57ddc5&amp;labelColor=192638" alt="Release"></a>
  <a href="https://github.com/murums04/ps4-unfself-ui/releases"><img src="https://img.shields.io/github/downloads/murums04/ps4-unfself-ui/total?label=downloads&amp;color=57ddc5&amp;labelColor=192638" alt="Downloads"></a>
  <a href="https://github.com/murums04/ps4-unfself-ui/stargazers"><img src="https://img.shields.io/github/stars/murums04/ps4-unfself-ui?label=stars&amp;color=57ddc5&amp;labelColor=192638&amp;style=flat" alt="Stars"></a>
  <br>
  <a href="#download"><img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-57ddc5?labelColor=192638" alt="Windows, macOS, Linux"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/murums04/ps4-unfself-ui?label=license&amp;color=57ddc5&amp;labelColor=192638" alt="License"></a>
</p>

Converts fake-signed PS4 SELF files to ELF. Encrypted or compressed files are not supported. Based on [ps4_unfself](https://github.com/SocraticBliss/ps4_unfself) by SocraticBliss, with thanks to Znullptr, flatz and zecoxao.

![Screenshot of the app](docs/images/app.png)

## Download

| Platform | Installer | Portable |
| --- | --- | --- |
| Windows 10 and 11 | [Setup EXE](https://github.com/murums04/ps4-unfself-ui/releases/latest/download/ps4-unfself-ui-0.2.0-windows-x64-setup.exe) | [ZIP](https://github.com/murums04/ps4-unfself-ui/releases/latest/download/ps4-unfself-ui-0.2.0-windows-x64-portable.zip) |
| macOS 13 or newer (Apple Silicon) | [DMG](https://github.com/murums04/ps4-unfself-ui/releases/latest/download/ps4-unfself-ui-0.2.0-macos-arm64.dmg) | [ZIP](https://github.com/murums04/ps4-unfself-ui/releases/latest/download/ps4-unfself-ui-0.2.0-macos-arm64-portable.zip) |
| Ubuntu 22.04 or newer | [DEB](https://github.com/murums04/ps4-unfself-ui/releases/latest/download/ps4-unfself-ui-0.2.0-linux-x64.deb) | [tar.gz](https://github.com/murums04/ps4-unfself-ui/releases/latest/download/ps4-unfself-ui-0.2.0-linux-x64-portable.tar.gz) |

The app is not code-signed, so the first start needs one extra step.

- Windows: click **More info**, then **Run anyway**.
- macOS: try to open the app, then click **Open Anyway** under **System Settings > Privacy & Security**.

## Use

Drop your files into the window, choose an output folder and click **Convert to ELF**.

To get `eboot.bin` out of a PKG, use [PS4 PKG Extractor UI](https://github.com/murums04/ps4-pkg-extractor-ui).

## Updates & privacy

The app only goes online to check GitHub for a new release. Nothing is uploaded.

## License

[GPL-3.0](LICENSE), see [third-party notices](THIRD_PARTY_NOTICES.md).

Not affiliated with Sony Interactive Entertainment. Only use files you have the right to use.

[Support on Ko-fi](https://ko-fi.com/murums)
