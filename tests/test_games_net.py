"""Gra przez sieć od początku do końca: dwa tablety (kiosk/center.py z ../ha_kiosk i
dzieci/games/net.py z ../ha_kiosk_dzieci) i prawdziwy serwer.

    python tests/test_games_net.py                 centrum uruchomione w tym procesie (bez HA)
    python tests/test_games_net.py 192.168.10.21   serwer pod tym adresem, np. w telefonie
Wynik: GAMES_NET_OK albo GAMES_NET_FAIL.
"""
import asyncio
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
sys.path[:0] = [str(ROOT / "kiosk_center"), str(WS / "ha_kiosk"), str(WS / "ha_kiosk_dzieci")]
ADDRESS = sys.argv[1] if len(sys.argv) > 1 else ""
os.environ.update({"DATA_DIR": tempfile.mkdtemp(prefix="kc_gry_"), "KIVY_NO_ARGS": "1",
                   "KIVY_LOG_MODE": "PYTHON"})

from kivy.clock import Clock  # noqa: E402

from dzieci.games.net import GameNet  # noqa: E402
from kiosk import center as kcenter  # noqa: E402
from kiosk.center import CenterLink  # noqa: E402

TCP, UDP = 47730, 47731
ERRORS = []


def check(cond, text):
    print(("OK   " if cond else "BŁĄD ") + text)
    if not cond:
        ERRORS.append(text)


def wait(cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        Clock.tick()
        if cond():
            return True
        time.sleep(0.02)
    return False


def start_local():
    from center.server import Center
    from center.store import Store
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    ha, energy = MagicMock(), MagicMock()
    ha.state.return_value = None
    store = Store(os.environ["DATA_DIR"])
    for i, name in enumerate(("Test A", "Test B"), 1):
        store.add({"name": name, "ip": f"10.0.0.{i}"})
    center = Center(store, ha, energy, None, TCP, UDP)
    asyncio.run_coroutine_threadsafe(center.start(), loop).result(10)
    # centrum rozpoznaje tablety po adresie IP - każdy łączy się z własnego 127.0.0.x
    connect = kcenter.socket.create_connection
    kcenter.socket.create_connection = lambda addr, timeout: connect(addr, timeout, (addr[0], 0))
    return f"127.0.0.2:{TCP}", f"127.0.0.3:{TCP}"


class Player:
    def __init__(self, name, nick, address):
        self.link = CenterLink(name, "test", {"center": address})
        self.events = []
        self.net = GameNet(self.link, nick, self.events.append)
        self.link.start()

    def got(self, kind, **want):
        ok = wait(lambda: any(e["type"] == kind and all(e.get(k) == v for k, v in want.items())
                              for e in self.events), 5)
        if not ok:
            print("     zdarzenia:", self.events)
        self.events.clear()
        return ok


def main():
    addresses = (ADDRESS, ADDRESS) if ADDRESS else start_local()
    a, b = Player("Test A", "Antek", addresses[0]), Player("Test B", "Mateusz", addresses[1])
    check(wait(lambda: a.net.online and b.net.online), f"oba tablety połączone z {addresses[0]}")
    a.net.request("chess")
    check(a.got("wait", first=True), "pierwszy gracz wybiera kolor")
    b.net.request("chess")
    check(b.got("wait", first=False), "drugi gracz czeka")
    a.net.choose_side("chess", 1)
    check(a.got("start", side=1, first=True, nick="Mateusz"), "start u pierwszego")
    check(b.got("start", side=0, first=False, nick="Antek"), "start u drugiego")
    b.net.send_move("chess", [6, 4, 4, 4])
    check(a.got("move", game="chess", move=[6, 4, 4, 4]), "ruch dotarł")
    a.net.send_move("chess", [1, 4, 3, 4])
    check(b.got("move", move=[1, 4, 3, 4]), "odpowiedź dotarła")
    a.net.leave()
    check(b.got("leave", game="chess"), "wyjście kończy partię u drugiego")
    # wycofanie zgłoszenia
    a.net.request("dots")
    check(a.got("wait", first=True), "zgłoszenie do kropek")
    a.net.cancel()
    b.net.request("dots")
    check(b.got("wait", first=True), "po Anuluj drugi jest pierwszy w kolejce")
    a.net.request("dots")
    b.net.choose_side("dots", 0)
    check(a.got("start", side=1) and b.got("start", side=0), "druga partia")
    # zerwane połączenie w trakcie partii
    b.link.stop()
    check(a.got("leave", game="dots"), "rozłączenie drugiego tabletu kończy partię")
    a.link.stop()


main()
print("GAMES_NET_FAIL" if ERRORS else "GAMES_NET_OK", flush=True)
os._exit(1 if ERRORS else 0)
