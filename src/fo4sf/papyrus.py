"""Skyrim Papyrus sources -> Starfield Papyrus sources (2026-12-14, owner: quests and scripted events; docs/quests/README.md).

The two languages are the same one; what differs is the engine's script headers. Measured over the 9,339 scripts
Skyrim.esm's records name: 7,931 compile for Starfield unchanged. So this is no transpiler: the source is cut into
tokens, a few are replaced, everything else is copied as it stands.

* Every converted script lives in the namespace `Skyrim:` (Data\\Scripts\\Skyrim\\): 17 of Skyrim's names are
  Starfield's own scripts too (MQ106Script, DefaultCounter ...), and a loose MQ106Script.pex would replace
  Starfield's main quest script. Only names in a type position are qualified, so a property keeps its name (the plugin
  binds it by that name).
* Functions Starfield renamed: GetAV / SetAV ... (a name in a string) -> GetValue / SetValue ... (an ActorValue form,
  Skyrim:Compat.AV), GetActorBase -> GetLeveledActorBase, HasLOS -> HasDetectionLOS.
* RegisterForUpdate / OnUpdate (and the game-time pair) -> timers: OnUpdate becomes S2S_OnUpdate, called by OnTimer.
* PlayAnimation and PlayAnimationAndWait take the event by the name our graphs have for it (Skyrim:Compat.Anim).
* Functions with no twin (shouts, training menu ...) -> Skyrim:Compat, which logs the call (compat_source).
* Events whose parameters grew take Starfield's list (a wider type is cast back inside); a script's own events become
  functions (Starfield lets only the engine's scripts declare new ones).
* A function of the script's own with the name of one of Starfield's engine functions (SetOpen, Get, Repair ...: 20 of
  Skyrim's scripts; Skyrim's compiler let a script override a native function, Starfield's does not) is renamed
  S2S_<name>, with its calls in that script and in others on a variable of that type.
* Events Starfield sends only to who asked (a hit, an effect, an item moved) are asked for in S2S_Register, which the
  script's first event calls; an actor's event in a script that extends ObjectReference becomes a remote event.
"""
import os
import re
from typing import Dict, List, Optional, Set, Tuple

from . import animnames

NAMESPACE = "Skyrim"
TOKEN = re.compile(r""";/.*?/;|;[^\n]*|\{[^}]*\}|"(?:\\.|[^"\\])*"|[A-Za-z_]\w*(?::[A-Za-z_]\w*)*"""
                   r"""|0x[0-9A-Fa-f]+|\d+(?:\.\d+)?|\\[ \t]*\r?\n|\r?\n|[ \t]+|==|!=|<=|>=|\+=|-=|\*=|/=|%=|&&|\|\||.""",
                   re.S)
WORD = re.compile(r"[A-Za-z_]")
KEYWORDS = {"if", "elseif", "else", "endif", "while", "endwhile", "return", "function", "endfunction", "event",
            "endevent", "state", "endstate", "property", "endproperty", "auto", "autoreadonly", "global", "native",
            "new", "as", "extends", "import", "scriptname", "hidden", "conditional", "self", "parent", "none", "true",
            "false", "int", "float", "bool", "string", "var"}
# functions with the same job under another name; True: the first argument is an actor value's name
RENAMED = {"getactorbase": ("GetLeveledActorBase", False), "haslos": ("HasDetectionLOS", False),
           "getav": ("GetValue", True), "getactorvalue": ("GetValue", True),
           "getbaseav": ("GetBaseValue", True), "getbaseactorvalue": ("GetBaseValue", True),
           "getavpercentage": ("GetValuePercentage", True), "getactorvaluepercentage": ("GetValuePercentage", True),
           "setav": ("SetValue", True), "setactorvalue": ("SetValue", True),
           "forceav": ("SetValue", True), "forceactorvalue": ("SetValue", True),
           "modav": ("ModValue", True), "modactorvalue": ("ModValue", True),
           "damageav": ("DamageValue", True), "damageactorvalue": ("DamageValue", True),
           "restoreav": ("RestoreValue", True), "restoreactorvalue": ("RestoreValue", True),
           "incrementskill": ("IncrementSkill", True), "incrementskillby": ("IncrementSkill", True)}
UPDATES = {"registerforsingleupdate": "S2S_UpdateOnce", "registerforupdate": "S2S_UpdateEvery",
           "unregisterforupdate": "S2S_UpdateStop", "registerforsingleupdategametime": "S2S_GameUpdateOnce",
           "registerforupdategametime": "S2S_GameUpdateEvery", "unregisterforupdategametime": "S2S_GameUpdateStop"}
UPDATE_EVENTS = {"onupdate": "S2S_OnUpdate", "onupdategametime": "S2S_OnUpdateGameTime"}
# types Starfield replaced (Play, the only function the scripts call on a Sound, is there too) or knows without having
# a record of that kind: our ingredients are food, our soul gems plain things (questconv.ITEMS)
TYPES = {"sound": "WwiseEvent", "ingredient": "Potion", "soulgem": "MiscObject"}
TIMER_ID, GAME_TIMER_ID = 7001, 7002
# words that are Starfield's own now; Skyrim's scripts could name a variable so
NEW_WORDS = {"var", "struct", "group", "guard", "const"}
# an argument Starfield has no use for: {function: its place} (an EncounterZone: Starfield wants a Location there)
DROPPED = {"placeactoratme": 2}
# events Starfield sends only after a registration, and how often: {event: (call, {0} = whose event; asks again)}
REGISTERED = {"onhit": ("RegisterForHitEvent({0})", True),
              "onmagiceffectapply": ("RegisterForMagicEffectApplyEvent({0})", True),
              "onitemadded": ("AddInventoryEventFilter(None)", False),
              "onitemremoved": ("AddInventoryEventFilter(None)", False)}
# the event that comes first, by what the script extends
FIRST_EVENT = {"referencealias": "OnAliasInit", "locationalias": "OnAliasInit", "activemagiceffect": "OnEffectStart"}

UPDATE_BLOCK = f"""
; --- Skyrim's update events as Starfield timers (src/fo4sf/papyrus.py) ---
float S2S_Period = 0.0
float S2S_GamePeriod = 0.0
Function S2S_UpdateOnce(float afSeconds)
    S2S_Period = 0.0
    StartTimer(afSeconds, {TIMER_ID})
EndFunction
Function S2S_UpdateEvery(float afSeconds)
    S2S_Period = afSeconds
    StartTimer(afSeconds, {TIMER_ID})
EndFunction
Function S2S_UpdateStop()
    S2S_Period = 0.0
    CancelTimer({TIMER_ID})
EndFunction
Function S2S_GameUpdateOnce(float afHours)
    S2S_GamePeriod = 0.0
    StartTimerGameTime(afHours, {GAME_TIMER_ID})
EndFunction
Function S2S_GameUpdateEvery(float afHours)
    S2S_GamePeriod = afHours
    StartTimerGameTime(afHours, {GAME_TIMER_ID})
EndFunction
Function S2S_GameUpdateStop()
    S2S_GamePeriod = 0.0
    CancelTimerGameTime({GAME_TIMER_ID})
EndFunction
Event OnTimer(int aiTimerID)
    If aiTimerID == {TIMER_ID}
        If S2S_Period > 0.0
            StartTimer(S2S_Period, {TIMER_ID})
        EndIf
        S2S_OnUpdate()
    EndIf
EndEvent
Event OnTimerGameTime(int aiTimerID)
    If aiTimerID == {GAME_TIMER_ID}
        If S2S_GamePeriod > 0.0
            StartTimerGameTime(S2S_GamePeriod, {GAME_TIMER_ID})
        EndIf
        S2S_OnUpdateGameTime()
    EndIf
EndEvent
"""
STATE_BLOCK = """
; --- a state changed or read from another script: Starfield keeps GotoState / GetState to the script itself ---
Function S2S_GotoState(string asState)
    GotoState(asState)
EndFunction
string Function S2S_GetState()
    Return GetState()
EndFunction
"""


def tokens(text: str) -> List[str]:
    return TOKEN.findall(text)


def code_only(toks: List[str]) -> List[int]:
    """Indices of the tokens that are code: no comments, doc strings, blanks or line continuations."""
    return [i for i, t in enumerate(toks) if not t.isspace() and t[0] not in ";{\\"]


class Header:
    """What other scripts need to know of a script: its name, parent, functions and events."""
    SCRIPT = re.compile(r"^[ \t]*scriptname[ \t]+([\w:]+)(?:[ \t]+extends[ \t]+([\w:]+))?([^\n]*)", re.I | re.M)
    FUNC = re.compile(r"^[ \t]*(?:([\w:]+(?:[ \t]*\[\])?)[ \t]+)?(function|event)[ \t]+([\w.]+)[ \t]*\(([^)]*)\)([^\n]*)",
                      re.I | re.M)

    def __init__(self, text: str):
        text = re.sub(r"\\[ \t]*\r?\n", " ", text)
        text = "".join(t for t in tokens(text) if not (t[0] in ";{"))
        m = self.SCRIPT.search(text)
        self.name = m.group(1) if m else ""
        self.parent = (m.group(2) or "").lower() if m else ""
        self.flags = (m.group(3) or "").lower() if m else ""
        self.properties = {m.lower() for m in re.findall(r"^[ \t]*[\w:]+(?:\[\])?[ \t]+property[ \t]+(\w+)", text,
                                                         re.I | re.M)}
        self.functions: Dict[str, Tuple[str, str, List[Tuple[str, str, str]], str]] = {}
        self.events: Dict[str, List[Tuple[str, str, str]]] = {}
        for ret, kind, name, args, tail in self.FUNC.findall(text):
            ps = params(args)
            if kind.lower() == "event":
                self.events.setdefault(name.lower(), ps)
            else:
                self.functions.setdefault(name.lower(), (name, (ret or "").replace(" ", ""), ps, tail.lower()))


def params(args: str) -> List[Tuple[str, str, str]]:
    """[(type, name, default or '')] of a parameter list."""
    out, depth, cur = [], 0, ""
    for ch in args + ",":
        if ch == "," and depth == 0:
            if cur.strip():
                decl, _, dflt = cur.partition("=")
                bits = re.sub(r"\s*\[\s*\]", "[]", decl.strip()).split()
                if len(bits) >= 2:
                    out.append((bits[0], bits[1], dflt.strip()))
            cur = ""
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        cur += ch
    return out


class Library:
    """The two games' script sources. `skyrim`: a folder of .psc; `starfield`: Data\\Scripts\\Source (top level only;
    Starfield's own namespaces cannot clash with ours)."""

    def __init__(self, skyrim: str, starfield: str):
        self.sky = {f[:-4].lower(): os.path.join(skyrim, f) for f in os.listdir(skyrim) if f.lower().endswith(".psc")}
        self.sf = {f[:-4].lower(): os.path.join(starfield, f) for f in os.listdir(starfield)
                   if f.lower().endswith(".psc")}
        self._h: Dict[Tuple[str, str], Optional[Header]] = {}
        self._engine: Dict[str, bool] = {}

    @staticmethod
    def read(path: str) -> str:
        with open(path, encoding="latin-1", newline="") as fh:
            return fh.read().replace("\r\n", "\n").replace("\r", "\n")

    def header(self, game: str, name: str) -> Optional[Header]:
        k = (game, name.lower())
        if k not in self._h:
            path = (self.sky if game == "sky" else self.sf).get(name.lower())
            self._h[k] = Header(self.read(path)) if path else None
        return self._h[k]

    def is_engine(self, name: str) -> bool:
        """A type the engine itself defines (Quest, Actor ...): Starfield's source says `Native` in its first line."""
        n = name.lower()
        if n not in self._engine:
            h = self.header("sf", n)
            self._engine[n] = bool(h and re.search(r"\bnative\b", h.flags)) or n == "scriptobject"
        return self._engine[n]

    def is_ours(self, name: str) -> bool:
        """A Skyrim script to convert (not an engine type, not a replaced one)."""
        n = name.lower()
        return n in self.sky and n not in TYPES and not self.is_engine(n)

    def chain(self, game: str, name: str) -> List[str]:
        out, n = [], name.lower()
        while n and n not in out:
            h = self.header(game, n)
            if h is None:
                break
            out.append(n)
            n = h.parent
        return out

    def engine_root(self, name: str) -> str:
        """The engine type a Skyrim script extends in the end (quest, actor, topicinfo ...)."""
        for n in self.chain("sky", name):
            if self.is_engine(n):
                return n
        return ""

    def sf_event(self, root: str, event: str) -> Optional[List[Tuple[str, str, str]]]:
        for n in self.chain("sf", root):
            ev = self.header("sf", n).events.get(event.lower())
            if ev is not None:
                return ev
        h = self.header("sf", "scriptobject")
        return h.events.get(event.lower()) if h else None

    def fits(self, mine: List[Tuple[str, str, str]], theirs: List[Tuple[str, str, str]]) -> bool:
        """A call written for Skyrim's parameters works with Starfield's."""
        if sum(1 for p in theirs if not p[2]) > len(mine):
            return False
        for (a, _n, _d), (b, _m, _e) in zip(mine, theirs):
            a, b = a.lower(), b.lower()
            if not (a == b or b in self.chain("sf", a) or {a, b} <= {"int", "float", "bool", "string"}
                    or TYPES.get(a, "").lower() == b):
                return False
        return True

    def own_only(self) -> Set[str]:
        """Engine functions Starfield lets a script call on itself only."""
        h = self.header("sf", "scriptobject")
        return {f for f, v in h.functions.items() if "selfonly" in v[3]} if h else set()

    def missing(self) -> Dict[str, Tuple[str, str, List, str]]:
        """{function: (engine type, return type, parameters, flags)} of Skyrim's engine functions Starfield lacks."""
        out = {}
        for n in sorted(self.sky):
            if not self.is_engine(n) and n not in TYPES:
                continue
            have: Dict[str, List[Tuple[str, str, str]]] = {}
            for a in self.chain("sf", TYPES.get(n, n)) + ["scriptobject"]:
                for f, v in (self.header("sf", a).functions if self.header("sf", a) else {}).items():
                    have.setdefault(f, v[2])
            for k, (name, ret, ps, tail) in self.header("sky", n).functions.items():
                if (k not in have or not (k in DROPPED or self.fits(ps, have[k]))) and k not in RENAMED and k not in UPDATES and "native" in tail:
                    # one function on several types (RegisterForSleep: Form, Alias, ActiveMagicEffect): any script
                    out[k] = (n if k not in out else "ScriptObject", ret, ps, tail)
        return out

    def clashes(self, name: str) -> Set[str]:
        """Functions (lower case) the script or a converted parent defines whose names Starfield's engine type below
        them already has."""
        k = ("clash", name.lower())
        if k not in self._h:
            root = self.engine_root(name)
            engine: Set[str] = set()
            for a in (self.chain("sf", root) if root else []) + ["scriptobject"]:
                engine |= set(self.header("sf", a).functions) if self.header("sf", a) else set()
            own: Set[str] = set()
            for n in self.chain("sky", name):
                if not self.is_ours(n):
                    break
                own |= {f for f, v in self.header("sky", n).functions.items() if "native" not in v[3]}
            self._h[k] = own & engine - {"get", "set"}             # a full property's accessors
        return self._h[k]

    def taken(self, name: str) -> Set[str]:
        """Properties (lower case) with the name of one of Starfield's own scripts that the script reaches into
        (MS01Script.MarkarthMarket): Starfield's compiler takes that for the script. Renamed S2S_..., in the plugin
        too (questconv.Converter.renamed). A property only filled and passed on keeps its name: that compiles."""
        k = ("taken", name.lower())
        if k not in self._h:
            h = self.header("sky", name)
            mine = {p for p in h.properties if p in self.sf and p not in self.sky} if h else set()
            if mine:
                toks = tokens(self.read(self.sky[name.lower()]))
                low = [toks[i].lower() for i in code_only(toks)]
                mine = {p for p in mine if any(a == p and b == "." and z != "." for z, a, b in zip(low, low[1:], low[2:]))}
            self._h[k] = mine
        return self._h[k]

    def references(self, name: str) -> Set[str]:
        """The other converted scripts a script names (its parent, types, static calls)."""
        toks = tokens(self.read(self.sky[name.lower()]))
        return {t.lower() for t in toks if WORD.match(t) and self.is_ours(t) and t.lower() != name.lower()}


def _skip(toks, code, k, step):
    """Index into `code` of the bracket matching the one at k, walking by step (+1 / -1)."""
    depth = 0
    while 0 <= k < len(code):
        t = toks[code[k]]
        if t in "([" if step > 0 else t in ")]":
            depth += 1
        elif t in ")]" if step > 0 else t in "([":
            depth -= 1
            if depth == 0:
                return k
        k += step
    return -1


def _receiver(toks, code, k) -> int:
    """First index (into `code`) of the expression before the '.' at code index k."""
    j = k - 1
    while j >= 0:
        t = toks[code[j]]
        if t in (")", "]"):
            j = _skip(toks, code, j, -1)
            if j < 0:
                return -1
            if j > 0 and WORD.match(toks[code[j - 1]]) and toks[code[j - 1]].lower() not in KEYWORDS - {
                    "self", "parent"} and not any(x == "\n" or "\n" in x and x[0] not in ";{\\"
                                                  for x in toks[code[j - 1] + 1:code[j]]):
                j -= 1                                    # the function's name, not the last word of the line before
        if j > 0 and toks[code[j - 1]] == ".":
            j -= 2
            continue
        return j
    return -1


def loosen(text: str, lib: Library, name: str = "", notes: Optional[List[str]] = None) -> str:
    """A variable or property that keeps a quest's stage script (type QF_..., any script the Creation Kit makes for
    fragments) gets the engine type below it (Quest) and is cast where it is used. While Starfield loads a save it lets go
    of such a type before the scripts that still name it, then reads it and crashes: Starfield.exe+BE17BF, 2026-12-22,
    dunAnsilvundKeyAliasScript.myQuestScript, the only one in the 1,900 scripts of the 396 quests."""
    toks = tokens(text)
    code = code_only(toks)
    low = [toks[i].lower() for i in code]
    first = [k == 0 or any("\n" in toks[i] and toks[i][0] != "\\" for i in range(code[k - 1] + 1, code[k]))
             for k in range(len(code))]
    kept: Dict[str, str] = {}
    spans, inside = [], None                             # the functions and events: (first, last) of `code`
    for k, t in enumerate(low):
        if t in ("function", "event") and (first[k] or (t == "function" and k and first[k - 1]) or (
                t == "function" and low[k - 1] == "]")):
            inside = k
            line = next((j for j in range(k + 1, len(code)) if first[j]), len(code))
            if "native" in low[k:line]:
                inside = None
        elif t in ("endfunction", "endevent") and inside is not None:
            spans.append((inside, k))
            inside = None
        elif inside is None and first[k] and _is_fragment(t) and lib.is_ours(t) and k + 1 < len(low):
            v = k + 2 if low[k + 1] == "property" else k + 1
            if v < len(low) and WORD.match(low[v]) and lib.engine_root(t):
                kept[low[v]] = toks[code[k]]
                toks[code[k]] = lib.engine_root(t).capitalize()
                if notes is not None:
                    notes.append(f"{name}: {toks[code[v]]} keeps a {toks[code[k]]}, cast to {kept[low[v]]} where it is used")
    if not kept:
        return text
    for a, b in spans:
        own = {low[j] for j in range(a + 1, b) if WORD.match(low[j - 1]) and not first[j]
               and low[j - 1] not in KEYWORDS - {"int", "float", "bool", "string"}}
        for j in range(a + 1, b):
            if low[j] in kept and low[j] not in own and not (low[j - 1] == "." and low[j - 2] != "self") and not (
                    low[j + 1] == "=" and (first[j] or low[j - 1] == ".")):
                if low[j - 1] == ".":
                    toks[code[j - 2]] = toks[code[j - 1]] = ""
                toks[code[j]] = f"({toks[code[j]]} as {kept[low[j]]})"
    return "".join(toks)


def convert(name: str, lib: Library, missing: Dict, notes: Optional[List[str]] = None) -> str:
    """The Starfield source of the Skyrim script `name`."""
    notes = notes if notes is not None else []
    h = lib.header("sky", name)
    root = lib.engine_root(name)
    toks = tokens(loosen(lib.read(lib.sky[name.lower()]), lib, name, notes))
    code = code_only(toks)
    low = [toks[i].lower() for i in code]
    at = lambda k: low[k] if 0 <= k < len(low) else ""                                           # noqa: E731
    is_word = lambda k: 0 <= k < len(low) and bool(WORD.match(toks[code[k]]))                    # noqa: E731
    line_start = [k == 0 or any("\n" in toks[i] and toks[i][0] != "\\" for i in range(code[k - 1] + 1, code[k]))
                  for k in range(len(code))]
    ours_parent = h.parent if h.parent and lib.is_ours(h.parent) else None
    before: Dict[int, str] = {}
    extra, taken = "", lib.taken(name)

    for k in range(len(code)):
        if low[k] in NEW_WORDS and at(k - 1) != "." and low[k] not in h.properties:
            toks[code[k]] = "S2S_" + toks[code[k]]
        elif low[k] in taken and (at(k - 1) != "." or at(k - 2) == "self"):
            toks[code[k]] = "S2S_" + toks[code[k]]
            low[k] = toks[code[k]].lower()
        # an engine event written as a function: Skyrim calls it all the same, Starfield wants the event
        elif low[k] == "function" and line_start[k] and is_word(k + 1) and (
                at(k + 1) in UPDATE_EVENTS or lib.sf_event(root, at(k + 1)) is not None):
            end = next((j for j in range(k, len(code)) if at(j) == "endfunction"), None)
            if end is not None:
                toks[code[k]], toks[code[end]], low[k], low[end] = "Event", "EndEvent", "event", "endevent"
                notes.append(f"{name}: function {toks[code[k + 1]]} is an engine event: an event now")

    # events: the engine's list, the script's own, the update pair
    register: List[str] = []
    bodies: Dict[str, int] = {}                          # {event in the empty state: token its body starts after}
    lonely: Dict[str, Tuple[str, str]] = {}              # own events, for an empty-state twin
    in_state = False
    for k in range(len(code)):
        if line_start[k] and at(k) == "endstate":
            in_state = False
        elif at(k) == "state" and is_word(k + 1) and (line_start[k] or at(k - 1) == "auto"):
            in_state = True
        if at(k) != "event" or not line_start[k] or not is_word(k + 1):
            continue
        ev, par = at(k + 1), k + 2
        end = _skip(toks, code, par, +1)
        if at(par) != "(" or end < 0:
            continue
        mine = params("".join(toks[code[par] + 1:code[end]]).replace("\\\n", " "))
        close = next((j for j in range(end, len(code)) if at(j) == "endevent"), None)
        theirs = None if ev in UPDATE_EVENTS else lib.sf_event(root, ev)
        remote = False
        if theirs is None and ev not in UPDATE_EVENTS and root == "objectreference":
            theirs = lib.sf_event("actor", ev)
            remote = theirs is not None
        if theirs is None:
            toks[code[k]] = "Function"
            if close is not None:
                toks[code[close]] = "EndFunction"
            if ev in UPDATE_EVENTS:
                toks[code[k + 1]] = UPDATE_EVENTS[ev]
            else:
                notes.append(f"{name}: event {toks[code[k + 1]]} is not the engine's in Starfield: a function now")
                if not any(ev in x.events for x in _our_parents(lib, ours_parent)):
                    sig = ", ".join(" ".join(x[:2]) + (f" = {x[2]}" if x[2] else "") for x in mine)
                    lonely.setdefault(ev, (toks[code[k + 1]], sig))
                if not in_state:
                    lonely[ev] = ("", "")
            continue
        if not in_state:
            bodies[ev] = code[end]
        if [p[0].lower() for p in mine] != [p[0].lower() for p in theirs] or remote:
            fit = match_params(mine, theirs, lib)
            if fit is None:
                notes.append(f"{name}: event {toks[code[k + 1]]} has other parameters in Starfield")
                continue
            for j in range(code[par] + 1, code[end]):
                toks[j] = ""
            toks[code[par]] = "(" + ", ".join((["Actor akSender"] if remote else []) + fit[0])
            before[code[end] + 1] = "".join("\n    " + x for x in fit[1]) + before.get(code[end] + 1, "")
        if remote:
            toks[code[k + 1]] = f"Actor.{toks[code[k + 1]]}"
            call = f'RegisterForRemoteEvent((Self as ObjectReference) as Actor, "{toks[code[k + 1]][6:]}")'
            if call not in register:
                register.append(call)
        elif ev in REGISTERED:
            who = "GetTargetActor()" if root == "activemagiceffect" else "Self"
            call, again = REGISTERED[ev][0].format(who), REGISTERED[ev][1]
            if call not in register:
                register.append(call)
            if again:
                before[code[end] + 1] = f"\n    {call}" + before.get(code[end] + 1, "")
    for fn, sig in lonely.values():
        if fn:
            extra += f"Function {fn}({sig})\nEndFunction\n"
    if register and root:
        first = FIRST_EVENT.get(root, "OnInit")
        if first.lower() in bodies:
            j = bodies[first.lower()] + 1
            before[j] = "\n    S2S_Register()" + before.get(j, "")
        else:
            sig = lib.sf_event(root, first) or []
            extra += (f"Event {first}({', '.join(' '.join(x[:2]) for x in sig)})\n"
                      + (f"    Parent.{first}({', '.join(x[1] for x in sig)})\n" if ours_parent else "")
                      + "    S2S_Register()\nEndEvent\n")
        body = "".join(f"    {x}\n" for x in register)
        if any("remote" in x.lower() for x in register):
            body = "    If ((Self as ObjectReference) as Actor)\n" + "".join(
                f"        {x}\n" for x in register if "Remote" in x) + "    EndIf\n" + "".join(
                f"    {x}\n" for x in register if "Remote" not in x)
        parent_too = any(e in REGISTERED for x in _our_parents(lib, ours_parent) for e in x.events)
        extra += "Function S2S_Register()\n" + ("    Parent.S2S_Register()\n" if parent_too else "") + body + "EndFunction\n"

    # a variable with the name of a parent's property (Skyrim's compiler allowed it)
    inherited = set().union(*[x.properties for x in _our_parents(lib, ours_parent)]) if ours_parent else set()
    for k in range(1, len(code)):
        if low[k] in inherited and is_word(k - 1) and not line_start[k] and low[k - 1] not in (
                KEYWORDS - {"int", "float", "bool", "string"}) and at(k + 1) not in ("(", "property"):
            for j in range(len(code)):
                if low[j] == low[k] and at(j - 1) != "." and not toks[code[j]].startswith("S2S_"):
                    toks[code[j]] = "S2S_" + toks[code[j]]

    own_only = lib.own_only()
    uses_update = any(x in UPDATES for x in low) or any(e in UPDATE_EVENTS for e in h.events)
    for k in range(len(code)):
        i, t = code[k], low[k]
        if not is_word(k) or toks[i] == "":
            continue
        prev, nxt = at(k - 1), at(k + 1)
        # names of scripts in a type position
        # (a name that stands after its type, "MQ101 Property MQ101 Auto", is the name the plugin fills in: kept)
        named = not line_start[k] and (prev == "property" or prev == "]" or (
            is_word(k - 1) and prev not in KEYWORDS - {"int", "float", "bool", "string"}))
        if (lib.is_ours(t) or t in TYPES) and prev != "." and not named:
            typed = (is_word(k + 1) and nxt not in ("as",) and not line_start[k + 1]) or prev in ("as", "new", "extends",
                                                                                                  "scriptname", "import")
            typed = typed or (nxt == "[" and at(k + 2) == "]")
            static = nxt == "." and t not in {x[1].lower() for f in h.functions.values() for x in f[2]} \
                and not _declared(low, t, line_start)
            if typed or static:
                toks[i] = TYPES.get(t) or f"{NAMESPACE}:{toks[i]}"
                continue
        dotted = prev == "."
        other = dotted and at(k - 2) not in ("self", "parent")
        if t in UPDATE_EVENTS and nxt == "(":
            toks[i] = UPDATE_EVENTS[t]
            if other and not _ancestor_updates(lib, _type_of(lib, low, k - 2, line_start)):
                _by_name(toks, code, k, toks[i], "CallNone")
            continue
        if nxt == "(" and t in (lib.clashes(_type_of(lib, low, k - 2, line_start)) if dotted and at(k - 2) not in (
                "self", "parent") else lib.clashes(name)):
            toks[i] = "S2S_" + toks[i]
            if at(k - 1) == "function":
                notes.append(f"{name}: its function {toks[i][4:]} is one of Starfield's engine functions: {toks[i]} now")
            continue
        if nxt != "(" or (line_start[k] is False and at(k - 1) in ("function", "event")):
            continue
        if t in DROPPED:
            _drop_argument(toks, code, k + 1, DROPPED[t])
        if other and t in own_only and t not in UPDATES and t not in missing and t not in ("gotostate", "getstate"):
            _by_name(toks, code, k, toks[i], "Call%d" % len(_arguments(toks, code, k + 1)))
            notes.append(f"{name}: {toks[code[k + 1]]}...: asked by name, Starfield keeps it to the script itself: "
                         "unproven in game")
        elif t in ("playanimation", "playanimationandwait"):
            _wrap_first_argument(toks, code, k + 1, "Anim")
        elif t == "setrace":
            _to_compat(toks, code, k, "SetRace")
        elif t in ("setessential", "setprotected") and dotted:
            # only a base record has these in Skyrim; x.GetActorBase().SetEssential(...) names the person: said to them
            if low[max(k - 3, 0):k - 1] == ["(", ")"] and at(k - 4) in ("getactorbase", "getleveledactorbase"):
                for j in range(k - 4, k):
                    toks[code[j]] = ""
                if at(k + 2) == ")":
                    toks[code[k + 1]] = "(True"
            else:
                _to_compat(toks, code, k, "SetEssential" if t == "setessential" else "SetProtected")
        elif t in RENAMED:
            toks[i], av = RENAMED[t]
            if av:
                _wrap_first_argument(toks, code, k + 1)
        elif t in UPDATES or (t in ("gotostate", "getstate") and dotted and at(k - 2) not in ("self", "parent")):
            fn = UPDATES.get(t) or ("S2S_GotoState" if t == "gotostate" else "S2S_GetState")
            toks[i] = fn
            known = _typed_ours(lib, low, at(k - 2), line_start) if t not in UPDATES else (
                dotted and _ancestor_updates(lib, _type_of(lib, low, k - 2, line_start)))
            if dotted and at(k - 2) not in ("self", "parent") and not known:
                # the variable is an engine type (Quest, ObjectReference ...), or a script that has no updates itself
                # (Skyrim's registration is for the whole form, whichever of its scripts listens): ask by name
                s = _receiver(toks, code, k - 1)
                if s >= 0:
                    recv = "".join(toks[code[s]:code[k - 1]]).strip()
                    for j in range(code[s], i):
                        toks[j] = ""
                    kind = {"gotostate": "CallText", "getstate": "CallState"}.get(t) or (
                        "CallNone" if at(k + 2) == ")" else "CallTime")
                    toks[i] = f"{NAMESPACE}:Compat.{kind}"
                    toks[code[k + 1]] = f'({recv}, "{fn}"' + ("" if at(k + 2) == ")" else ", ")
                    notes.append(f"{name}: {fn} called by name on {recv}: unproven in game")
        elif t == "deletewhenable":
            toks[i] = "Delete"
        elif t in missing and not _defined_by(lib, name, t):
            fn = f"{NAMESPACE}:Compat.{missing[t][0]}_{toks[i]}"
            is_static = "global" in missing[t][3]
            empty = at(k + 2) == ")"
            if dotted:
                s = _receiver(toks, code, k - 1)
                if s < 0:
                    notes.append(f"{name}: {toks[i]}: cannot read the object it is called on")
                    continue
                recv = "".join(toks[code[s]:code[k - 1]]).strip()
                for j in range(code[s], i):
                    toks[j] = ""
                toks[i] = fn
                if not is_static:
                    toks[code[k + 1]] = "(" + recv + ("" if empty else ", ")
            else:
                toks[i] = fn
                if not is_static:
                    toks[code[k + 1]] = "(Self" + ("" if empty else ", ")
            notes.append(f"{name}: {t} has no twin in Starfield: logged by {NAMESPACE}:Compat")

    if uses_update and not _ancestor_updates(lib, ours_parent):
        extra += UPDATE_BLOCK
        for ev, fn in UPDATE_EVENTS.items():
            if not _in_empty_state(low, "event", ev):
                extra += f"Function {fn}()\nEndFunction\n"
    if not ours_parent and root and "global" not in "".join(f[3] for f in h.functions.values()):
        if not _is_fragment(name):
            extra += STATE_BLOCK
    for j, s in before.items():
        toks[j] = s + toks[j]
    return "".join(toks).rstrip() + "\n" + extra


def _declared(low: List[str], name: str, line_start: List[bool]) -> bool:
    """`name` is also a variable, property or parameter of the script (so `name.f()` is no static call)."""
    for k in range(1, len(low)):
        if low[k] == name and not line_start[k] and (low[k - 1] == "property" or
                               (WORD.match(low[k - 1]) and low[k - 1] not in KEYWORDS - {"int", "float", "bool", "string"})
                               or (low[k - 1] == "]" and low[k - 2] == "[")):
            return True
    return False


def _our_parents(lib: Library, parent: Optional[str]) -> List[Header]:
    return [lib.header("sky", n) for n in lib.chain("sky", parent) if lib.is_ours(n)] if parent else []


def match_params(mine, theirs, lib: Library):
    """(Starfield's parameter list under the script's own names, the casts its body starts with), or None.
    Keeps the order; a name counts most, then the type, then a type the engine widened (Actor -> ObjectReference)."""
    def score(m, t):
        same = m[1].lower() == t[1].lower()
        if m[0].lower() == t[0].lower():
            return 3 if same else 2
        if t[0].lower() in lib.chain("sf", m[0]) or t[0].lower() in lib.chain("sky", m[0]):
            return 2 if same else 1
        return 0
    best = {(len(mine), j): (0, None) for j in range(len(theirs) + 1)}
    for i in range(len(mine) - 1, -1, -1):
        best[i, len(theirs)] = (-1, None)
        for j in range(len(theirs) - 1, -1, -1):
            skip = best[i, j + 1][0]
            s, rest = score(mine[i], theirs[j]), best[i + 1, j + 1][0]
            take = s + rest if s and rest >= 0 else -1
            best[i, j] = (take, True) if take >= skip and take >= 0 else (skip, False)
    if best[0, 0][0] < 0:
        return None
    out, casts, i = [], [], 0
    taken = {m[1].lower() for m in mine}
    for j, (t, n, _d) in enumerate(theirs):
        if i < len(mine) and best[i, j][1]:
            m, i = mine[i], i + 1
            if m[0].lower() == t.lower():
                out.append(f"{t} {m[1]}")
            else:
                out.append(f"{t} S2S_{m[1]}")
                casts.append(f"{m[0]} {m[1]} = S2S_{m[1]} as {m[0]}")
        else:
            out.append(f"{t} {'S2S_' + n if n.lower() in taken else n}")
    return out, casts


def _typed_ours(lib: Library, low: List[str], var: str, line_start: List[bool]) -> bool:
    """`var` is declared in the script (or a parent) with a converted script's type, or is a cast to one."""
    for k in range(1, len(low)):
        if low[k] == var and not line_start[k]:
            j = k - 2 if low[k - 1] == "property" else k - 1
            if low[j] == "]":
                j -= 2
            if j >= 0 and lib.is_ours(low[j]):
                return True
    if var == ")":                                       # (x as SomeScript).GotoState(): the last word before it
        return any(low[k] == ")" and low[k - 2] == "as" and lib.is_ours(low[k - 1]) for k in range(2, len(low)))
    return False


def _type_of(lib: Library, low: List[str], k: int, line_start: List[bool]) -> str:
    """The converted script type of the expression ending at low[k] (a variable declared with it, or a cast), or ''."""
    if low[k] == ")" and k >= 2 and low[k - 2] == "as" and lib.is_ours(low[k - 1]):
        return low[k - 1]
    if low[k] in (")", "]"):                              # what a call or an array gives: not known here
        return ""
    var = low[k]
    for j in range(1, len(low)):
        if low[j] == var and not line_start[j]:
            t = j - 2 if low[j - 1] == "property" else j - 1
            if t >= 0 and lib.is_ours(low[t]):
                return low[t]
    return ""


def _defined_by(lib: Library, name: str, fn: str) -> bool:
    """The script or one of its converted parents defines a function of that name itself."""
    return any(fn in lib.header("sky", n).functions for n in lib.chain("sky", name) if not lib.is_engine(n))


def _ancestor_updates(lib: Library, parent: Optional[str]) -> bool:
    for n in lib.chain("sky", parent) if parent else []:
        if not lib.is_ours(n):
            break
        h = lib.header("sky", n)
        if any(e in UPDATE_EVENTS for e in h.events) or any(
                t.lower() in UPDATES for t in tokens(lib.read(lib.sky[n])) if WORD.match(t)):
            return True
    return False


def _in_empty_state(low: List[str], kind: str, name: str) -> bool:
    state = False
    for k, t in enumerate(low):
        if t == "state" and (k == 0 or low[k - 1] != "."):
            state = True
        elif t == "endstate":
            state = False
        elif not state and t == kind and k + 1 < len(low) and low[k + 1] == name:
            return True
    return False


def _is_fragment(name: str) -> bool:
    return bool(re.match(r"(tif|qf|sf|pf|prkf)_", name, re.I))


def _arguments(toks, code, k) -> List[Tuple[int, int]]:
    """[(first, last + 1) indexes into `code`] of the arguments in the brackets at k."""
    end, out, at, depth = _skip(toks, code, k, +1), [], k + 1, 0
    for j in range(k + 1, end + 1):
        t = toks[code[j]]
        if (t == "," and depth == 0) or j == end:
            if j > at:
                out.append((at, j))
            at = j + 1
        depth += (t in ("(", "[")) - (t in (")", "]"))
    return out


def _drop_argument(toks, code, k, place):
    args = _arguments(toks, code, k)
    if len(args) > place:
        a, b = args[place]
        for j in range(code[a], code[b - 1] + 1):
            toks[j] = ""
        toks[code[a]] = "None"


def _by_name(toks, code, k, fn, kind):
    """`x.F(a)`, F at k -> `Skyrim:Compat.<kind>(x, "fn", a)`."""
    empty = not _arguments(toks, code, k + 1)
    s = _receiver(toks, code, k - 1)
    if s < 0:
        return
    recv = "".join(toks[code[s]:code[k - 1]]).strip()
    for j in range(code[s], code[k]):
        toks[j] = ""
    toks[code[k]] = f"{NAMESPACE}:Compat.{kind}"
    toks[code[k + 1]] = f'({recv}, "{fn}"' + ("" if empty else ", ")


def _to_compat(toks, code, k, fn):
    """`x.F(a)` or `F(a)`, F at k -> `Skyrim:Compat.fn(x, a)`, `Skyrim:Compat.fn(Self, a)`."""
    empty, recv = not _arguments(toks, code, k + 1), "Self"
    if toks[code[k - 1]] == ".":
        s = _receiver(toks, code, k - 1)
        if s < 0:
            return
        recv = "".join(toks[code[s]:code[k - 1]]).strip()
        for j in range(code[s], code[k]):
            toks[j] = ""
    toks[code[k]] = f"{NAMESPACE}:Compat.{fn}"
    toks[code[k + 1]] = f"({recv}" + ("" if empty else ", ")


def _wrap_first_argument(toks, code, k, fn="AV"):
    """( "Health", 5 ) -> ( Skyrim:Compat.AV("Health"), 5 ); k: code index of the '('."""
    end = _skip(toks, code, k, +1)
    if end < 0:
        return
    depth, last = 0, end
    for j in range(k + 1, end):
        t = toks[code[j]]
        depth += 1 if t in "([" and t else -1 if t in ")]" and t else 0
        if t == "," and depth == 0:
            last = j
            break
    toks[code[k]] = f"({NAMESPACE}:Compat.{fn}("
    toks[code[last]] = ")" + toks[code[last]]


def closure(names, lib: Library) -> List[str]:
    """names and every converted script they need to compile, lower case, sorted."""
    todo, seen = [n.lower() for n in names if lib.is_ours(n)], set()
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += lib.references(n)
    return sorted(seen)


# Skyrim's actor value names -> Starfield's. Values: an expression giving the ActorValue. Form IDs verified in
# Starfield.esm 2026-12-14 (Oxygen 2D5, CarryWeight 2DC). Stamina -> Oxygen: both are what sprinting uses up.
AV_FORMS = {"health": "Game.GetHealthAV()", "aggression": "Game.GetAggressionAV()",
            "confidence": "Game.GetConfidenceAV()", "stamina": "Game.GetForm(0x2D5) as ActorValue",
            "carryweight": "Game.GetForm(0x2DC) as ActorValue"}


def compat_source(missing: Dict, lib: Library) -> str:
    """Skyrim:Compat: actor values by name, and one logging function per engine function Starfield lacks."""
    out = [f"ScriptName {NAMESPACE}:Compat Hidden", "{Written by src/fo4sf/papyrus.py. What Skyrim's scripts call and "
           "Starfield does not have.}", "", "ActorValue Function AV(string asName) global"]
    for i, (n, e) in enumerate(AV_FORMS.items()):
        out += [f"    {'If' if i == 0 else 'ElseIf'} asName == \"{n}\"", f"        Return {e}"]
    out += ["    EndIf", '    Debug.Trace("S2S: actor value " + asName + " has no twin in Starfield yet", 1)',
            "    Return None", "EndFunction", "",
            "; an animation event by the name our graphs know it by (fo4sf.animnames.SCRIPT_EVENTS)",
            "string Function Anim(string asEvent) global"]
    for i, (n, e) in enumerate(animnames.SCRIPT_EVENTS.items()):
        out += [f"    {'If' if i == 0 else 'ElseIf'} asEvent == \"{n}\"", f"        Return \"{e}\""]
    out += ["    EndIf", "    Return asEvent", "EndFunction", "",
            "; SetRace() and SetRace(None) mean the original race in both games, but after one Starfield crashes when a save",
            "; is loaded (Starfield.exe+1919632: a person without a race). A race not converted yet is None too: no change",
            "Function SetRace(Actor akOn, Race akRace = None) global", "    If !akOn", "        Return", "    EndIf",
            "    Race own = akRace", "    If !own", "        own = akOn.GetLeveledActorBase().GetRace()", "    EndIf",
            "    If own && own != akOn.GetRace()", "        akOn.SetRace(own)", "    ElseIf !akRace",
            '        Debug.Trace("S2S: SetRace without a race on " + akOn + ": it keeps its own")', "    EndIf", "EndFunction", "",
            "; the base record of a person changed by a script: Starfield reads the record again when a save is loaded, and a",
            "; person it sets up before that is done has no race: the game crashes, now and then. Said to the person instead",
            "Function SetEssential(ActorBase akBase, bool abOn = true) global", "    Actor who = Person(akBase)", "    If who",
            "        who.SetEssential(abOn)", "    EndIf", "EndFunction",
            "Function SetProtected(ActorBase akBase, bool abOn = true) global", "    Actor who = Person(akBase)", "    If who",
            "        who.SetProtected(abOn)", "    EndIf", "EndFunction",
            "Actor Function Person(ActorBase akBase) global", "    If !akBase", "        Return None", "    EndIf",
            "    Actor who = akBase.GetUniqueActor()", "    If !who",
            '        Debug.Trace("S2S: the person of " + akBase + " is not known: essential / protected not set", 1)', "    EndIf",
            "    Return who", "EndFunction", "",
            "; a converted script's function, called on an object the caller knows only by its engine type",
            "Function CallTime(ScriptObject akOn, string asFunction, float afTime) global", "    Var[] args = new Var[1]",
            "    args[0] = afTime", "    akOn.CallFunctionNoWait(asFunction, args)", "EndFunction",
            "Function CallText(ScriptObject akOn, string asFunction, string asText) global", "    Var[] args = new Var[1]",
            "    args[0] = asText", "    akOn.CallFunctionNoWait(asFunction, args)", "EndFunction",
            "; a function of the engine that Starfield lets a script call on itself only",
            "Function Call0(ScriptObject akOn, string asFunction) global", "    CallNone(akOn, asFunction)", "EndFunction",
            "Function Call1(ScriptObject akOn, string asFunction, Var a1) global", "    Var[] args = new Var[1]",
            "    args[0] = a1", "    akOn.CallFunctionNoWait(asFunction, args)", "EndFunction",
            "Function Call2(ScriptObject akOn, string asFunction, Var a1, Var a2) global", "    Var[] args = new Var[2]",
            "    args[0] = a1", "    args[1] = a2", "    akOn.CallFunctionNoWait(asFunction, args)", "EndFunction",
            "Function Call3(ScriptObject akOn, string asFunction, Var a1, Var a2, Var a3) global",
            "    Var[] args = new Var[3]", "    args[0] = a1", "    args[1] = a2", "    args[2] = a3",
            "    akOn.CallFunctionNoWait(asFunction, args)", "EndFunction",
            "Function CallNone(ScriptObject akOn, string asFunction) global", "    Var[] args = new Var[0]",
            "    akOn.CallFunctionNoWait(asFunction, args)", "EndFunction",
            "string Function CallState(ScriptObject akOn, string asFunction) global", "    Var[] args = new Var[0]",
            "    Return akOn.CallFunction(asFunction, args) as string", "EndFunction", ""]

    def typ(t):
        base = t.replace("[]", "")
        b = TYPES.get(base.lower()) or (f"{NAMESPACE}:{base}" if lib.is_ours(base) else base)
        return b + ("[]" if t.endswith("[]") else "")
    for fn, (owner, ret, ps, tail) in sorted(missing.items()):
        args = [] if "global" in tail else [f"{owner} akSelf"]
        args += [f"{typ(t)} {n}" + (f" = {d}" if d else "") for t, n, d in ps]
        out.append(f"{typ(ret) + ' ' if ret else ''}Function {owner}_{fn}({', '.join(args)}) global")
        out.append(f'    Debug.Trace("S2S: {owner}.{fn} is not converted yet", 1)')
        if ret:
            r = ret.lower()
            out.append("    Return " + {"bool": "False", "int": "0", "float": "0.0", "string": '""'}.get(r, "None"))
        out += ["EndFunction", ""]
    return "\n".join(out)
