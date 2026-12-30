"""The pocket server's page for phone browsers (server/page.html), driven in a real browser by
tests/link_browser.js against a real server, where node and Playwright are installed (the cloud
containers have them). Without them these tests are skipped, and the last line says so."""
import json, os, shutil, subprocess, sys, tempfile, time
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_make_server import STATUS, ask, free_port     # noqa: E402
OUT = tempfile.mkdtemp(prefix="dbpage")
skipped = []


def visit(scene):
    """One scene on a server of its own: -> what the phones saw, or None if there is no browser."""
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_server.py"), OUT], check=True,
                   stdout=subprocess.DEVNULL)
    port = free_port()
    srv = subprocess.Popen([sys.executable, "main.py", str(port)], cwd=os.path.join(OUT, "dustbound-server"),
                           stdout=subprocess.DEVNULL)
    try:
        for _ in range(100):
            time.sleep(0.05)
            try:
                ask(port, {"op": "hi"})
                break
            except OSError:
                pass
        try:
            r = subprocess.run(["node", os.path.join(ROOT, "tests", "link_browser.js"),
                                "http://127.0.0.1:%d/" % port, scene], capture_output=True, text=True, timeout=180)
        except FileNotFoundError:
            r = None
    finally:
        srv.terminate()
        srv.wait()
    if r is None or r.returncode == 3:
        skipped.append(scene)
        return None
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["errors"] == [], got
    return got["saw"]


def test_two_phones_find_each_other_and_fight_it_out():
    saw = visit("match")
    if saw:
        a, z = saw["ends"]
        assert (a == "You win!") + (z == "You win!") == 1 or a == z == "Nobody is left standing.", saw
        assert "You win!" not in (a, z) or " wins." in a + z, saw
        assert saw["dimmed"] and saw["turns"] >= 4, saw          # with three picked the rest rest
        assert saw["keys"] == ["Fight again", "Pick others"], saw


def test_a_page_that_is_loaded_again_goes_back_to_its_match():
    saw = visit("reload")
    if saw:
        assert saw["was"] == saw["is"] and len(saw["is"][0]) == 2, saw
        assert saw["picked"] == ["Yipper, FERAL, picked as number 1", "Rattler, VENOM, picked as number 2"], saw


def test_the_keys_stay_put_while_nothing_happens():
    saw = visit("steady")
    if saw:
        assert saw["same"] and saw["asked"] and saw["back"], saw
        assert saw["why"].startswith("Head: "), saw
        assert saw["ails"] == list(STATUS), saw         # each of the game's statuses has its short word


def test_a_server_that_is_gone_or_has_forgotten_is_said_plainly():
    saw = visit("lost")
    if saw:
        assert saw["end"] == "This match is gone: you were away too long.", saw


def test_a_join_whose_answer_is_lost_does_not_meet_itself():
    saw = visit("twice")
    if saw:
        assert saw["heard"] >= 1 and saw["said"] == "Waiting for another player.", saw


def test_a_move_tapped_while_the_page_asks_for_news_counts():
    saw = visit("tap")
    if saw:
        assert saw["ops"][0] == "poll" and "act" in saw["ops"], saw


def test_back_is_back_and_a_second_tap_does_no_harm():
    saw = visit("back")
    if saw:
        assert all(saw[k].startswith("Pick up to three critters.") for k in ("at", "then", "end")), saw


def test_a_page_loaded_again_on_a_bad_line_asks_until_it_knows():
    saw = visit("slept")
    if saw:
        assert saw == {"lost": 2, "said": "Orders for Yipper?"}, saw


def test_an_old_browser_will_do():
    saw = visit("old")
    if saw:
        assert saw["gap"] >= 6, saw


def test_a_small_phone_and_one_held_sideways_show_what_matters():
    for s in visit("small") or ():
        assert s["named"] >= 0, s                       # who you are is said before you scroll
        assert s["wide"] <= s["width"], s               # nothing sticks out
        assert s["apart"] >= 0, s                       # no name runs into the other one's picture
        assert s["moves"] <= s["height"], s             # and nobody has to look for the moves


if __name__ == "__main__":
    n = 0
    try:
        for k, f in list(globals().items()):
            if k.startswith("test_"):
                f(); n += 1
    finally:
        shutil.rmtree(OUT)
    print(n - len(skipped), "link page tests passed" + (" (%d skipped: no browser)" % len(skipped) if skipped else ""))
