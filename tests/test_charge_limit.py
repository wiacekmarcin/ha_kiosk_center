"""Test limitu czasu ładowania (charge_max_hours) i przerwy po limicie - bez HA i ffmpeg.
Uruchomienie: python tests/test_charge_limit.py (z katalogu repozytorium, wymaga aiohttp)."""
import asyncio
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kiosk_center"))
from center.energy import EnergyMeter      # noqa: E402
from center.server import Center           # noqa: E402
from center.store import ConfigError, Store  # noqa: E402

errors = []


def check(cond, msg):
    print(("OK   " if cond else "BŁĄD ") + msg)
    if not cond:
        errors.append(msg)


class FakeHA:
    def __init__(self):
        self.states, self.calls = {}, []

    def listen(self, fn):
        pass

    def state(self, eid):
        s = self.states.get(eid)
        return s["state"] if s else None

    def number(self, eid):
        return None

    async def call(self, domain, service, data):
        self.calls.append((domain, service, data["entity_id"]))
        self.states[data["entity_id"]] = {"state": "on" if service == "turn_on" else "off",
                                          "last_changed": datetime.now(timezone.utc).isoformat()}


def ago(hours):
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


async def main():
    store = Store(tempfile.mkdtemp())
    t = store.add({"name": "Hol", "ip": "10.0.0.1", "switch_entity": "switch.ladowarka"})
    tid = t["id"]
    check(store.tablets[tid]["charge_max_hours"] == 6, "nowy tablet: domyślny limit 6 h")
    try:
        store.update(tid, {"charge_max_hours": "abc"})
        check(False, "błędna wartość odrzucona")
    except ConfigError as e:
        check("0-48" in str(e), f"błędna wartość odrzucona: {e}")
    ha = FakeHA()
    c = Center(store, ha, EnergyMeter(store, ha), None)

    ha.states["switch.ladowarka"] = {"state": "on", "last_changed": ago(2)}
    await c._charge_limit(tid)
    check(ha.calls == [], "włączony 2 h: bez reakcji")

    ha.states["switch.ladowarka"] = {"state": "on", "last_changed": ago(6.1)}
    await c._charge_limit(tid)
    check(ha.calls == [("switch", "turn_off", "switch.ladowarka")], f"włączony 6,1 h: wyłączenie {ha.calls}")

    c.status[tid] = {"battery": 10}
    await c._charge_control(tid)
    check(len(ha.calls) == 1, "w przerwie: próg baterii nie włącza zasilacza")
    await c._switch(tid, True, "brak połączenia")
    check(len(ha.calls) == 1, "w przerwie: brak połączenia nie włącza zasilacza")

    c.charge_block_until[tid] = 0             # koniec przerwy (symulacja upływu 1 h)
    await c._charge_control(tid)
    check(ha.calls[-1] == ("switch", "turn_on", "switch.ladowarka"), "po przerwie: próg baterii włącza")

    store.update(tid, {"charge_max_hours": 0})
    ha.calls.clear()
    ha.states["switch.ladowarka"] = {"state": "on", "last_changed": ago(30)}
    await c._charge_limit(tid)
    check(ha.calls == [], "limit 0: bez wyłączania nawet po 30 h")

    store.update(tid, {"charge_max_hours": 6})
    ha.states["switch.ladowarka"] = {"state": "on", "last_changed": "2026-11-29T01:00:00Z"}
    await c._charge_limit(tid)
    check(ha.calls and ha.calls[-1][1] == "turn_off", "format czasu z 'Z' rozpoznany")

asyncio.run(main())
print("WYNIK:", "OK" if not errors else f"{len(errors)} błędów")
sys.exit(1 if errors else 0)
