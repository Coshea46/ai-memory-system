from deck import cases as old


def cases(split):
    if split == "legacy":
        return old("final")
    from fresh import make

    return make(split)


def sample(split):
    if split == "legacy":
        return [0, 5, 26, 37, 65, 82, 98, 107, 112, 135, 149, 173]
    return list(range(0, 24, 3)) + list(range(24, 48, 3))
