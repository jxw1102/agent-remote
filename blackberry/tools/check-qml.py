#!/usr/bin/env python3
"""Check Cascades QML against the device qmltypes and the C++ surface.

Cascades is not runnable on the host. This stops the failures that otherwise
show up only on the phone: an unregistered type, a bad enum, a call to a
method PhoneClient does not have, a script-block property binding (the
document dies with "Expected token ':'"), a visual property on an action
item, and a ListItemData field the call log never stores.

    python3 check-qml.py                 # SipLine: types + full C++ surface
    python3 check-qml.py FILE.qml ...    # any Cascades app: types only

With file arguments it checks only what is portable - element registration,
enums, braces, duplicate properties, action-item properties. The C++ surface
and ListItemData checks are SipLine-specific and are skipped, because the
named headers do not exist in another project. Without arguments it behaves
exactly as before.
"""

import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
QMLTYPES_DIR = os.path.join(HERE, "qmltypes")
ASSETS = os.path.join(ROOT, "assets")
PHONE_HPP = os.path.join(ROOT, "src", "phoneclient.hpp")
PHONE_CPP = os.path.join(ROOT, "src", "phoneclient.cpp")
UI_HPP = os.path.join(ROOT, "src", "applicationui.hpp")
BOOK_HPP = os.path.join(ROOT, "src", "contactbook.hpp")
BOOK_CPP = os.path.join(ROOT, "src", "contactbook.cpp")
DESK_HPP = os.path.join(ROOT, "src", "desk.hpp")
TONE_HPP = os.path.join(ROOT, "src", "keytone.hpp")
EAR_HPP = os.path.join(ROOT, "src", "earsensor.hpp")
SIPUA_CPP = os.path.join(ROOT, "src", "sipua.cpp")

ATTACHED_OK = {
    "StackLayout", "DockLayout", "GridLayout", "AbsoluteLayout", "FlowListLayout",
    "GridListLayout", "StackListLayout",
    "StackLayoutProperties", "AbsoluteLayoutProperties", "FlowListLayoutProperties",
    "ListItemComponent",
}


def load_registered_types():
    element_types = set()
    enum_values = {}
    export_re = re.compile(r'"[\w.]+/(\w+)\s')
    for path in glob.glob(os.path.join(QMLTYPES_DIR, "*.qmltypes")):
        text = open(path, encoding="utf-8", errors="replace").read()
        for comp in re.split(r'\n    Component \{', text):
            exports = re.search(r'exports:\s*\[(.*?)\]', comp, re.S)
            names = set(export_re.findall(exports.group(1))) if exports else set()
            for n in names:
                element_types.add(n)
            for enum in re.finditer(r'Enum \{(.*?)\}', comp, re.S):
                vals = set(re.findall(r'"(\w+)"\s*:', enum.group(1)))
                if not vals:
                    vals = set(re.findall(r'"(\w+)"', enum.group(1)))
                for n in names:
                    enum_values.setdefault(n, set()).update(vals)
    return element_types, enum_values


def load_type_exports():
    """Keep module, exported name and version; imports are file-local in QML."""
    exports = set()
    for path in glob.glob(os.path.join(QMLTYPES_DIR, "*.qmltypes")):
        with open(path, encoding="utf-8", errors="replace") as stream:
            text = stream.read()
        for module, name, major, minor in re.findall(
                r'"([\w.]+)/(\w+)\s+(\d+)\.(\d+)"', text):
            exports.add((module, name, int(major), int(minor)))
    return exports


def imported_types(path, text, exports):
    """Resolve each explicit import; never leak another file/module's types."""
    allowed = set()
    # Comments cannot grant an import. Keep quoted directory imports intact.
    text = re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                  lambda m: ('\n' * m.group().count('\n')) if m.group().startswith(('/',)) else m.group(), text, flags=re.S)
    modules = []
    for module, major, minor, alias in re.findall(
            r'^\s*import\s+([\w.]+)\s+(\d+)\.(\d+)(?:\s+as\s+(\w+))?\s*$', text, re.M):
        modules.append(module)
        for owner, name, first_major, first_minor in exports:
            if owner == module and first_major == int(major) and first_minor <= int(minor):
                allowed.add((alias + "." if alias else "") + name)
    # Local component visibility belongs to this directory, not all CLI targets.
    for local in glob.glob(os.path.join(os.path.dirname(path), "*.qml")):
        allowed.add(os.path.splitext(os.path.basename(local))[0])
    for folder, alias in re.findall(r'^\s*import\s+"([^"\n]+)"(?:\s+as\s+(\w+))?\s*$', text, re.M):
        for local in glob.glob(os.path.join(os.path.dirname(path), folder, "*.qml")):
            allowed.add((alias + "." if alias else "") + os.path.splitext(os.path.basename(local))[0])
    return allowed


def imported_type_errors(path, text, clean, exports):
    allowed = imported_types(path, text, exports)
    errors = []
    by_name = {}
    for module, name, major, minor in exports:
        by_name.setdefault(name, set()).add("%s %d.%d" % (module, major, minor))
    for t in element_types_used(clean):
        if t not in allowed:
            origin = ", ".join(sorted(by_name.get(t.split('.')[-1], [])))
            errors.append('%s: element "%s" is not available from this file\'s imports%s'
                          % (os.path.basename(path), t, " (exported by " + origin + ")" if origin else ""))
    for owner, value in enum_refs_used(clean):
        if owner in by_name and owner not in allowed:
            errors.append('%s: type namespace "%s" is not available from this file\'s imports'
                          % (os.path.basename(path), owner))
    return errors


def load_surface(path):
    text = open(path, encoding="utf-8").read()
    props = set(re.findall(r'Q_PROPERTY\([^)]*?\b(\w+)\s+READ\b', text))
    invokables = set(re.findall(r'Q_INVOKABLE[^;{]*?\b(\w+)\s*\(', text))
    return props, invokables


def strip_comments_strings(text):
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            while i < n and text[i] != '\n':
                i += 1
            continue
        if c == '"':
            out.append('""')
            i += 1
            while i < n and text[i] != '"':
                if text[i] == '\\':
                    i += 1
                i += 1
            i += 1
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def element_types_used(clean):
    return set(re.findall(r'(?m)(?:^|[\[\s])([A-Z]\w*(?:\.[A-Z]\w*)?)\s*\{', clean))


def enum_refs_used(clean):
    return re.findall(r'\b([A-Z]\w+)\.([A-Z]\w+)\b', clean)


def member_uses(clean, name):
    calls = set(re.findall(r'\b%s\.(\w+)\s*\(' % name, clean))
    reads = set(re.findall(r'\b%s\.(\w+)\b' % name, clean)) - calls
    return calls, reads


def script_block_properties(clean):
    """property name: { ... } is rejected by this Cascades build."""
    return re.findall(r'(?m)^[ \t]*property\s+\w+\s+\w+\s*:\s*\{', clean)


def duplicate_properties(clean):
    # "id" is here because a duplicated id makes the whole document fail to
    # load at runtime ("Property value set multiple times" -> no root object ->
    # the app hangs on its splash screen), which an edit that inserts an id can
    # easily cause and nothing else here would catch.
    watch = ("id", "attachedObjects", "actions", "listItemComponents", "controls",
             "gestureHandlers", "animations", "layoutProperties", "textStyle")
    seen = {}
    out = []
    depth = 0
    for line in clean.split("\n"):
        stripped = line.strip()
        for name in watch:
            if re.match(r'^%s\s*:' % re.escape(name), stripped):
                seen.setdefault(depth, {})
                seen[depth][name] = seen[depth].get(name, 0) + 1
        opens = line.count('{') + line.count('[')
        closes = line.count('}') + line.count(']')
        if closes:
            for d in sorted([d for d in seen if d >= depth], reverse=True):
                for nm, n in seen[d].items():
                    if n > 1:
                        out.append((nm, d, n))
                del seen[d]
        depth += opens - closes
    for d, names in seen.items():
        for nm, n in names.items():
            if n > 1:
                out.append((nm, d, n))
    return out


def method_insert_keys(src, signature):
    m = re.search(re.escape(signature), src)
    if not m:
        return None
    i = src.index("{", m.end())
    depth = 0
    body = None
    for k in range(i, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                body = src[i:k]
                break
    if body is None:
        return None
    return set(re.findall(r'\.insert\(QLatin1String\("(\w+)"', body))


def remember_keys():
    src = open(SIPUA_CPP, encoding="utf-8").read()
    m = re.search(r'SipUa::remember\(', src)
    if not m:
        return None
    i = src.index('{', m.end())
    depth = 0
    body = None
    for k in range(i, len(src)):
        if src[k] == '{':
            depth += 1
        elif src[k] == '}':
            depth -= 1
            if depth == 0:
                body = src[i:k]
                break
    if body is None:
        return None
    return set(re.findall(r'\.insert\(QLatin1String\("(\w+)"', body))



# Action items derive from AbstractActionItem -> UIObject, NOT from VisualNode,
# so none of the visual properties exist on them. Assigning one is not a
# warning at runtime: QmlDocument refuses to load the whole document and the
# app dies at startup with "Cannot assign to non-existent property".
ACTION_ITEM_TYPES = {
    "ActionItem", "DeleteActionItem", "InvokeActionItem",
    "AbstractActionItem", "ActionSet",
}
VISUAL_ONLY_PROPS = {
    "visible", "opacity", "preferredWidth", "preferredHeight",
    "minWidth", "minHeight", "maxWidth", "maxHeight",
    "horizontalAlignment", "verticalAlignment",
    "leftMargin", "rightMargin", "topMargin", "bottomMargin",
    "layoutProperties", "background", "rotationZ", "scaleX", "scaleY",
}


def visual_props_on_action_items(clean):
    """Yield (line_no, type, prop) for a visual property set on an action item."""
    out = []
    stack = []            # (type, brace depth at which it opened)
    depth = 0
    for lineno, line in enumerate(clean.split("\n"), 1):
        m = re.search(r"\b(\w+)\s*\{", line)
        opened = m.group(1) if m else None

        prop = re.match(r"\s*(\w+)\s*:", line)
        if prop and stack and prop.group(1) in VISUAL_ONLY_PROPS:
            out.append((lineno, stack[-1][0], prop.group(1)))

        if opened in ACTION_ITEM_TYPES:
            stack.append((opened, depth))
        depth += line.count("{") - line.count("}")
        while stack and depth <= stack[-1][1]:
            stack.pop()
    return out



def list_separator_errors(clean):
    """QML object lists require commas between object definitions (Qt 4.8)."""
    tokens = list(re.finditer(r'[A-Za-z_$][\w$]*|[{}\[\],]|[^\s]', clean))
    stack = []
    errors = []
    awaiting = False
    for token in tokens:
        value = token.group()
        if awaiting and value not in (',', ']'):
            errors.append(clean.count('\n', 0, token.start()) + 1)
        awaiting = False
        if value in ('{', '['):
            stack.append(value)
        elif value in ('}', ']'):
            opening = stack.pop() if stack else None
            if value == '}' and opening == '{' and stack and stack[-1] == '[':
                awaiting = True
    return errors


def check_portable(paths, element_types, enum_values):
    """Project-independent checks, for a Cascades app that is not SipLine."""
    local = set()
    for p in paths:
        local.add(os.path.splitext(os.path.basename(p))[0])
    allowed = element_types | ATTACHED_OK | local
    known_enums = set(enum_values)
    errors = []

    for path in paths:
        name = os.path.basename(path)
        if not os.path.isfile(path):
            errors.append("%s: no such file" % name)
            continue
        source = open(path, encoding="utf-8").read()
        clean = strip_comments_strings(source)
        errors.extend(imported_type_errors(path, source, clean, load_type_exports()))
        for lineno in list_separator_errors(clean):
            errors.append('%s:%d: missing comma between list objects (Qt 4.8)' % (name, lineno))
        if clean.count('{') != clean.count('}'):
            errors.append("%s: unbalanced braces" % name)
        for hit in script_block_properties(clean):
            errors.append("%s: script-block property binding (%s) - use a "
                          "ternary or a function" % (name, hit.strip()))
        for dup in duplicate_properties(clean):
            errors.append("%s: property '%s' assigned %d times at depth %d"
                          % (name, dup[0], dup[2], dup[1]))
        for lineno, atype, prop in visual_props_on_action_items(clean):
            errors.append("%s:%d: %s has no '%s' - action items are not "
                          "VisualNodes, and this stops the app loading at "
                          "startup" % (name, lineno, atype, prop))

        for etype, eval_ in enum_refs_used(clean):
            if etype in known_enums and eval_ not in enum_values[etype]:
                errors.append('%s: %s.%s is not a value of that enum'
                              % (name, etype, eval_))

    if errors:
        for e in errors:
            print("ERROR " + e)
        return 1
    print("QML static validation OK (%d catalog types, %d files; per-file module/version imports checked)"
          % (len(element_types), len(paths)))
    return 0


def main():
    targets = [a for a in sys.argv[1:] if a.endswith(".qml")]
    portable_only = bool(targets)

    element_types, enum_values = load_registered_types()
    if portable_only:
        return check_portable(targets, element_types, enum_values)

    phone_props, phone_calls = load_surface(PHONE_HPP)
    ui_props, ui_calls = load_surface(UI_HPP)
    book_props, book_calls = load_surface(BOOK_HPP)
    desk_props, desk_calls = load_surface(DESK_HPP)
    tone_props, tone_calls = load_surface(TONE_HPP)
    ear_props, ear_calls = load_surface(EAR_HPP)
    local = set()
    for path in glob.glob(os.path.join(ASSETS, "*.qml")):
        local.add(os.path.splitext(os.path.basename(path))[0])
    allowed = element_types | ATTACHED_OK | local
    known_enums = set(enum_values)
    errors = []

    for path in sorted(glob.glob(os.path.join(ASSETS, "*.qml"))):
        name = os.path.basename(path)
        source = open(path, encoding="utf-8").read()
        clean = strip_comments_strings(source)
        errors.extend(imported_type_errors(path, source, clean, load_type_exports()))
        if clean.count('{') != clean.count('}'):
            errors.append("%s: unbalanced braces" % name)
        for hit in script_block_properties(clean):
            errors.append("%s: script-block property binding (%s) — use a ternary or a function"
                          % (name, hit.strip()))
        for lineno, atype, prop in visual_props_on_action_items(clean):
            errors.append("%s:%d: %s has no '%s' - action items are not "
                          "VisualNodes, and this stops the app loading at "
                          "startup" % (name, lineno, atype, prop))
        for dup in duplicate_properties(clean):
            errors.append("%s: property '%s' assigned %d times at depth %d"
                          % (name, dup[0], dup[2], dup[1]))
        for t in element_types_used(clean):
            if t not in allowed:
                errors.append('%s: element "%s" is not registered' % (name, t))
        for etype, eval_ in enum_refs_used(clean):
            if etype in known_enums and eval_ not in enum_values[etype]:
                errors.append('%s: %s.%s is not a value of that enum' % (name, etype, eval_))
        for prefix, props, inv in (
            ("phone", phone_props, phone_calls),
            ("_phone", phone_props, phone_calls),
            ("ui", ui_props, ui_calls),
            ("_ui", ui_props, ui_calls),
            ("book", book_props, book_calls),
            ("_book", book_props, book_calls),
            ("desk", desk_props, desk_calls),
            ("_desk", desk_props, desk_calls),
            ("_tone", tone_props, tone_calls),
            ("_ear", ear_props, ear_calls),
        ):
            calls, reads = member_uses(clean, prefix)
            for c in calls:
                if c not in inv:
                    errors.append("%s: %s.%s() is not Q_INVOKABLE" % (name, prefix, c))
            for r in reads:
                if r not in props and r not in inv:
                    errors.append("%s: %s.%s is not a property" % (name, prefix, r))

    keys = remember_keys()
    if keys is None:
        errors.append("sipua.cpp: SipUa::remember was not found")
    else:
        # The UI adds its own fields (name, mark, time) on top of the
        # service row.
        phone_src_for_log = open(PHONE_CPP, encoding="utf-8").read()
        ui_keys = method_insert_keys(phone_src_for_log, "PhoneClient::rebuildLog(")
        if ui_keys is None:
            errors.append("PhoneClient::rebuildLog( was not found")
        else:
            keys = keys | ui_keys
        for page in ("LogPage.qml", "CallsPane.qml"):
            page_path = os.path.join(ASSETS, page)
            if not os.path.exists(page_path):
                continue
            clean = strip_comments_strings(open(page_path, encoding="utf-8").read())
            for field in set(re.findall(r'ListItemData\.(\w+)', clean)):
                if field not in keys:
                    errors.append("%s: ListItemData.%s is not stored on a call-log row" % (page, field))

    phone_src = open(PHONE_CPP, encoding="utf-8").read()
    book_src = open(BOOK_CPP, encoding="utf-8").read()
    row_sources = {
        "PhoneClient::rebuildInbox(": phone_src,
        "PhoneClient::rebuildThread(": phone_src,
        "PhoneClient::appLogRow(": phone_src,
        "ContactBook::search(": book_src,
        "ContactBook::fillPhones(": book_src,
        "ContactBook::runMatch(": book_src,
    }
    for page, fn in (("InboxPage.qml", "PhoneClient::rebuildInbox("),
                     ("MessagesPane.qml", "PhoneClient::rebuildInbox("),
                     ("ThreadPage.qml", "PhoneClient::rebuildThread("),
                     ("AppLogPage.qml", "PhoneClient::appLogRow("),
                     ("PeoplePane.qml", "ContactBook::search("),
                     ("ContactPage.qml", "ContactBook::fillPhones("),
                     ("main.qml", "ContactBook::runMatch(")):
        page_path = os.path.join(ASSETS, page)
        fields = method_insert_keys(row_sources[fn], fn)
        if fields is None:
            errors.append("%s was not found" % fn)
        elif os.path.exists(page_path):
            clean = strip_comments_strings(open(page_path, encoding="utf-8").read())
            for field in set(re.findall(r'ListItemData\.(\w+)', clean)):
                if field not in fields:
                    errors.append("%s: ListItemData.%s is not stored on that row" % (page, field))

    # Every QML file must be in qml.qrc: main.qml loads from qrc:/// and a
    # missing component fails there ("X is not a type") before the on-disk
    # fallback kicks in.
    qrc = open(os.path.join(ROOT, "qml.qrc"), encoding="utf-8").read()
    for path in sorted(glob.glob(os.path.join(ASSETS, "*.qml"))):
        name = os.path.basename(path)
        if 'alias="%s"' % name not in qrc:
            errors.append("%s: not listed in qml.qrc" % name)

    if errors:
        print("QML validation FAILED (%d):" % len(errors))
        for e in errors:
            print("  " + e)
        return 1
    print("QML validation OK (%d types)" % len(element_types))
    return 0


if __name__ == "__main__":
    sys.exit(main())
