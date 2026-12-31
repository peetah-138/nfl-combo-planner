# CHECK: group=engine
# tools/fee_mult_report.py: the series list, reading one series, and what the report says. No network.
import importlib.util
import io
import json
import os
import urllib.error

REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("F", os.path.join(REPO, "tools", "fee_mult_report.py"))
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)


def ok(name, cond):
    print(("PASS " if cond else "FAIL ") + name)


names = F.series_list('"series": "KXNBAGAME,KXMLSGAME" x "KXUFCFIGHT" KXNBAGAME')
ok("game series gain spread and total twins", names == ["KXMLSGAME", "KXMLSSPREAD", "KXMLSTOTAL", "KXNBAGAME",
                                                        "KXNBASPREAD", "KXNBATOTAL", "KXUFCFIGHT"])


def opener(payload=None, err=None):
    def f(req, timeout=0):
        if err:
            raise err
        return io.BytesIO(json.dumps(payload).encode())
    return f


ok("a series is read", F.read_series("X", opener({"series": {"fee_type": "quadratic", "fee_multiplier": 0.5}})) == ("quadratic", 0.5))
ok("no such series is None", F.read_series("X", opener(err=urllib.error.HTTPError("u", 404, "n", {}, None))) is None)
ok("a refused read is an error, not a fee", F.read_series("X", opener(err=urllib.error.HTTPError("u", 429, "n", {}, None))) == "error")
ok("a missing multiplier is an error", F.read_series("X", opener({"series": {"fee_type": "quadratic"}})) == "error")
text = F.report({"A": ("quadratic", 1.0), "B": ("quadratic_with_maker_fees", 1.0), "C": ("quadratic", 0.5), "D": None, "E": "error"})
ok("only the different ones are listed", "  A:" not in text and "B: fee_type quadratic_with_maker_fees" in text
   and "C: fee_type quadratic, multiplier 0.5" in text and "1 charge the standard" in text)
ok("unreadable series are named", "Couldn't read 1: E" in text)
ok("nothing read says so", "Nothing was read" in F.report({"E": "error"}))
