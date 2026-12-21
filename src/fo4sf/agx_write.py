"""Write Starfield .agx animation graphs (the graph-editor XML read by fo4sf.agx), from a small model:

    graph = {"name": "Data\\\\Meshes\\\\AnimTextData\\\\Tables\\\\Graphs\\\\X.agx",
             "start_variable": "", "start_method": "Default" | "Sync" | "Variable", "default": 0,
             "start_keep": True for a Sync variable kept when the machine is left; a node's "user_id" (default its
             index) is the value that names it,
             "nodes": [node, ...], "links": [(from_index, to_index, link_props), ...]}
    node  = {"kind": "anim", "tag": "Idle", "flags": [...], "props": {...}}               NT_ANIMATION_NODE
          | {"kind": "empty"}                                                             NT_ANIMATION_NODE, TagName None
          | {"kind": "sm", "name": "Locomotion", "graph": graph (nested, no "name")}      NT_STATE_MACHINE_EMBEDDED
          | {"kind": "ref", "graph_ref": "Jumping"}                                       NT_GRAPH_REF
          | {"kind": "blendtree", "name": "...", "graph": {"type": "blendtree", "nodes", "links"}}
                                                    NT_BLEND_TREE_EMBEDDED: a data-flow graph whose node 0 is its output
          | {"kind": "blend", "name", "variable", "variable_type": Parametric with curves, else Standard, "range",
             "inputs": [names], "curves": [[(range, weight), ...] per input] or None}           NT_BLEND_NODE
          | {"kind": "switch", "name", "variable", "variable_type": "Variable", "inputs": [case names],
             "tag_alteration": "Do Nothing"}                                                    NT_SWITCH_NODE
    link_props (state machine transitions): {"event", "condition", "blend" (s), "priority", "type" ("Smooth")}
    link_props (data links inside a blend tree): {"data": True, "input": index of the target's input}

Layout as in the shipped files (SW SFBM mod, Nexus 16022; verified by reading them): CRLF, tab indents; every node has
node_type, noninstanced, flags, name, pos / expanded pos, use_color_2, user_id, collapsed, guid, its inputs (a
transition INTO a state is a <link> on the target's input naming the source node and one of the source's output
slots), its outputs, and a property sheet of (Property, Value) rows with value types (0 int / variable, 1 float /
variable, 2 string, 3 bool). A state machine is a <graph> whose nodes are its states; its own sheet sets the start
selection.
Verified on vanilla graphs (owner's sf_anim_survey samples, 38 Starfield graphs, 2026-10-19): a state machine's default
state carries `<default_state>True</default_state>` as the first line of its <node>, unindented (75 machines, never
more than one, not always the first node); Start Selection Method is Default (0) / Sync (1, with an iSync* variable) /
Variable (2); vanilla nodes without flags have no <flags> element (the writer omits it too); flag names seen: Animation
Driven, Allow Rotation, Turn Animation, Is Attack Not Ready, Equip Not OK, Is Busy, Disable Foot IK, Block POV Switch.
A link's <node> is the source's 1-BASED index among its sibling nodes (verified 2026-10-19 on 42 vanilla graphs: all 362
state-machine transitions name an existing source with a free output slot that way, one transition per slot; 0-based
fails on a third of them; user_id is unrelated). Graphs written before this fix pointed every link one node too low.
"""
import uuid
from typing import Dict, List

ANIM_ROWS = [("TagName", 2, ""), ("Sync System", 2, ""), ("Sync Slave", 3, "False"), ("Send Event On End", 2, ""),
             ("State Variable", 0, ""), ("State Variable Ref Count", 0, ""), ("Update Ref Count When Inactive", 3, "True"),
             ("Speed Multiplier", 1, ""), ("Speed Multiplier Is Duration", 3, "False"), ("Crop Start Frames", 0, "0"),
             ("Crop End Frames", 0, "0"), ("Randomize Start Point", 3, "False"), ("Mirror", 3, "False"),
             ("Process Inactive Events", 3, "True"), ("Variable Control", 1, ""), ("Sync Only Transition Out", 3, "False")]
SM_ROWS = [("State Machine Name", 2, ""), ("Sync Only Transition Out", 3, "False")]
REF_ROWS = [("Graph Ref", 2, ""), ("Wrapped Graph", 3, "False")]
START_METHODS = ["Default", "Sync", "Variable"]
GRAPH_ROWS = [("Start Selection Method", 2, "Default"), ("Start Selection Variable", 0, ""),
              ("Maintain Sync Selection Variable When Exiting", 3, "False"), ("Update While Inactive", 3, "False")]
LINK_ROWS = [("Event", 2, ""), ("Comment", 2, ""), ("Condition", 2, ""), ("Blend Time", 1, "0.2"), ("Priority", 0, "0"),
             ("Allow Self Transition", 3, "False"), ("Do Not Follow Sync Group", 3, "False"),
             ("Transition Type", 2, "Smooth", 0)]
BLENDTREE_ROWS = [("Blend Tree Name", 2, ""), ("Sync Only Transition Out", 3, "False")]
BLENDTREE_GRAPH_ROWS = [("Blend Tree Name", 2, "")]
# dropdown list orders (CALUMI.Motion's definitions; they match the list indexes in the shipped files)
BLEND_VARIABLE_TYPES = ["Standard", "Parametric", "Layer"]
SWITCH_VARIABLE_TYPES = ["Event", "Variable", "Event and Variable"]
TAG_ALTERATIONS = ["Do Nothing", "Prefix", "Suffix"]
NODE_TYPES = {"anim": "NT_ANIMATION_NODE", "empty": "NT_ANIMATION_NODE", "sm": "NT_STATE_MACHINE_EMBEDDED",
              "ref": "NT_GRAPH_REF", "blendtree": "NT_BLEND_TREE_EMBEDDED", "blend": "NT_BLEND_NODE",
              "switch": "NT_SWITCH_NODE", "speed_scale": "NT_SPEED_SCALE", "set_orient": "NT_SET_ORIENT",
              "timer": "NT_TIMER_EVENT"}
NODE_NAMES = {"anim": "Animation", "empty": "Animation", "sm": "State Machine Embedded", "ref": "Graph Ref",
              "blendtree": "Blend Tree Embedded", "blend": "Blend", "switch": "Switch", "speed_scale": "Speed Scale",
              "set_orient": "Set Orient", "timer": "Timer Event"}
# blend tree nodes that pass one input through and change it, with their input's name and their sheet, as most shipped
# graphs have them (45 speed scales, 57 set orients read, 2026-12-21). A speed scale plays its input faster or slower so
# that the feet cover the ground at the actor's Speed: every shipped walk stands behind one. A set orient ends a turning
# clip facing NPCHeading: every shipped creature turn stands behind one (Creature_IdleTurning)
PASS_ROWS = {
    "speed_scale": ("passthrough", [("Desired Speed Var", 1, "Speed"), ("Min Scale", 1, "0.1"), ("Max Scale", 1, "1.5"),
                                    ("Blend rate when active", 1, "2"), ("Blend rate when inactive", 1, "0"),
                                    ("Disable Before", 1, "-1"), ("Disable After", 1, "-1")]),
    "set_orient": ("Input", [("Name", 2, "Set Orient"), ("Type", 2, "End Orient", 1), ("Orient Var", 1, "NPCHeading"),
                             ("Turn Anim Camera Var", 1, ""), ("Is Using Code Driven Rotation", 3, ""),
                             ("Max Correction Speed", 1, "2"), ("Max Post Correction Speed", 1, "0.5"),
                             ("Clamped Blend Time", 1, "0.1"), ("Is Active Bool", 0, "1"), ("Time", 1, "-1"),
                             ("Disable When Inactive", 3, "False")]),
    # sends an event a random time after it starts (22 in the shipped graphs; Creature_Graze's GrazeStop: 10 to 60 s)
    "timer": ("passthrough", [("Name", 2, "Timer Event"), ("Min time", 1, "0"), ("Max time", 1, "4"),
                              ("Event Name", 2, ""), ("Reset Event Name", 2, "")])}


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _sheet(rows, values: Dict[str, str], ind: str) -> List[str]:
    out = [f"{ind}<property_sheet>", f"{ind}\t<num_columns>2</num_columns>",
           f"{ind}\t<column> <header>Property</header> <types>5</types> </column>",
           f"{ind}\t<column> <header>Value</header> <types>5</types> </column>"]
    for row in rows:
        name, typ, default = row[0], row[1], row[2]
        val = values.get(name, default)
        li = f" <listindex>{row[3]}</listindex>" if len(row) > 3 else ""
        out += [f"{ind}\t<row>", f"{ind}\t\t<prop> <type>2</type> <value>{_esc(name)}</value> </prop>",
                f"{ind}\t\t<prop> <type>{typ}</type> <value>{_esc(val)}</value>{li} </prop>", f"{ind}\t</row>"]
    out.append(f"{ind}</property_sheet>")
    return out


class _Ids:
    def __init__(self, seed: str):
        self.n, self.seed = 0, seed

    def next(self):
        self.n += 1
        return self.n

    def guid(self):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.seed}/{self.next()}"))


def _curve_at(points, x: float) -> float:
    """A curve's weight at x: linear between its points, its end weights outside them."""
    pts = sorted(points)
    if not pts:
        return 0.0
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, w0), (x1, w1) in zip(pts, pts[1:]):
        if x <= x1:
            return w0 if x1 == x0 else w0 + (w1 - w0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def shared_grid(curves):
    """A blend's curves moved onto one grid of points: the same Ranges, ascending from 0 to 1, on every input.
    Starfield's blend node finds its place by scanning input 0's points only and reads every other input at the same
    point indices; a value past input 0's last point leaves all weights 0 and the blend plays nothing (BlendNodeInstance
    constructor 0x1422956b0 and update 0x142295c10, checked 2026-12-17). All 182 shipped multi-input blend nodes have
    such a grid; our turn blends (three hats on -45..45) did not, and a dragon state re-entered while turning froze."""
    if not any(curves):
        return curves
    grid = sorted({0.0, 1.0} | {round(min(max(x, 0.0), 1.0), 6) for c in curves for x, _w in c})
    return [[(x, round(_curve_at(c, x), 6) if c else 0.0) for x in grid] for c in curves]


def _graph_body(g: Dict, ids: _Ids, ind: str) -> List[str]:
    nodes, links = g["nodes"], g.get("links", [])
    outs = {i: [] for i in range(len(nodes))}                        # source node -> its output slot ids
    incoming = {i: [] for i in range(len(nodes))}
    for k, (a, b, props) in enumerate(links):
        if not (0 <= a < len(nodes) and 0 <= b < len(nodes)):
            raise ValueError(f"link {k} {a}->{b} outside the graph")
        slot = len(outs[a])
        outs[a].append(ids.next())
        incoming[b].append((a, slot, props))
    if g.get("type") == "blendtree":
        consumed = {a for a, _b, _p in links}
        if 0 in consumed:
            raise ValueError("a blend tree's node 0 is its output and must not feed another node")
    # shipped graphs: every blend tree has Link_Style 0 (183 files, 586 embedded), every state machine but one 1;
    # a blend tree written with 1 closed the game when the dragon's translated flight graph loaded (B1, 2026-12-16)
    lines = [f"{ind}<Link_Style>{0 if g.get('type') == 'blendtree' else 1}</Link_Style>"]
    default = None if g.get("type") == "blendtree" else g.get("default", 0)
    if default is not None and nodes and not 0 <= default < len(nodes):
        raise ValueError(f"default state {default} outside the graph")
    for i, n in enumerate(nodes):
        kind = n["kind"]
        flags = "".join(f"<flag>{_esc(f)}</flag>" for f in n.get("flags", []))
        lines.append(f"{ind}<node>")
        if i == default:
            lines.append("<default_state>True</default_state>")           # unindented, as in the shipped files
        lines += [f"{ind}\t<node_type>{NODE_TYPES[kind]}</node_type>", f"{ind}\t<noninstanced>False</noninstanced>"]
        if kind == "blend":
            curves = shared_grid(n.get("curves") or [[] for _ in n.get("inputs", [])])
            # the curve editor's grid: 1-32 on every shipped Parametric blend, 0 on Standard / Layer ones (verified
            # 2026-12-16 on 182 blend nodes)
            lines.append(f"{ind}\t<divisions>{n.get('divisions', 4 if n.get('curves') else 0)}</divisions>")
            for pts in curves:
                lines.append(f"{ind}\t<blendInput>")
                for r, w in pts:
                    lines.append(f"{ind}\t\t<point><Range>{r:g}</Range><Weight>{w:g}</Weight></point>")
                lines.append(f"{ind}\t</blendInput>")
        elif flags:
            lines.append(f"{ind}\t<flags>{flags}</flags>")
        lines += [f"{ind}\t<name>{NODE_NAMES[kind]}</name>",
                  f"{ind}\t<pos_x>{200 + 220 * (i % 6)}</pos_x>", f"{ind}\t<pos_y>{150 + 160 * (i // 6)}</pos_y>",
                  f"{ind}\t<expanded_pos_x>{200 + 220 * (i % 6)}</expanded_pos_x>",
                  f"{ind}\t<expanded_pos_y>{150 + 160 * (i // 6)}</expanded_pos_y>",
                  f"{ind}\t<use_color_2>False</use_color_2>", f"{ind}\t<user_id>{n.get('user_id', i)}</user_id>",
                  f"{ind}\t<collapsed>True</collapsed>", f"{ind}\t<guid>{ids.guid()}</guid>"]
        in_names = n.get("inputs") or ([PASS_ROWS[kind][0]] if kind in PASS_ROWS else [""])
        groups = [[x for x in incoming[i] if x[2].get("input", 0) == k] for k in range(len(in_names))]
        trans = [x for x in incoming[i] if not x[2].get("data")]
        if trans and not n.get("inputs"):
            # a state's incoming transitions each get their own input: no shipped graph puts two links in one input
            # (verified 2026-12-17 on all 6,539 inputs), and in game only the first link of ours took effect (the
            # dragon's Glide -> Flap, second on Flap's input, was refused; Flap -> Glide, first, worked)
            groups = [[x] for x in trans]
            in_names = [""] * len(groups)
        for k, iname in enumerate(in_names):
            lines.append(f"{ind}\t<input> <name>{_esc(iname)}</name> <id>{ids.next()}</id> <idx>{k}</idx>")
            for a, slot, props in groups[k]:
                lines += ["", f"{ind}\t\t<link>",                       # source = 1-based index among siblings
                          f"{ind}\t\t\t<node>{a + 1}</node> <output>{slot}</output> <hidden>False</hidden>"]
                if not props.get("data"):
                    vals = {"Event": props.get("event", ""), "Condition": props.get("condition", ""),
                            "Blend Time": f"{props.get('blend', 0.2):g}", "Priority": str(props.get("priority", 0)),
                            "Transition Type": props.get("type", "Smooth"), "Comment": props.get("comment", "")}
                    lines += _sheet(LINK_ROWS, vals, ind + "\t")
                lines.append(f"{ind}\t\t</link>")
            lines.append(" </input>")
        has_out = kind in ("blend", "switch") or kind in PASS_ROWS
        out_name = "Out" if has_out else ""
        for slot, oid in enumerate(outs[i] or ([ids.next()] if has_out else [])):
            lines += [f"{ind}\t<output> <name>{out_name}</name> <id>{oid}</id> <idx>{slot}</idx>", " </output>"]
        if kind in ("anim", "empty"):
            vals = dict(n.get("props", {}))
            vals["TagName"] = n.get("tag") or "None" if kind == "anim" else "None"
            lines += _sheet(ANIM_ROWS, vals, ind + "\t")
        elif kind == "sm":
            lines += _sheet(SM_ROWS, {"State Machine Name": n.get("name", "")}, ind + "\t")
            lines.append(f"{ind}\t<graph>")
            lines += _graph_body(n["graph"], ids, ind + "\t\t")
            lines.append(f"{ind}\t</graph>")
        elif kind in PASS_ROWS:
            lines += _sheet(PASS_ROWS[kind][1], n.get("props", {}), ind + "\t")
        elif kind == "ref":
            lines += _sheet(REF_ROWS, {"Graph Ref": n.get("graph_ref", "")}, ind + "\t")
        elif kind == "blendtree":
            lines += _sheet(BLENDTREE_ROWS, {"Blend Tree Name": n.get("name", "")}, ind + "\t")
            sub = dict(n["graph"], type="blendtree")
            lines.append(f"{ind}\t<graph>")
            lines += _graph_body(sub, ids, ind + "\t\t")
            lines.append(f"{ind}\t</graph>")
        elif kind == "blend":
            # a blend on a variable with weight curves is Parametric in every shipped graph (126 of 126); Standard
            # and Layer blends have neither and weigh their inputs by the input sheet's Param / events
            vt = n.get("variable_type") or ("Parametric" if n.get("variable") and n.get("curves") else "Standard")
            lo, hi = n.get("range", (0.0, 1.0))
            rows = [("Name", 2, ""), ("Variable Name", 1, ""), ("Variable Type", 2, vt, BLEND_VARIABLE_TYPES.index(vt)),
                    ("Sync Variable", 0, ""), ("Input Lock Time", 1, "-1"), ("Range Min", 1, "0"), ("Range Max", 1, "1"),
                    ("Wrap To Range", 3, "False"), ("Max Blend Time", 1, "0"), ("Normalize Weights", 3, "False"),
                    ("Only Highest Weight Active", 3, "False")]
            lines += _sheet(rows, {"Name": n.get("name", ""), "Variable Name": n.get("variable", ""),
                                   "Range Min": f"{lo:g}", "Range Max": f"{hi:g}"}, ind + "\t")
            # the input sheet every shipped blend node has (182 of 182): per input its Param (0 on a Parametric
            # blend; a Standard blend's resting weight, here 1 for the first input), SM Evt and the events that
            # enable / disable it. A blend tree without it closed the game as the graph started (2026-12-16)
            ins = n.get("inputs", [])
            params = n.get("input_params") or ["0" if vt == "Parametric" else ("1" if k == 0 else "0")
                                               for k in range(len(ins))]
            en, dis = n.get("enable_events") or [""] * len(ins), n.get("disable_events") or [""] * len(ins)
            lines += _input_table(["Param", "SM Evt", "Enable Events", "Disable Events"], [1, 3, 2, 2],
                                  [[name, params[k], "False", en[k], dis[k]] for k, name in enumerate(ins)], ind + "\t")
        elif kind == "switch":
            vt = n.get("variable_type", "Variable")
            ta = n.get("tag_alteration", "Do Nothing")
            rows = [("Name", 2, ""), ("Variable Name", 0, ""), ("Variable Type", 2, vt, SWITCH_VARIABLE_TYPES.index(vt)),
                    ("Max Blend Time", 1, "0"), ("Randomize If Invalid", 3, "False"),
                    ("Tag Alteration", 2, ta, TAG_ALTERATIONS.index(ta))]
            lines += _sheet(rows, {"Name": n.get("name", ""), "Variable Name": n.get("variable", "")}, ind + "\t")
            # the case sheet every shipped switch has (434 of 434): per case Def., SM Evt, Param (the variable's
            # value that picks it: 0, 1, 2 ...), Tag and the events that pick it
            ins = n.get("inputs", [])
            evs = n.get("case_events") or [""] * len(ins)
            lines += _input_table(["Def.", "SM Evt", "Param", "Tag", "Event List"], [3, 3, 0, 2, 2],
                                  [[name, "False", "False", str(k), "", evs[k]] for k, name in enumerate(ins)],
                                  ind + "\t")
        if g.get("type") != "blendtree":
            # a state carries Enter Events and Exit Events sheets (2052 of the 2055 states in the shipped graphs,
            # verified 2026-12-16; Creature_Melee's MeleeAttack01 sends AttackStart / AttackStop from them)
            ev = lambda key: [["False", e, ""] for e in n.get(key, [])]
            lines += _table(["Non Instanced", "Enter Events", "Payload"], [3, 2, 2], ev("enter_events"), ind + "\t")
            lines += _table(["Non Instanced", "Exit Events", "Payload"], [3, 2, 2], ev("exit_events"), ind + "\t")
        lines.append(f"{ind}</node>")
    # graph-level sheets, one tab in from the nodes, as the shipped files have them (verified 2026-12-16 on
    # Creature_Staggers / Creature_Melee / GunActions / Furniture / Creature_Flying, top-level and nested): a blend
    # tree has its Blend Tree Name sheet and a Swap Graph Events sheet; a state machine its Property / Value sheet, a
    # State Name / Node ID table naming every state (node order; Node ID = its user_id), and Enter Events, Exit Events
    # and Swap Graph Events sheets (empty here). Graphs written without the last four played nothing in game (the
    # dragon's translated BHR_Default stood in its bind pose, 2026-12-16).
    gi = ind + "\t"
    if g.get("type") == "blendtree":
        lines += _sheet(BLENDTREE_GRAPH_ROWS, {"Blend Tree Name": g.get("tree_name", "")}, gi)
        lines += _table(["Swap Graph Events", "Blend Time"], [2, 1], [], gi)
        return lines
    sv = g.get("start_variable", "")
    method = g.get("start_method") or ("Variable" if sv else "Default")
    rows = [r if r[0] != "Start Selection Method" else (r[0], r[1], method, START_METHODS.index(method))
            for r in GRAPH_ROWS]
    lines += _sheet(rows, dict({"Start Selection Variable": sv}, **(
        {"Maintain Sync Selection Variable When Exiting": "True"} if g.get("start_keep") else {})), gi)
    lines += _table(["State Name", "Node ID"], [2, 0],
                    [[state_name(n), str(n.get("user_id", i))] for i, n in enumerate(nodes)], gi)
    lines += _table(["Non Instanced", "Enter Events", "Payload"], [3, 2, 2], [], gi)
    lines += _table(["Non Instanced", "Exit Events", "Payload"], [3, 2, 2], [], gi)
    lines += _table(["Swap Graph Events", "Blend Time"], [2, 1], [], gi)
    return lines


def state_name(n: Dict) -> str:
    """A state's name in its machine's State Name table: an animation node's tag (None without one, as the shipped
    files write it), else the node's own name (a graph ref: the graph it names)."""
    kind = n["kind"]
    if kind in ("anim", "empty"):
        return n.get("tag") or "None"
    if kind == "ref":
        return n.get("graph_ref") or NODE_NAMES[kind]
    return n.get("name") or NODE_NAMES[kind]


def _input_table(headers: List[str], types: List[int], rows: List[List[str]], ind: str) -> List[str]:
    """A sheet whose first column (unnamed, string) names each row (a blend's input, a switch's case)."""
    out = [f"{ind}<property_sheet>", f"{ind}\t<num_columns>{len(headers) + 1}</num_columns>",
           f"{ind}\t<column> <header></header> <types>2</types> </column>"]
    out += [f"{ind}\t<column> <header>{_esc(h)}</header> <types>{t}</types> </column>" for h, t in zip(headers, types)]
    for row in rows:
        out.append(f"{ind}\t<row>")
        out += [f"{ind}\t\t<prop> <type>{t}</type> <value>{_esc(v)}</value> </prop>" for v, t in zip(row, [2] + types)]
        out.append(f"{ind}\t</row>")
    out.append(f"{ind}</property_sheet>")
    return out


def _table(headers: List[str], types: List[int], rows: List[List[str]], ind: str) -> List[str]:
    """A sheet whose first column is unnamed (string) and the rest headers / types, one row per entry."""
    out = [f"{ind}<property_sheet>", f"{ind}\t<num_columns>{len(headers) + 1}</num_columns>",
           f"{ind}\t<column> <header></header> <types>2</types> </column>"]
    out += [f"{ind}\t<column> <header>{_esc(h)}</header> <types>{t}</types> </column>" for h, t in zip(headers, types)]
    for row in rows:
        out.append(f"{ind}\t<row>")
        out.append(f"{ind}\t\t<prop> <type>2</type> <value></value> </prop>")
        out += [f"{ind}\t\t<prop> <type>{t}</type> <value>{_esc(v)}</value> </prop>" for v, t in zip(row, types)]
        out.append(f"{ind}\t</row>")
    out.append(f"{ind}</property_sheet>")
    return out


def write(g: Dict) -> bytes:
    ids = _Ids(g.get("name", "graph"))
    head = ["<root>", f"<Name>{_esc(g['name'])}</Name>"]
    if g.get("category"):
        head.append(f"<Category>{_esc(g['category'])}</Category>")
    if g.get("type") == "blendtree" and "tree_name" not in g:   # a blend tree file names itself (Creature_Flying)
        g = dict(g, tree_name=g["name"].replace("/", "\\").rsplit("\\", 1)[-1].rsplit(".", 1)[0])
    lines = head + _graph_body(g, ids, "") + ["</root>", ""]
    return "\r\n".join(lines).encode("ascii", "replace")
