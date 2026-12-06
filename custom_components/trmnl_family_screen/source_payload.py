"""Reject malformed timetable snapshots without stopping the display renderer."""
import json


def school_payload(raw, day, names):
    fallback = {'children': [{'name': name, 'incomplete': True} for name in names]}
    if not isinstance(raw, str) or not raw.startswith('v1|'):
        return fallback
    try:
        payload = json.loads(raw[3:])
    except (ValueError, RecursionError):
        return fallback
    if not isinstance(payload, dict) or payload.get('date') != day:
        return fallback
    children = payload.get('children')
    if not isinstance(children, list):
        return fallback
    for child in children:
        if not isinstance(child, dict) or not isinstance(child.get('name'), str) or not child['name']:
            return fallback
        tomorrow = child.get('tomorrow')
        if tomorrow is not None and not isinstance(tomorrow, dict):
            return fallback
        for record in (child, tomorrow or {}):
            for key in ('lessons', 'events'):
                rows = record.get(key, [])
                if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                    return fallback
            # The renderer compares date ranges and slices display labels.
            for event in record.get('events', []):
                if any(not isinstance(event.get(key, ''), str) for key in ('date', 'end', 'name')):
                    return fallback
    return payload
