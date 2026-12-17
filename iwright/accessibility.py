"""RemoteAX snapshots for iWright. Field observations from iOS 27.3 Settings."""
import asyncio
import math
import re
from collections import deque
from dataclasses import dataclass, replace
from enum import IntEnum

from pymobiledevice3.dtx.connection import DTXConnection

from ._archive import unpack
from .exceptions import MissingAppFrame


class Field(IntEnum):
    TITLE = 3
    CHILDREN = 8
    VISIBLE = 9
    BOUNDS = 21
    LABEL = 33
    PLACEHOLDER = 42
    KIND = 45
    VALUE = 53
    DESCRIPTION = 64
    FLAGS = 77


@dataclass(frozen=True)
class Element:
    label: str
    role: str
    value: str
    frame: tuple[float, float, float, float]
    enabled: bool
    editing: bool
    key: tuple[int, int]


@dataclass(frozen=True)
class Screen:
    width: float
    height: float
    elements: tuple[Element, ...]


def _identity(ref):
    if isinstance(ref, dict):
        pid, oid = ref.get('pid'), ref.get('objectID')
        if isinstance(pid, int) and isinstance(oid, int):
            return pid, oid
    return None


def _rectangle(row):
    data = row.get(Field.BOUNDS)
    if not isinstance(data, dict):
        return None
    spec = data.get('NS.rectval')
    if not isinstance(spec, str) or len(spec) > 256:
        return None
    match = re.fullmatch(r'\s*\{\{([^,{}]+),([^,{}]+)\},\s*\{([^,{}]+),([^,{}]+)\}\}\s*', spec)
    if match:
        try:
            x, y, w, h = map(float, match.groups())
        except ValueError:
            return None
        if w > 0 and h > 0 and all(map(math.isfinite, (x, y, w, h, x+w, y+h))):
            return x, y, w, h
    return None


def _string(value):
    if isinstance(value, dict):
        value = value.get('NSString')
    return str(value) if isinstance(value, (str, int, float)) else ''


def _component(row, key, bounds):
    flags = int(row.get(Field.FLAGS) or 0)
    # Prefer explicit roles: in Settings, both buttons and switches carry
    # the button trait. A search field may only carry placeholder text.
    kind = row.get(Field.KIND)
    role = {2: 'button', 3: 'switch', 6: 'text', 15: 'search_field'}.get(kind, 'other')
    if flags & 0x1000000:
        role = 'secure_text_field'
    elif role == 'other':
        for mask, name in ((0x400, 'search_field'), (0x40000, 'text_field'),
                           (0x20000000000000, 'switch'), (2, 'link'), (4, 'image'),
                           (64, 'text'), (1, 'button')):
            if flags & mask:
                role = name
                break
    if role == 'text' and flags & 0x10000:
        role = 'header'
    if role == 'button':
        if flags & 0x10000000:
            role = 'tab'
        elif flags & 32:
            role = 'key'
    fields = [Field.LABEL, Field.TITLE]
    if role in ('search_field', 'text_field'):
        fields += [Field.PLACEHOLDER, Field.DESCRIPTION]
    title = next(filter(None, (_string(row.get(k)) for k in fields)), '')
    value = '' if role == 'secure_text_field' else _string(row.get(Field.VALUE))
    return Element(title, role, value, bounds, not bool(flags & 0x100),
                   bool(flags & 0x200000), key)


def clear_buttons(elements, field):
    """Find clear controls inside a search field, in screen coordinates."""
    if field.role != "search_field":
        return []
    x, y, w, h = field.frame
    matches = []
    for button in elements:
        if button.role != "button" or button.label not in (
            "텍스트 지우기", "Clear text", "Clear Text"
        ):
            continue
        a, b, width, height = button.frame
        if x <= a and y <= b and a + width <= x + w and b + height <= y + h:
            matches.append(button)
    return matches


def _search_value(item, row, elements):
    # Settings repeats the placeholder in AXValue even while editing.
    if (item.role == 'search_field' and item.value
            and item.value == _string(row.get(Field.PLACEHOLDER))
            and not clear_buttons(elements, item)):
        return replace(item, value='')
    return item


def parse(entries):
    """Index field batches, then walk visible descendants in device order."""
    rows, roots = {}, []
    for reply in entries:
        if not isinstance(reply, dict):
            continue
        data = reply.get('resultData')
        target = _identity(reply.get('associatedTranslationObject'))
        if reply.get('associatedRequestType') == 4:
            root = _identity(data)
            if root is not None:
                roots.append(root)
        elif target is not None and isinstance(data, dict):
            fields = {int(k): v for k, v in data.items() if str(k).isdecimal()}
            if fields:
                rows.setdefault(target, {}).update(fields)
        elif target is not None and reply.get('attribute') in Field._value2member_map_:
            rows.setdefault(target, {}).setdefault(reply['attribute'], data)

    if not roots:
        roots = [k for k, r in rows.items() if r.get(Field.KIND) == 1]
    views = {k: _rectangle(rows.get(k, {})) for k in roots}
    candidates = []
    for rect in views.values():
        if rect and abs(rect[0]) < 1 and abs(rect[1]) < 1:
            candidates.append(rect[2:])
    if not candidates:
        raise MissingAppFrame('Incomplete snapshot: no display-sized application')
    width, height = max(candidates, key=lambda size: size[0] * size[1])
    pending = deque(roots)
    if not any(Field.VISIBLE in rows.get(k, {}) or Field.CHILDREN in rows.get(k, {}) for k in roots):
        pending.extend(rows)
    visited, result = set(), []
    while pending:
        key = pending.popleft()
        if key in visited or key not in rows:
            continue
        visited.add(key)
        row = rows[key]
        children = row.get(Field.VISIBLE, row.get(Field.CHILDREN))
        if isinstance(children, list):
            pending.extend(map(_identity, children))
        rect = _rectangle(row)
        if key in views or rect is None:
            continue
        x, y, w, h = rect
        if 0 <= x + w/2 < width and 0 <= y + h/2 < height:
            result.append(_component(row, key, rect))
    return Screen(width, height, tuple(_search_value(e, rows[e.key], result) for e in result))


def _screen(payload):
    for _ in range(4):
        if not isinstance(payload, bytes):
            break
        payload = unpack(payload)
    if isinstance(payload, dict):
        response = payload.get('resultData')
        if isinstance(response, dict) and response.get('treeDumpType') == 'AXPTreeDumpTypeInitialDump':
            return parse(response.get('treeDump') or [])
    return None


async def _snapshot_once(rsd):
    name = 'com.apple.accessibility.axAuditDaemon.remoteAXService'
    stream = await rsd.create_service_connection(rsd.get_service_port(name))
    channel = DTXConnection(stream.reader, stream.writer)
    channel.sent_capabilities = None
    incoming = asyncio.Queue(maxsize=32)
    channel.ctx['control_dispatch_queue'] = incoming
    async with channel:
        await channel._ctrl_channel.invoke('clientNeedsAccessibility:', True, expects_reply=False)
        while True:
            selector, params = await incoming.get()
            if params and selector == 'processDataFromRemoteDevice:':
                result = await asyncio.to_thread(_screen, params[0])
                if result is not None:
                    return result


async def snapshot(rsd):
    """Allow two fresh reads during transitions. Inputs are never replayed."""
    for attempt, delay in enumerate((0, 0.2, 0.5)):
        await asyncio.sleep(delay)
        try:
            async with asyncio.timeout(4.5):
                return await _snapshot_once(rsd)
        except (MissingAppFrame, TimeoutError):
            if attempt == 2:
                raise
