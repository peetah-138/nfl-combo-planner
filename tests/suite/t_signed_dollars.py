# CHECK: group=engine
"""A negative dollar amount in the autopilot / learning text reads "-$0.20", never "$-0.20".
One shared helper (usd_signed) does it; the engine source must not format a signed dollar the old way, and the real
text builders must give the plain form for every level of the Smart Buy dial."""
import os, re, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

ok("a negative is -$0.20", E.usd_signed(-0.2) == "-$0.20")
ok("a positive is $0.10", E.usd_signed(0.1) == "$0.10")
ok("plus=True puts + on a gain only", E.usd_signed(0.1, plus=True) == "+$0.10" and E.usd_signed(-0.1, plus=True) == "-$0.10"
   and E.usd_signed(0, plus=True) == "$0.00")
ok("a value that rounds to zero has no sign", E.usd_signed(-0.001) == "$0.00" and E.usd_signed(-0.0) == "$0.00")
ok("big and fractional amounts", E.usd_signed(-1234.567) == "-$1,234.57" and E.usd_signed("2.5") == "$2.50")
ok("thousands separators, with the + on a gain", E.usd_signed(1234.5, plus=True) == "+$1,234.50" and E.usd_signed(1234.5) == "$1,234.50")
ok("NaN, inf and -inf show a dash, never $nan / $inf",
   all(E.usd_signed(v) == "\u2014" and E.usd_signed(v, plus=True) == "\u2014" for v in (float("nan"), float("inf"), float("-inf"))))

# the real builder: every dial level, with its dollar bar
txts = []
for rec in ("sbev", "skipfilter"):
    for lvl in range(0, len(E.SB_DIAL_BARS)):
        txts.append(E._fal_val_text(rec, lvl))
ok("the dial text never says $-", all("$-" not in t for t in txts))
ok("the -20 cent level reads -$0.20 expected on $5", any("-$0.20 expected on $5" in t for t in txts))
ok("a positive level reads +$0.10", any("+$0.10 expected on $5" in t for t in txts))
ok("level 0 is still 'no extra bar'", E._fal_val_text("sbev", 0) == "no extra bar")

# the source: no dollar sign glued to a number format that can carry a minus
src = open("wahome/engine.py", encoding="utf-8").read()
bad = []
for i, line in enumerate(src.splitlines(), 1):
    if re.search(r"\$\{[^{}]*:\+[,.0-9]*f\}", line) or "$-" in line.replace('"$-"', ""):
        bad.append(i)
ok("no f-string formats a dollar as ${x:+.2f} or writes $- (lines %s)" % bad[:5], not bad)
# every learning/autopilot sentence that prints a gain or net goes through the helper
for name in ("a['net']", "cf['net']", "ev['gain']"):
    ok("%s is never printed as ${...:.2f}" % name, ("${%s:.2f}" % name) not in src)

# a real sentence builder fed negative amounts
w = E.sell_declined_words({"real": 3, "settled": 3, "held": -1.5, "offered": -0.2, "net": -1.3, "right": 1, "unscored": 0})
ok("smart-sell sentence with negatives has no $- and reads -$1.50 / -$0.20", "$-" not in w and "-$1.50" in w and "-$0.20" in w)
loose = [i for i, l in enumerate(src.splitlines(), 1)
         if re.search(r"\$\{(?:ev|a|cf|s)\[['\"](?:gain|net|held|offered)['\"]\]:[,.0-9]*f\}", l) and "abs(" not in l]
ok("no bare ${...['gain'|'net'|'held'|'offered']:.2f} (lines %s)" % loose[:5], not loose)
