"""ZS+ 1.9.9's rules for several factions, as far as this mod touches them. Written from reading what ZS+ does, none of
its code is here. It proves the mod's logic against that reading, not the reading itself.
"""
from factiongame import CC, GA, OBJ, Fn, Game

LB = "The Left Behind"


class ZsGame(Game):
    """named: a mod called Dual Faction... is on, so ZS+ says yes by itself. old: ZS+ from before these rules."""
    def __init__(self, save, named=False, old=False, **k):
        self.now, self.named, self.old, self.asked = 1000., named, old, []
        save["rep"].setdefault(LB, 300.)
        super().__init__(save, **k)
        self.G["zsmp"] = {}; self.ticks = 0
    def _factory(self):
        api = super()._factory(); api["current_time_get"] = Fn(lambda: self.now); return api
    def allowed(self):
        a = self.G.get("zsmp_dfc")
        if not (a and 0 <= self.now - a["t"] < 1000): a = self.G["zsmp_dfc"] = {"t": self.now, "v": self.named}
        return a["v"]
    def member(self, f):
        if f == self.G["faction_joined"]: return True
        return not self.old and self.allowed() and self.G["zsmp_dfm"][{GA: "ga", CC: "cc", LB: "lb"}[f]]
    def several(self): return not self.old and sum(bool(v) for v in self.G["zsmp_dfm"].values()) >= 2
    def controller_create(self):
        super().controller_create()
        if self.old: return
        m = self.G["zsmp_dfm"] = {k: self.save.get("dual_" + k, False) for k in ("ga", "cc", "lb")}
        j = self.G["faction_joined"]
        for k, f in (("ga", GA), ("cc", CC), ("lb", LB)): m[k] = m[k] or j == f
        if self.allowed(): self.G["faction_joined"] = LB if m["lb"] else j or (GA if m["ga"] else CC if m["cc"] else "")
    def faction_save(self):
        super().faction_save()
        if not self.old and self.allowed():
            for k, f in (("ga", GA), ("cc", CC), ("lb", LB)): self.save["dual_" + k] = self.G["zsmp_dfm"][k] or self.G["faction_joined"] == f
    def add_rep(self, f, n):
        if self.old or not self.allowed(): return super().add_rep(f, n)
        if n < 0: return
        prev = self.rep(f); self._set(f, min(prev + n, max(prev, 1000 if self.member(f) else 599)), prev)
    def frame(self, n=1):
        for _ in range(n):
            self.now += 16.; self.ticks += 1
            if self.ticks % self.every == 0: self.rivals()
            super().frame()
    every = 60
    def rivals(self):
        """Once a second in any room, player or not, before the other steps: cut the rivals to 249 and save."""
        j = self.G["faction_joined"]
        if j == "" or (not self.old and self.allowed()) or self.several() or self.friends_taken(): return
        for f in (GA, CC) if j == LB else (LB,):
            if self.rep(f) > 249 and not (f == LB and self.rep(LB) >= 600):
                self.faction_set_rep("Player", f, 249.); self.save["rep"] = dict(self.G["rep"])
    def join(self, f):
        G = self.G
        if self.old or not self.allowed():
            if f != LB: return super().join(f)
            if G["faction_joined"] != "" or self.rep(LB) < 450: return False
            G["faction_joined"] = LB; return True
        if self.member(f) or self.rep(f) < 450: return False
        G["zsmp_dfm"][{GA: "ga", CC: "cc", LB: "lb"}[f]] = True
        if f == LB or G["faction_joined"] == "": G["faction_joined"] = f
        self.faction_save(); return True
    def generate(self, g):
        if g["state"] in (1, 13): self.asked.append(not self.old and self.allowed())
        super().generate(g)
