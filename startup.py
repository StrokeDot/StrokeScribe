"""Visible startup diagnostics for the Windows launcher."""
import sys, os, time, traceback, faulthandler
T0 = time.perf_counter()
from pathlib import Path

root=Path(__file__).resolve().parent


def _error_box(text):
    """The installed app has no console: show start-up problems in a window."""
    if sys.platform=='win32':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,text,'StrokeScribe could not start',0x10)
        except Exception:
            pass


def recover_pending_update():
    """Recover an interrupted file transaction before any GUI or render imports.

    This uses the already-present updater module from the application folder.
    It is safe to call repeatedly: no pending journal is a normal no-op.
    """
    # HENRY II 2026-12-24: no journal, nothing to recover: the updater (and the internet parts
    # it needs) is then not loaded before the opening screen. test_start_ahead guards the name.
    if not (root/'.strokescribe-update-journal.json').is_file():
        return {'recovered': False}
    import updater
    return updater.recover_interrupted_update(root)


def main():
    # Only when started by the launcher: export worker processes import this
    # file under another name and must not open a window or touch the log.
    os.chdir(root)
    if sys.platform=='win32':
        # exp.8 (the user: Task Manager showed "Python"): the installed app runs as its own
        # StrokeScribe.exe (win_branding.py); an installation started on Python's pythonw.exe
        # makes it once and starts again through it.
        try:
            import win_branding
            launcher=win_branding.startup_launcher(root)
            if launcher is not None:
                import subprocess
                env=dict(os.environ,STROKESCRIBE_LAUNCHER='1')
                subprocess.Popen([str(launcher),str(root/'startup.py'),*sys.argv[1:]],cwd=str(root),env=env)
                return
        except Exception:
            pass                        # it goes on as before (as "Python")
        try:
            # Own taskbar icon (matches the Start menu shortcut of the installer).
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('StrokeDot.StrokeScribe')
        except Exception:
            pass
    try:
        import start_ahead                  # Windows checks the program files side by side
        start_ahead.open_files()
    except Exception:
        pass
    log_dir=root
    try:
        (root/'startup.log').open('a').close()
    except OSError:
        log_dir=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'StrokeScribe'
        log_dir.mkdir(parents=True,exist_ok=True)
    log=(log_dir/'startup.log').open('w',encoding='utf-8')
    def stage(message):
        print(message,flush=True)
        log.write(message+'\n'); log.flush()

    intro=None
    def close_intro():
        # Never leave the opening screen over an error message.
        try:
            if intro is not None: intro.close()
        except Exception:
            pass
    try:
        faulthandler.enable(file=log)
        faulthandler.dump_traceback_later(20,file=log)
        stage('Checking unfinished updates...')
        recovered = recover_pending_update()
        if recovered['recovered']:
            stage('Recovered interrupted update; restored version ' + str(recovered.get('version')))
        stage('Starting StrokeScribe...')
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QTimer
        stage('Creating the Windows interface...')
        app=QApplication(sys.argv); app.setStyle('Fusion')
        # HENRY II 2026-12-22: opening screen like Scriptoria's; the program loads behind it.
        if os.environ.get('STROKESCRIBE_STARTUP_TEST')!='1':
            try:
                import intro as intro_screen
                intro=intro_screen.Intro('STROKESCRIBE', root/'assets'/'strokescribe_logo.png', '#9A82FF')
                intro.start()
                import start_ahead
                intro.wait(start_ahead.load_program)
            except Exception:
                traceback.print_exc(file=log); log.flush()
                close_intro(); intro=None
        from app import Window
        from engine import import_svg
        t_imports = time.perf_counter()
        stage('Loading controls...')
        window=Window()
        t_window = time.perf_counter()
        if len(sys.argv)>1:
            stage('Loading drawing: '+sys.argv[1])
            window.set_drawing(import_svg(Path(sys.argv[1])))
        window.showMaximized(); window.raise_(); window.activateWindow()   # exp.171: always full screen (it sometimes opened half off the screen)
        # HENRY II 2026-12-04: "Restart now" reopens the project that was open.
        reopen=os.environ.pop('STROKESCRIBE_REOPEN','')
        reopen=Path(reopen) if reopen.lower().endswith('.strokescribe') else None
        if reopen is not None and not reopen.is_file():
            reopen=None
        if len(sys.argv)<=1:
            window.show_home()          # exp.107: start on Home, not in a project
            if reopen is not None:
                stage('Reopening project: '+str(reopen))
                # after the window is on the screen at its full size (the Opening card covers all of it)
                QTimer.singleShot(400, lambda: window.home_open(str(reopen)))
        window.close_to_home=True       # exp.109: X in a project goes back to Home
        if intro is not None:
            QTimer.singleShot(60, intro.finish)
        def shown():
            # exp.130: how long starting took, in the user's log (to make it faster).
            try:
                import applog
                applog.info('Start: window on screen after %.1f s (loading the program %.1f s, '
                            'building the window %.1f s)' % (time.perf_counter() - T0, t_imports - T0,
                                                             t_window - t_imports))
                if intro is not None and start_ahead.LOADED:
                    # the loading time above includes waiting for the opening animation
                    applog.info('Start: program loaded after %.2f s, then %.2f s waiting for the opening animation'
                                % (start_ahead.LOADED - T0, max(0., t_imports - start_ahead.LOADED)))
            except Exception:
                pass
        QTimer.singleShot(0, shown)
        def compile_ahead():
            # exp.130: after an update, every part of the program is read and prepared the
            # first time it is used (a pause when you first open a panel or export). Here
            # it is prepared in the background, at low priority, while you look at Home.
            try:
                import subprocess
                flags = 0
                if sys.platform == 'win32':
                    flags = 0x08000000 | 0x00004000      # no window, below normal priority
                subprocess.Popen([sys.executable, '-m', 'compileall', '-q', '-l', str(root)],
                                 cwd=str(root), creationflags=flags, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        if os.environ.get('STROKESCRIBE_STARTUP_TEST') != '1':
            QTimer.singleShot(6000, compile_ahead)
        def ready():
            stage(f'Ready: {len(window.drawing.strokes)} strokes loaded. Press Play in the StrokeScribe window.')
            faulthandler.cancel_dump_traceback_later()
            if os.environ.get('STROKESCRIBE_STARTUP_TEST')=='1':
                window.grab().save(str(root/'test-output'/'native-startup.png'))
                QTimer.singleShot(1000,app.quit)
        QTimer.singleShot(500,ready)
        result=app.exec()
        log.close(); sys.exit(result)
    except Exception:
        close_intro()
        if sys.stderr is not None: traceback.print_exc()
        traceback.print_exc(file=log); log.flush()
        print('Startup failed. Details are saved in startup.log beside this launcher.',flush=True)
        _error_box('StrokeScribe could not start.\n\n'+traceback.format_exc()[-1500:]+
                   '\n\nDetails: '+str(log_dir/'startup.log'))
        sys.exit(1)


if __name__=='__main__':
    main()
