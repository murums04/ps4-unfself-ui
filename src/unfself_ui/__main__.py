import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

from . import __version__
from .converter import ConversionError, convert_file


def main():
    parser = argparse.ArgumentParser(description="Convert fake-signed PS4 SELF to ELF.")
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--convert", action="store_true", help="Convert without the UI")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--report", type=Path, help="New JSON report path (--convert)")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--check-ui", type=Path, help=argparse.SUPPRESS)
    checks.add_argument("--check-updates", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.convert:
        if not args.files or args.output_dir is None:
            parser.error("--convert requires input files and --output-dir")
        try:
            if args.report and args.report.is_symlink():
                raise FileExistsError(f"Report path is a symbolic link: {args.report}")
            with args.report.open("x", encoding="utf-8") if args.report else nullcontext() as report:
                results = []
                for source in args.files:
                    try:
                        output = convert_file(source, args.output_dir)
                        results.append({"source": str(source), "status": "converted", "output": str(output)})
                    except ConversionError as error:
                        results.append({"source": str(source), "status": "failed", "error": str(error)})
                if report is not None:
                    json.dump(results, report, indent=2)
        except OSError as error:
            parser.exit(1, f"{parser.prog}: report access failed: {error}\n")
        if args.report is None and sys.stdout is not None:
            print(json.dumps(results, indent=2))
        return int(any(result["status"] == "failed" for result in results))

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from .window import MainWindow
    application = QApplication(sys.argv[:1])
    application.setApplicationName("PS4 Unfself UI")
    application.setOrganizationName("murums")
    application.setStyle("Fusion")
    window = MainWindow()
    window.add_files(args.files)
    window.show()
    if args.check_updates:
        updates = window.update_checker
        completed_requests = []
        updates.manager.finished.connect(lambda reply: completed_requests.append(reply.url().toString()))

        def record_updates():
            try:
                with args.check_updates.open("x", encoding="utf-8") as report:
                    json.dump({"endpoint": updates.endpoint, "state": updates.state,
                               "message": updates.message, "requests": completed_requests}, report)
                application.exit(0 if updates.state in {"current", "available", "unpublished"} else 1)
            except OSError:
                application.exit(1)

        def update_finished():
            if updates.state not in {"idle", "checking"}:
                QTimer.singleShot(0, record_updates)

        updates.changed.connect(update_finished)
    if args.check_ui:
        from PySide6.QtNetwork import QSslSocket

        def record_ui():
            try:
                with args.check_ui.open("x", encoding="utf-8") as report:
                    json.dump({"visible": window.isVisible(), "width": window.width(),
                               "height": window.height(), "platform": application.platformName(),
                               "icon": not window.windowIcon().pixmap(32, 32).isNull(),
                               "tls": QSslSocket.activeBackend() if QSslSocket.supportsSsl() else ""}, report)
                application.exit(0)
            except OSError:
                application.exit(1)

        QTimer.singleShot(250, record_ui)
    else:
        window.update_checker.start_automatic_check()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())

