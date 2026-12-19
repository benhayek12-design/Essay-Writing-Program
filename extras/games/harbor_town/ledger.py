"""Town-only wallet transactions. Other games never enter the books."""


def new_day(day):
    return dict(day=day, revenue={}, wages=0, costs=0, orders=0)


def profit(page):
    return sum(page['revenue'].values()) + page['orders'] - page['costs'] - page['wages']


class Ledger:
    def __init__(self, wallet, state, day):
        self.wallet = wallet
        self.state = state
        self.history = state.setdefault('history', [])
        self.page = state.setdefault('ledger', new_day(day))
        self.rollover(day)

    def rollover(self, day):
        if self.page['day'] == day:
            return False
        self.history.append(self.page)
        del self.history[:-7]
        self.page = self.state['ledger'] = new_day(day)
        return True

    def pay(self, cost, category='costs'):
        if not self.wallet.spend(cost):
            return False
        self.page[category] += cost
        return True

    def receive(self, name, coins):
        if not coins:
            return
        self.wallet.earn(coins)
        self.state['earned'] += coins
        if name == 'orders':
            self.page[name] += coins
        else:
            revenue = self.page['revenue']
            revenue[name] = revenue.get(name, 0) + coins
