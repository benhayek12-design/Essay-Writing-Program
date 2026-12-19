"""One dawn-to-dawn clock, stored in the original Deep Catch save fields."""


def advance(state, seconds, day_length):
    days, state['clock'] = divmod(state.get('clock', 0) + seconds, day_length)
    if days:
        kit = state.setdefault('kit', {})
        kit.update(day=kit.get('day', 0) + int(days), progress=0)


def minutes(clock, day_length):
    return (360 + int(clock * 1440 / day_length)) % 1440


def display(clock, day_length):
    value = minutes(clock, day_length)
    return f'{value // 60:02}:{value % 60:02}'
