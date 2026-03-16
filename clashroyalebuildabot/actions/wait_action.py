from clashroyalebuildabot.actions.generic.action import Action
from clashroyalebuildabot.namespaces.cards import Card


WAIT_CARD = Card("wait", False, 0, [], -2)


class WaitAction(Action):
    CARD = WAIT_CARD

    def __init__(self):
        super().__init__(-1, -1, -1)

    def __repr__(self):
        return "wait"

    def calculate_score(self, state):
        return [0]
