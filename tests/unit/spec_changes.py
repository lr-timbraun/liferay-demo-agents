"""Changes to a spec file for validator tests: each returns a function that changes a deep copy of the file (#463).

A path mixes keys and list indexes: set_(["columns", 0, "field"], "x") sets data["columns"][0]["field"] = "x".
"""

import copy


def _parent(data, path):
    for step in path[:-1]:
        data = data[step]
    return data


def set_(path, value):
    def change(data):
        _parent(data, path)[path[-1]] = value

    return change


def drop(*path):
    def change(data):
        del _parent(data, path)[path[-1]]

    return change


def append(key, value):
    return lambda data: data.setdefault(key, []).append(value)


def changed(template, change):
    data = copy.deepcopy(template)
    change(data)
    return data


def refused(problems, expected):
    """True when one problem starts with the expected text."""
    return any(p.startswith(expected) for p in problems)
