"""Pack four rows at a time for the song driver in bank 48."""


def pack_expression(expression, effects, rows):
    """Return a dictionary of four-byte groups and (index, packed FX) pairs.

    A single read4 retrieves both the index and the FX byte. The last pair
    has two bytes of padding so the fetch cannot cross the bank boundary.
    """
    if not expression and not effects:
        return [], []
    if expression and len(expression) != rows or effects and len(effects) != rows:
        raise ValueError("expression and FX tables must cover every row")
    lookup, groups, pairs = {}, [], []
    for start in range(0, rows, 4):
        group = tuple(expression[start:start + 4])
        if group:
            group += (0xE8,) * (4 - len(group))
            if group not in lookup:
                if len(lookup) == 256:
                    raise ValueError("expression table exceeds 256 distinct groups")
                lookup[group] = len(lookup)
                groups.extend(group)
        fx = sum(value << (2 * i) for i, value in enumerate(effects[start:start + 4]))
        pairs.extend((lookup.get(group, 0), fx))
    return groups, pairs + [0, 0]
