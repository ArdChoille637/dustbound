# dbound/converse.py - the dialogue screen (mixin for App): plays a tree from talk.txt or the
# ending from ending.txt through talk.Talk. Text goes through the normal script queue (A turns
# the page); choices are a menu over the text box, and the last line spoken stays in the box
# while you choose. Screen effects ("fight", "note.heat", "title.Dry_Wells", ...) are run here.
from dbound import talk, blackbox
from dbound.book import Book
from dbound.ui import S0, S2, S3, F_M, F_B, TEXT_Y

TALK = Book("talk.txt")
ENDING = Book("ending.txt")
CHOICE_PITCH = 20


class Converse:
    def open_talk(self, tid, npc=None, done=None, book=TALK):
        """Start tree tid. npc is who's talking (for "fight"); done() runs when it ends. A tree
        the card can't give us falls back to a plain line, so the game always goes on."""
        tk = talk.load(book, self.vm.storage, tid, self.w)
        self.tk = tk
        self.tk_npc, self.tk_done, self.tk_title, self.tk_sel = npc, done, None, 0
        self.tk_prev = self.mode if self.mode not in ("talk", "yesno") else "world"
        self.mode = "talk"
        if tk is None:
            blackbox.line("talk %s unreadable" % tid)
            self.front(self.pg(["..."]) + [("do", self.talk_end)])
            return
        self.w.count("talks")
        self.talk_next()

    def talk_next(self):
        tk = self.tk
        ev = tk.step()
        k = ev[0]
        if k == "say":                          # each line starts its own page (a new speaker)
            items = []
            for ln in ev[1]:
                items += self.pg(ln)
            self.front(items + [("do", self.talk_next)])
        elif k == "choose":
            self.mode = "talk"
            self.tk_sel = 0
            self.redraw()
        elif k == "fx":
            self.talk_fx(ev[1])
        else:
            self.talk_end()

    def talk_fx(self, t):
        nxt = [("do", self.talk_next)]
        if t == "fight":
            n = self.tk_npc
            self.tk.node = None             # the conversation ends in the fight
            self.tk.fx = []
            self.talk_close()
            if n is not None and "team" in n:
                self.front([("do", self.start_battle, self.w.trainer_team(n), n)])
            return
        if t == "heal":
            self.front(nxt)
            self.doc_heal()
            return
        if t in ("shop", "starter", "ending", "end"):
            self.tk.node = None
            self.tk.fx = []
            done = self.tk_done
            self.talk_close()
            if t == "shop":
                self.front([("do", self.open_shop)])
            elif t == "starter":
                self.front([("do", self.open_starter)])
            elif t == "ending":
                self.front([("do", self.play_ending)])
            if done and t == "end":
                self.front([("do", done)])
            return
        if t == "legacy":                       # (talk.apply already marked the run finished)
            blackbox.line("ending reached")
        elif t[:5] == "note.":
            self.front([("do", self.got_note, t[5:])] + nxt)
            return
        elif t[:6] == "title.":
            self.tk_title = t[6:].replace("_", " ") or None
            self.last_page = None
        elif t[:4] == "sfx.":
            self.snd.sfx(t[4:])
        elif t[:7] == "jingle.":
            self.snd.jingle(t[7:])
        self.front(nxt)

    def talk_close(self):
        self.mode = self.tk_prev
        self.tk = None
        self.tk_title = None

    def talk_end(self):
        """The tree ran out. A trainer who spotted you and wasn't talked down still fights."""
        n, done = self.tk_npc, self.tk_done
        fought = self.tk is not None and self.tk.fought
        self.talk_close()
        if n is not None and "team" in n and not self.w.beaten(n) and not fought:
            self.front([("do", self.start_battle, self.w.trainer_team(n), n)])
        elif done:
            self.front([("do", done)])

    # ---- the ending: epilogue slides from ending.txt
    def play_ending(self):
        blackbox.mark("ending")
        self.open_talk("ending", None, self.after_ending, ENDING)

    def after_ending(self):
        if "end" not in self.w.flags:           # ending.txt couldn't be read: still finish
            self.w.seal_legacy()
        self.ask(["Save your legacy for", "NEW GAME+?"], self.do_save)

    # ---- screen + input
    def d_talk(self):
        g = self.g
        if self.tk_title:
            g.clear(S3)
            g.rect(40, 96, 240, 2, S2)
            g.center(108, self.tk_title, S0, F_B)
            g.rect(40, 134, 240, 2, S2)
        else:
            getattr(self, "d_" + self.tk_prev)()
        tk = self.tk
        if self.page is not None or tk is None or not tk.shown:
            if self.page is None and self.last_page:
                g.textbox(self.last_page, more=False)
            return
        if self.last_page:
            g.textbox(self.last_page, more=False)
        labels = [c[2] for c in tk.shown]
        h = 20 + CHOICE_PITCH * len(labels)
        g.menu(0, TEXT_Y - h, 320, labels, self.tk_sel, F_M, CHOICE_PITCH)

    def k_talk(self, k):
        tk = self.tk
        if tk is None or not tk.shown:
            return
        n = len(tk.shown)
        if k in ("up", "down"):
            self.tk_sel = (self.tk_sel + (1 if k == "down" else -1)) % n
            self.snd.sfx("blip")
            self.redraw()
        elif k == "a":
            self.snd.sfx("blip")
            tk.pick(self.tk_sel)
            self.last_page = None
            self.talk_next()
            self.run_q()
