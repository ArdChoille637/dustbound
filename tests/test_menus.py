"""The menus (dbound/menus.py) run headless: lists that scroll once they outgrow the screen
(runtime:R13), saving from the START menu, and the options that are kept on the card."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import FakeVM, boot, new_game, press, read_on, log_of
from dbound import data, savefile
from dbound.app import OPTS
from dbound.menus import window, START_ITEMS


def test_window_keeps_the_selection_on_screen():
    for n in range(0, 40):
        for rows in (1, 5, 6, 8, 10):
            tops = [window(sel, n, rows) for sel in range(max(n, 1))]
            for sel, top in enumerate(tops):
                assert top >= 0 and (n <= rows) == (top == 0 and max(tops) == 0)
                assert top <= sel < top + rows or n == 0
                assert top + rows <= n or top == 0          # never scrolls past the end
            assert tops == sorted(tops)                     # moving down never scrolls up


def start_item(app, name):
    if app.mode != "world":
        press(app, "b")
    app.sel["start"] = 0
    press(app, "start")
    assert app.mode == "start"
    for _ in range(START_ITEMS.index(name)):
        press(app, "down")
    press(app, "a")
    if name == "SAVE":                          # the save slots, on this run's own
        assert app.mode == "slots"
        press(app, "a")


def drawn(vm, names):
    """The names on the frame last shown -> [(y, name)] top to bottom."""
    return sorted((vm.draw.at[s][1], s) for s in vm.draw.shown if s in names)


def test_todays_lists_show_every_entry():
    app, vm = new_game()
    for sp in data.DEX:
        app.w.own(sp)
    for n in data.NOTES:
        app.w.find_note(n[0])
    start_item(app, "DEX")
    seen = []
    for _ in data.DEX:                          # 16 species in 10 rows: walk down the whole list
        seen += [s for y, s in drawn(vm, data.DEX) if s not in seen]
        press(app, "down")
    assert app.mode == "dex" and seen == list(data.DEX) and len(data.DEX) > 10
    press(app, "left")                          # the notes: the dex's last page
    titles = [n[1] for n in data.NOTES]
    assert app.mode == "notes"
    seen = []
    for _ in titles:
        seen += [s for y, s in drawn(vm, titles) if s not in seen]
        press(app, "down")
    assert seen == titles


def test_the_bag_and_sell_list_show_items_no_shop_sells():
    data.ITEMS["Test Rev"] = (500, "revive", 50, "Brings a critter back.")
    data.BAG = data.BAG + ("Test Rev",)
    try:
        app, vm = new_game()
        app.w.bag = {"Test Rev": 1, "Stim": 2}
        assert app.bag_rows() == ["Stim", "Test Rev"] and app.sell_rows() == ["Stim", "Test Rev"]
        app.w.party[0].hp = 0
        start_item(app, "BAG")
        press(app, "down", "a", "a")            # Test Rev, then the fainted starter
        assert "Gilla is back on / its feet!" in read_on(app)
        assert app.w.party[0].hp == app.w.party[0].maxhp // 2 and app.w.bag["Test Rev"] == 0
        assert app.w.stats["use:Test Rev"] == 1
    finally:
        del data.ITEMS["Test Rev"]
        data.BAG = data.BAG[:-1]


def test_a_shop_sells_its_own_stock_under_its_own_name():
    app, vm = new_game()
    app.open_shop({"id": "trader", "name": "Ada", "role": "shop", "stock": ("Antidote", "Snare")})
    app.redraw()
    assert "Ada: What'll it be?" in vm.draw.shown
    press(app, "a")                             # BUY
    assert app.mode == "shop" and app.stock() == ("Antidote", "Snare")
    assert {"Antidote", "Snare", "CANCEL"} <= set(vm.draw.shown) and "Super Stim" not in vm.draw.shown
    caps, snares = app.w.caps, app.w.bag.get("Snare", 0)
    press(app, "down", "a", "a")                # Snare x1
    assert app.w.bag["Snare"] == snares + 1 and app.w.caps == caps - data.ITEMS["Snare"][0]
    app.open_shop()                             # no npc: the usual stock, the usual clerk
    assert app.stock() == data.SHOP and app.clerk["name"] == "Clerk"


def long_lists(times=3):
    """Three times today's content, to see the screens Phase 2 will have."""
    old = (data.DEX, data.NOTES, data.SHOP, dict(data.ITEMS), data.BAG)
    extra = {"Item %02d" % i: data.ITEMS["Stim"] for i in range(8)}
    data.ITEMS.update(extra)
    data.DEX = data.DEX * times
    data.NOTES = tuple((n[0], "%s %d" % (n[1], k)) + n[2:] for k in range(times) for n in data.NOTES)
    data.SHOP = data.SHOP + tuple(sorted(extra))
    data.BAG = data.BAG + tuple(sorted(extra))
    return old


def restore(old):
    data.DEX, data.NOTES, data.SHOP = old[:3]
    data.ITEMS.clear()
    data.ITEMS.update(old[3])
    data.BAG = old[4]


def scroll_check(app, vm, names, key, rows, y0, y1):
    """Walk the whole list: the selection is always drawn, inside the box, with at most `rows`."""
    for i in range(len(names) + 2):
        sel = app.sel.get(key, 0)
        seen = drawn(vm, set(names))
        assert len(seen) <= rows, (key, i, seen)
        assert all(y0 <= y <= y1 for y, s in seen), (key, seen)
        assert names[sel] in [s for y, s in seen], (key, sel, seen)
        press(app, "down")
    for _ in range(3):
        press(app, "up")
    assert names[app.sel.get(key, 0)] in [s for y, s in drawn(vm, set(names))]


def test_long_lists_scroll_instead_of_running_off_the_box():
    old = long_lists()
    try:
        app, vm = new_game()
        for sp in set(data.DEX):
            app.w.own(sp)
        for n in data.NOTES:
            app.w.find_note(n[0])
        for it in data.SHOP:
            app.w.bag[it] = 2
        app.w.caps = 99999
        start_item(app, "DEX")
        press(app, "left")                      # the notes: the dex's last page
        assert app.mode == "notes"
        scroll_check(app, vm, [n[1] for n in data.NOTES], "notes", 8, 30, 200)
        press(app, "right")
        assert app.mode == "dex"
        for i in range(len(data.DEX) + 2):                  # (dex names repeat, so count rows)
            rows = [s for s in vm.draw.shown if s in set(data.DEX)]
            assert 10 <= len(rows) <= 11                    # ten rows, and the name beside the picture
            press(app, "down")
        press(app, "b", "b")
        start_item(app, "BAG")
        assert app.mode == "bag"
        bag = [s for s in app.bag_rows()]
        for i in range(len(bag) + 3):
            sel = app.sel["bag"]
            lines = [s for s in vm.draw.shown if s == "CANCEL" or s[:12].strip() in bag]
            assert len(lines) <= 6 and all(vm.draw.at[s][1] < 224 - 16 for s in lines), lines
            want = "CANCEL" if sel == len(bag) else bag[sel]
            assert any(s.startswith(want) for s in lines), (sel, lines)
            press(app, "down")
        press(app, "b", "b")
        assert app.mode == "world"
        app.sel["shop"] = 0
        app.mode = "shop"
        app.redraw()
        scroll_check(app, vm, list(data.SHOP) + ["CANCEL"], "shop", 5, 90, 210)
        app.sel["sell"] = 0
        app.mode = "sell"
        app.redraw()
        scroll_check(app, vm, app.sell_rows() + ["CANCEL"], "sell", 5, 90, 210)
    finally:
        restore(old)


# ---- START -> SAVE, and options.json (tooling:F11)
def test_save_from_the_start_menu_writes_the_save_then_keeps_a_backup():
    app, vm = new_game()
    start_item(app, "SAVE")
    read_on(app)
    assert json.loads(vm.storage.files[savefile.SAVE])["n"]["saves"] == 1
    assert savefile.BAK not in vm.storage.files and app.has_save
    if app.mode != "world":
        press(app, "b")
    start_item(app, "SAVE")
    read_on(app)
    assert json.loads(vm.storage.files[savefile.SAVE])["n"]["saves"] == 2
    assert json.loads(vm.storage.files[savefile.BAK])["n"]["saves"] == 1
    assert log_of(vm).count("saved") == 2


def test_a_failed_save_says_so_and_does_not_count():
    app, vm = new_game()
    vm.storage.fail = (savefile.SAVE,)
    start_item(app, "SAVE")
    said = read_on(app)
    assert any("fail" in p.lower() for p in said), said
    assert app.w.stats.get("saves", 0) == 0 and "save FAILED" in log_of(vm) and not app.has_save


def test_options_are_kept_on_the_card_and_read_back():
    app, vm = new_game()
    start_item(app, "OPTIONS")
    assert app.mode == "options"
    press(app, "a")                             # MUSIC off
    press(app, "down", "down", "left", "left")  # VOLUME 60 -> 40
    press(app, "down", "left")                  # SCREEN one step down
    press(app, "b")
    o = json.loads(vm.storage.files[OPTS])
    assert o == {"music": False, "sfx": True, "vol": 40, "bright": 80}
    assert vm.audio.volume == 40 and vm.draw.brightness[-1] == 80
    app.stop()
    vm2 = FakeVM()
    vm2.storage.files[OPTS] = vm.storage.files[OPTS]
    again, vm2 = boot(vm2)
    assert not again.snd.music_on and again.snd.sfx_on and again.snd.volume == 40 and again.bright == 80
    assert vm2.audio.played == [] and vm2.draw.brightness == [80]
    assert sorted(p for p in vm.storage.files if p.startswith("picoware/dustbound/")) == [
        "picoware/dustbound/log.txt", "picoware/dustbound/options.json"]


def test_the_save_folder_never_holds_more_than_its_six_files():
    """docs/HARDWARE.md: a folder the device made is only safe for seven files."""
    app, vm = new_game()
    for _ in range(2):
        start_item(app, "SAVE")
        read_on(app)
        if app.mode != "world":
            press(app, "b")
    app.save(1)
    app.save(2)
    app.save(1)
    start_item(app, "OPTIONS")
    press(app, "b")
    assert sorted(p.rsplit("/", 1)[1] for p in vm.storage.files if p.startswith("picoware/dustbound/")) == [
        "log.txt", "options.json", "save.bak", "save.json", "save2.json", "save3.json"]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "menu tests passed")
