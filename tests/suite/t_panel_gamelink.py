# CHECK: group=engine
# (#64) The game page knows a game on today's panel: the right teams and label for a moneyline, a spread and a total, and
# nothing for a ticker the panel doesn't name.
import importlib.util, os, tempfile, time
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.display_score = lambda l, **k: None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
soon = time.time() + 7200
W, S, T = "KXNBAGAME-26NOV22AAABBB-BBB", "KXNBASPREAD-26NOV22AAABBB-BBB3", "KXNBATOTAL-26NOV22AAABBB-210"
items = [{"id": "s", "kind": "single", "game": "Aces at Bees", "kick": soon, "chance": .6, "legs": [{"ticker": W, "pick": "Bees"}]},
         {"id": "l", "kind": "line", "kick": soon, "chance": .5, "legs": [{"ticker": S, "pick": "Bees win by 3.5+ (Aces at Bees)"}]},
         {"id": "t", "kind": "line", "kick": soon, "chance": .5, "legs": [{"ticker": T, "pick": "Over 210.5 (Aces at Bees)"}]}]
E.panel_get = lambda mode="real", day=None: {"items": items}
g = E.idea_game_leg(W)
ok("moneyline: both teams, chance, not started", g and (g["name"], g["opp"], g["kind"], g["state"], g["chance"]) == ("Bees", "Aces", "win", "pre", .6))
g = E.idea_game_leg(S)
ok("spread: teams from the pick's brackets", g and (g["name"], g["opp"], g["kind"], g["label"]) == ("Bees", "Aces", "spread", "Bees win by 3.5+"))
g = E.idea_game_leg(T)
ok("total: headed by the game", g and (g["name"], g["opp"], g["kind"]) == ("Aces at Bees", "", "total"))
ok("a ticker the panel doesn't name: nothing", E.idea_game_leg("KXNBAGAME-NOPE-XXX") is None)
E.panel_get = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("a panel that can't be read: nothing, no error", E.idea_game_leg(W) is None)
