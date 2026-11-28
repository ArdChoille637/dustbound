# picoware/apps/Dustbound.py - Game Boy-style critter-catching RPG (thin entry point).
# Helper modules live in picoware/apps/dbound/ (named differently: the SD card is FAT and
# case-insensitive, so "dustbound/" would collide with this file's module name).
_app = None


def start(view_manager) -> bool:
    global _app
    try:
        from dbound.app import App
        _app = App(view_manager)
        _app.redraw()
        return True
    except Exception as e:
        print("[Dustbound] start failed:", type(e).__name__, e)
        _app = None
        return False


def run(view_manager) -> None:
    if _app is None:
        view_manager.back()
        return
    _app.tick()


def stop(view_manager) -> None:
    global _app
    from gc import collect
    if _app is not None:
        try:
            _app.stop()
        except Exception:
            pass
    _app = None
    collect()
