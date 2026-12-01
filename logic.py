"""Arayüzden bağımsız yardımcı mantık (Qt gerektirmez, doğrudan test edilebilir)."""
import base64
import copy
import csv
import io
import math
import re
import time
from collections import deque
from datetime import datetime
from i18n import tr

VERSION = "1.0.0"

TEMP_NAMES = {"edge": tr("Kenar"), "junction": "Junction", "mem": tr("Bellek"),
              "vrgfx": "VRM GFX", "vrmem": tr("VRM bellek"), "vrsoc": "VRM SoC"}


def temp_label(key):
    """Sensör anahtarının okunabilir adı (bilinmiyorsa anahtarın kendisi)."""
    return TEMP_NAMES.get(key, key)

# ---------------------------------------------------------------- geçmiş --- #


class HistoryStore:
    """Son N örneği tutar (saniyede bir örnekle 3600 örnek = 60 dk)."""

    def __init__(self, max_samples=3600):
        self.samples = deque(maxlen=max_samples)

    def add(self, values, ts=None):
        self.samples.append((time.time() if ts is None else ts, dict(values)))

    def clear(self):
        self.samples.clear()

    def keys(self):
        seen = []
        for _ts, values in self.samples:
            for key in values:
                if key not in seen:
                    seen.append(key)
        return seen

    def series(self, key, window_s, now=None):
        """[(yaş_sn (<=0), değer)] — son window_s saniyedeki geçerli noktalar."""
        now = time.time() if now is None else now
        out = []
        for ts, values in self.samples:
            value = values.get(key)
            age = ts - now
            if value is not None and age >= -window_s:
                out.append((age, float(value)))
        return out


def history_to_csv(store, window_s=None, now=None):
    """Geçmiş örneklerini CSV metni olarak döndürür (ilk sütun yerel zaman)."""
    now = time.time() if now is None else now
    keys = store.keys()
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["zaman", *keys])
    for ts, values in store.samples:
        if window_s is not None and ts - now < -window_s:
            continue
        writer.writerow([datetime.fromtimestamp(ts).isoformat(timespec="seconds"),
                         *["" if values.get(k) is None else values[k] for k in keys]])
    return out.getvalue()


def sample_from_stats(stats):
    """device_stats yanıtından grafik için sayısal örnek çıkarır."""
    s = stats or {}
    out = {}
    for name, temp in (s.get("temps") or {}).items():
        if not temp.get("display_only") and isinstance(temp.get("current"), (int, float)):
            out[f"temp:{name}"] = temp["current"]
    clk = s.get("clockspeed") or {}
    out["clock:gpu"] = clk.get("gpu_clockspeed")
    out["clock:vram"] = clk.get("vram_clockspeed")
    power = s.get("power") or {}
    out["power"] = power.get("average") if power.get("average") is not None else power.get("current")
    out["fan_rpm"] = (s.get("fan") or {}).get("speed_current")
    out["busy"] = s.get("busy_percent")
    vram = s.get("vram") or {}
    if vram.get("total"):
        out["vram_pct"] = vram.get("used", 0) * 100 / vram["total"]
    return out


def nice_range(lo, hi, ticks=4):
    """Eksen için 'güzel' aralık ve adım: (alt, üst, adım)."""
    if hi - lo < 1e-9:
        hi = lo + 1.0
    raw = (hi - lo) / ticks
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    return math.floor(lo / step) * step, math.ceil(hi / step) * step, step


def fmt_age(seconds):
    seconds = int(round(seconds))
    return tr("{0} sn").format(seconds) if seconds < 90 else tr("{0} dk").format(round(seconds / 60))


# ----------------------------------------------------------- güç durumları --- #
# (get_power_states anahtarı, yapılandırma anahtarı, başlık)
POWER_KINDS = (("core", "core_clock", tr("GPU saat durumları")),
               ("vram", "memory_clock", tr("VRAM saat durumları")))


def parse_states(data):
    """get_power_states -> {"core": [(indeks, MHz, etkin)], "vram": [...]}."""
    out = {}
    for key, _cfg, _title in POWER_KINDS:
        items = []
        for st in (data or {}).get(key) or []:
            sid = st.get("id")
            idx = sid.get("Index") if isinstance(sid, dict) else sid
            items.append((idx, st.get("value"), bool(st.get("enabled", True))))
        out[key] = items
    return out


def states_to_config(existing, states, enabled_by_kind):
    """Yapılandırmadaki power_states sözlüğünün yeni halini döndürür (boşsa None).

    Her tür için tüm durumlar açıksa anahtar silinir; hiçbiri açık değilse ValueError.
    """
    result = dict(existing or {})
    for key, cfg_key, title in POWER_KINDS:
        all_idx = [i for i, _mhz, _on in states.get(key, [])]
        if not all_idx:
            continue
        chosen = sorted(i for i in all_idx if i in enabled_by_kind.get(key, set()))
        if not chosen:
            raise ValueError(tr("{0}: en az bir durum açık kalmalı").format(title))
        if len(chosen) == len(all_idx):
            result.pop(cfg_key, None)
        else:
            result[cfg_key] = chosen
    return result or None


# --------------------------------------------------------- güç profili modu --- #
def parse_modes(data):
    """device_power_profile_modes -> (modlar, değer_adları, etkin_indeks).

    modlar: [(indeks, ad, [(saat_türü, [değerler])])]
    """
    data = data or {}
    modes = []
    for key, mode in (data.get("modes") or {}).items():
        comps = [(c.get("clock_type", "?"), list(c.get("values") or []))
                 for c in mode.get("components") or []]
        modes.append((int(key), mode.get("name", key), comps))
    modes.sort(key=lambda m: m[0])
    return modes, list(data.get("value_names") or []), data.get("active")


def heuristics_from_cells(cells):
    """cells[satır][sütun] metin -> [[int|None]] (bileşen başına bir iç liste)."""
    if not cells:
        return []
    out = []
    for col in range(len(cells[0])):
        column = []
        for row in range(len(cells)):
            text = str(cells[row][col]).strip()
            if text == "":
                column.append(None)
                continue
            try:
                column.append(int(text))
            except ValueError as exc:
                raise ValueError(tr("Geçersiz sayı: '{0}'").format(text)) from exc
        out.append(column)
    return out


# ------------------------------------------------------------------ profiller --- #
GAME_PERFORMANCE_MARKER = "Launched with CachyOS game-performance utility"
# CachyOS'un game-performance betiği `exec systemd-inhibit ... powerprofilesctl launch -r "<işaret>" -- <oyun>`
# ile çalışır; bu yüzden süreç "systemd-inhibit" olarak görünür ve ayırt edici olan argümanlardaki sabit metindir.
GAME_PERFORMANCE_RULE = {"type": "process",
                         "filter": {"name": "systemd-inhibit", "args": GAME_PERFORMANCE_MARKER}}

RULE_KINDS = [tr("Kural yok (elle seçilir)"), tr("Listedeki süreçlerden biri çalışırken"),
              tr("GameMode etkinken"), tr("CachyOS game-performance ile başlatılan oyun")]

# Birçok oyunla ortak olan süreç adları: tek başına seçilirse ilgisiz süreçleri de eşler.
GENERIC_PREFIXES = ("wine", "python", "java", "proton")
GENERIC_NAMES = {"bash", "sh", "reaper", "steam", "steamwebhelper", "systemd-inhibit"}


def is_generic_process(name):
    name = (name or "").lower()
    return name.startswith(GENERIC_PREFIXES) or name in GENERIC_NAMES


def parse_process_entries(text):
    """Form metnini [(ad, argümanlar|None)] listesine çevirir.

    Her satıra bir süreç: `ad` ya da `ad | argümanlar`. Metinde '|' yoksa virgül de ayırıcıdır
    (argümanlar virgül içerebildiği için '|' varken yalnızca satır sonu ayırır).
    """
    text = text or ""
    parts = re.split(r"[\n,]+", text) if "|" not in text else text.split("\n")
    entries = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        name, sep, args = part.partition("|")
        name = name.strip()
        if not name:
            raise ValueError(tr("Süreç adı boş olamaz: '{0}'").format(part))
        entry = (name, args.strip() or None if sep else None)
        if entry not in entries:
            entries.append(entry)
    return entries


def format_process_entries(entries):
    return "\n".join(name if not args else f"{name} | {args}" for name, args in entries)


def _simple_process(flt):
    """{'name', 'args'?} -> (ad, argümanlar|None); form metninde güvenle gösterilemiyorsa None."""
    if not isinstance(flt, dict) or not set(flt) <= {"name", "args"}:
        return None
    name, args = flt.get("name"), flt.get("args")
    if not isinstance(name, str) or not name or (args is not None and not isinstance(args, str)):
        return None
    if any(ch in (name + (args or "")) for ch in "|\n") or "," in name:
        return None
    return name, args or None


def _entries_from_rule(rule):
    kind, flt = rule.get("type"), rule.get("filter")
    if kind == "process":
        entry = _simple_process(flt)
        return [entry] if entry else None
    if kind == "or" and isinstance(flt, list) and flt:
        entries = []
        for item in flt:
            if not isinstance(item, dict) or item.get("type") != "process":
                return None
            entry = _simple_process(item.get("filter"))
            if not entry:
                return None
            entries.append(entry)
        return entries
    return None


def rule_to_form(rule):
    """Profil kuralını forma çevirir -> (tür_indeksi, metin, basit_mi).

    Form 'süreç', 'süreç listesi (or)', 'gamemode' ve 'game-performance' kurallarını düzenler;
    ve/veya gibi diğer karmaşık kurallar için basit_mi=False döner ve kural olduğu gibi korunur.
    """
    if not rule:
        return 0, "", True
    if rule == GAME_PERFORMANCE_RULE:
        return 3, "", True
    if isinstance(rule, dict):
        if rule.get("type") == "gamemode" and not rule.get("filter"):
            return 2, "", True
        entries = _entries_from_rule(rule)
        if entries:
            return 1, format_process_entries(entries), True
    return 0, "", False


def form_to_rule(kind, text):
    """Formdan kural üretir (kural yoksa None); geçersizse ValueError."""
    if kind == 1:
        entries = parse_process_entries(text)
        if not entries:
            raise ValueError(tr("En az bir süreç adı gir"))
        rules = []
        for name, args in entries:
            flt = {"name": name}
            if args:
                flt["args"] = args
            rules.append({"type": "process", "filter": flt})
        return rules[0] if len(rules) == 1 else {"type": "or", "filter": rules}
    if kind == 2:
        return {"type": "gamemode"}
    if kind == 3:
        return copy.deepcopy(GAME_PERFORMANCE_RULE)
    return None


def process_label(row, width=70):
    """Süreç seçim listesinde gösterilen satır."""
    args = row.get("args") or ""
    shown = args if len(args) <= width else args[:width] + "…"
    return f"{row['name']}   —   {shown}" if shown else row["name"]


def parse_profiles(data):
    """list_profiles yanıtını dayanıklı biçimde ayrıştırır -> (profiller, etkin, otomatik).

    Yanıtın tam biçimi kesin olarak doğrulanmadığı için hem sözlük hem liste kabul edilir.
    """
    data = data if isinstance(data, dict) else {"profiles": data}
    raw = data.get("profiles")
    profiles = []
    if isinstance(raw, dict):
        for name, value in raw.items():
            rule = value.get("rule") if isinstance(value, dict) and "rule" in value else value
            profiles.append((name, rule if rule else None))
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                profiles.append((item, None))
            elif isinstance(item, dict) and item.get("name") is not None:
                profiles.append((item["name"], item.get("rule") or None))
    current = data.get("current_profile")
    auto = bool(data.get("auto_switch", data.get("auto_switch_profiles", False)))
    return profiles, current, auto


def rule_summary(rule):
    if not rule:
        return tr("Kural yok")
    if not isinstance(rule, dict):
        return str(rule)
    if rule == GAME_PERFORMANCE_RULE:
        return "CachyOS game-performance"
    kind, flt = rule.get("type"), rule.get("filter")
    if kind == "gamemode" and not flt:
        return "GameMode"
    entries = _entries_from_rule(rule)
    if entries and kind == "or":
        return tr("Süreçlerden biri: ") + ", ".join(
            name + (f" {args}" if args else "") for name, args in entries)
    if entries:
        name, args = entries[0]
        return tr("Süreç: {0}").format(name) + (f" {args}" if args else "")
    if kind == "gamemode":
        return tr("GameMode (süreç filtreli)")
    return tr("{0} ({1} koşul)").format(kind, len(flt) if isinstance(flt, list) else '?')


# ------------------------------------------------------------ süreçler, vbios --- #
def process_rows(data):
    """process_list -> bellek kullanımına göre sıralı satırlar."""
    rows = []
    for pid, proc in ((data or {}).get("processes") or {}).items():
        rows.append({
            "pid": int(pid), "name": proc.get("name", "?"),
            "memory": proc.get("memory_used") or 0,
            "types": list(proc.get("types") or []),
            "util": proc.get("util") or {}, "args": proc.get("args", ""),
        })
    rows.sort(key=lambda r: r["memory"], reverse=True)
    return rows


def fmt_mem(n):
    if not isinstance(n, (int, float)):
        return "—"
    return f"{n / 2**30:.2f} GiB" if n >= 2**30 else f"{n / 2**20:.0f} MiB"


def vbios_to_bytes(data):
    """vbios_dump yanıtını bayta çevirir (tamsayı listesi ya da base64 metni)."""
    if isinstance(data, (list, tuple)):
        return bytes(data)
    if isinstance(data, str):
        try:
            return base64.b64decode(data, validate=True)
        except ValueError as exc:
            raise ValueError(tr("VBIOS verisi çözülemedi")) from exc
    raise ValueError(tr("VBIOS yanıtı beklenmeyen biçimde"))


def display_rows(data):
    """displays_info -> [(bağlayıcı, açıklama)]."""
    rows = []
    for connector, info in ((data or {}).get("displays") or {}).items():
        ct = info.get("connector_type")
        if isinstance(ct, dict) and ct:
            kind, detail = next(iter(ct.items()))
            lanes = detail.get("lanes") if isinstance(detail, dict) else None
            ct = f"{kind}" + (tr(", {0} şerit").format(lanes) if lanes else "")
        parts = [info.get("model"), info.get("manufacturer"), ct]
        size = info.get("size")
        if isinstance(size, (list, tuple)) and len(size) == 2:
            parts.append(f"{size[0]}×{size[1]} cm")
        rows.append((connector, "  •  ".join(str(p) for p in parts if p)))
    return rows
