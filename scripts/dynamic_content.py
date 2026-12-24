"""Compile event-bound, mutually exclusive content layers to ordinary hold keys."""
import math


def resolve_content(score):
    events = score.pop("contentEvents", {})
    if not isinstance(events, dict):
        raise ValueError("contentEvents must map event names to seconds or layer anchors")

    def visit(layers):
        for node in layers:
            yield node
            yield from visit(node.get("children", []))

    layers = list(visit(score["layers"]))
    by_id = {n["id"]: n for n in layers}
    duration, fps = score["duration"], score["fps"]

    def seconds(name):
        if not isinstance(name, str) or not name.strip() or name not in events:
            raise ValueError(f"Missing content event {name!r}")
        value = events[name]
        if isinstance(value, dict):
            source = by_id.get(value.get("layer"))
            idx = value.get("key")
            keys = source.get("keys", []) if source else []
            if type(idx) is not int or not 0 <= idx < len(keys):
                raise ValueError(f"{name}: reference an existing source key, indexed from zero")
            value = keys[idx][0]
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= duration:
            raise ValueError(f"{name}: invalid event time {value!r}")
        return value

    def key(t, alpha):
        return [t, 0, 0, 1, alpha, 0, 0, 100, "hold"]

    pending = []
    for group in layers:
        children = group.get("children", [])
        if "untilEvent" not in group and not any("showOn" in c for c in children):
            continue
        if not children or "untilEvent" not in group:
            raise ValueError(f"{group['id']}: need content states and untilEvent")
        times = [seconds(c.get("showOn")) for c in children] + [seconds(group["untilEvent"])]
        for child, start, stop in zip(children, times, times[1:]):
            if "keys" in child or "uxPlacement" in child:
                raise ValueError(f"{child['id']}: use a separate wrapper for event visibility")
            first_frame = math.floor(start * fps)
            if first_frame / fps < start:
                first_frame += 1
            if not start < stop or first_frame / fps >= stop:
                raise ValueError(f"{child['id']}: unordered events or no visible frame in [{start}, {stop})")
            keys = [key(0, 0)] if start else []
            keys.extend((key(start, 1), key(stop, 0)))
            pending.append((child, keys))
        del group["untilEvent"]
    for child, keys in pending:
        child["keys"] = keys
        del child["showOn"]
    if any("showOn" in n for n in layers):
        raise ValueError("showOn requires a parent content group")
